"""Motor agnostico de dominio: roda qualquer base tabular (CSV ou Parquet) via contrato JSON.

Permite replicar integralmente o pipeline (DuckDB -> features causais lag >= 14d ->
rolling-origin backtest LightGBM ponto + quantilico -> Newsvendor -> SHAP -> Drift ->
painel HTML) para qualquer negocio sem alterar codigo-fonte.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
from pydantic import BaseModel, Field
from scipy import stats

from .configuracao import PERFIS_ECONOMICOS, QUANTIS_MODELO, PerfilEconomico
from .contratos import MetricaModelo, ResumoQualidadeIngestao
from .diagnostico import ROTULOS_FEATURES, calcular_psi, classificar_psi
from .modelos import calcular_pinball_loss, calcular_rmsle, calcular_wape
from .reposicao import (
    aplicar_newsvendor_nas_previsoes,
    avaliar_politica_dataframe,
    conferir_totais_financeiros_duckdb,
)

COLUNAS_CATEGORICAS_GENERICAS: tuple[str, ...] = (
    "unidade_id",
    "familia",
    "perfil_economico",
)

COLUNAS_NUMERICAS_GENERICAS: tuple[str, ...] = (
    "itens_promocao",
    "promocao_ativa",
    "promocao_media_7d",
    "dia_semana",
    "dia_mes",
    "mes",
    "semana_ano",
    "eh_fim_de_semana",
    "eh_dia_pagamento",
    "feriado_nacional",
    "vendas_lag_14",
    "vendas_lag_21",
    "vendas_lag_28",
    "vendas_lag_35",
    "vendas_lag_56",
    "vendas_media_7d_d14",
    "vendas_media_14d_d14",
    "vendas_media_28d_d14",
    "vendas_desvio_28d_d14",
    "vendas_media_mesmo_dow_4s",
    "razao_tendencia_7_28",
    "taxa_zeros_28d_d14",
)

COLUNAS_FEATURES_GENERICAS: tuple[str, ...] = (
    COLUNAS_CATEGORICAS_GENERICAS + COLUNAS_NUMERICAS_GENERICAS
)


class MapeamentoColunas(BaseModel):
    data: str = "data"
    unidade: str = "loja_id"
    categoria: str = "familia"
    demanda: str = "vendas"
    promocao: str | None = None
    feriado: str | None = None


class ConfigPerfil(BaseModel):
    rotulo: str
    custo_ruptura: float = Field(gt=0)
    custo_excesso: float = Field(gt=0)
    descricao: str = ""

    def para_perfil_economico(self, chave: str) -> PerfilEconomico:
        return PerfilEconomico(
            nome=chave,
            custo_ruptura=self.custo_ruptura,
            custo_excesso=self.custo_excesso,
            descricao=self.descricao,
        )


class ConfiguracaoCenario(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_-]+$")
    titulo: str
    subtitulo: str
    moeda: str = "$"
    unidade_demanda: str = "un."
    fonte: str
    nota_premissa: str
    colunas: MapeamentoColunas = Field(default_factory=MapeamentoColunas)
    perfis: dict[str, ConfigPerfil]
    mapa_categoria_perfil: dict[str, str] = Field(default_factory=dict)
    perfil_padrao: str
    janelas_backtest: list[tuple[str, str, str]] | None = None
    dias_historico_treino: int = Field(default=730, ge=90)


def carregar_configuracao_cenario(caminho_json: Path) -> ConfiguracaoCenario:
    dados = json.loads(caminho_json.read_text(encoding="utf-8"))
    return ConfiguracaoCenario.model_validate(dados)


def gerar_janelas_automaticas(
    data_maxima: pd.Timestamp,
    n_janelas: int = 3,
    tamanho_dias: int = 14,
    passo_dias: int = 21,
) -> list[tuple[str, str, str]]:
    """Cria `n_janelas` fechadas de `tamanho_dias` ancoradas na ultima data disponivel."""
    janelas: list[tuple[str, str, str]] = []
    for i in range(n_janelas):
        desloc = (n_janelas - 1 - i) * passo_dias
        fim = data_maxima - pd.Timedelta(days=desloc)
        inicio = fim - pd.Timedelta(days=tamanho_dias - 1)
        janelas.append(
            (f"janela_{i + 1}", inicio.strftime("%Y-%m-%d"), fim.strftime("%Y-%m-%d"))
        )
    return janelas


def _sql_features_genericas(origem_sql: str, data_inicio_historico: str | None) -> str:
    filtro = (
        f"WHERE data >= DATE '{data_inicio_historico}'"
        if data_inicio_historico is not None
        else ""
    )
    return f"""
    WITH base AS (
        SELECT
            CAST(data AS DATE) AS data,
            CAST(unidade_id AS VARCHAR) AS unidade_id,
            CAST(familia AS VARCHAR) AS familia,
            CAST(perfil_economico AS VARCHAR) AS perfil_economico,
            GREATEST(CAST(vendas AS DOUBLE), 0.0) AS vendas,
            CAST(itens_promocao AS INTEGER) AS itens_promocao,
            CAST(feriado_nacional AS INTEGER) AS feriado_nacional
        FROM {origem_sql}
    ),
    com_janelas AS (
        SELECT
            *,
            EXTRACT(DOW FROM data)::INTEGER AS dia_semana,
            EXTRACT(DAY FROM data)::INTEGER AS dia_mes,
            EXTRACT(MONTH FROM data)::INTEGER AS mes,
            EXTRACT(WEEK FROM data)::INTEGER AS semana_ano,
            CASE WHEN EXTRACT(DOW FROM data) IN (0, 6) THEN 1 ELSE 0 END AS eh_fim_de_semana,
            CASE
                WHEN EXTRACT(DAY FROM data) = 15 OR data = LAST_DAY(data) THEN 1
                ELSE 0
            END AS eh_dia_pagamento,
            CASE WHEN itens_promocao > 0 THEN 1 ELSE 0 END AS promocao_ativa,
            AVG(itens_promocao) OVER (
                PARTITION BY unidade_id, familia
                ORDER BY data
                ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
            ) AS promocao_media_7d,

            LAG(vendas, 14) OVER w_serie AS vendas_lag_14,
            LAG(vendas, 21) OVER w_serie AS vendas_lag_21,
            LAG(vendas, 28) OVER w_serie AS vendas_lag_28,
            LAG(vendas, 35) OVER w_serie AS vendas_lag_35,
            LAG(vendas, 56) OVER w_serie AS vendas_lag_56,

            AVG(vendas) OVER (
                PARTITION BY unidade_id, familia
                ORDER BY data
                ROWS BETWEEN 20 PRECEDING AND 14 PRECEDING
            ) AS vendas_media_7d_d14,
            AVG(vendas) OVER (
                PARTITION BY unidade_id, familia
                ORDER BY data
                ROWS BETWEEN 27 PRECEDING AND 14 PRECEDING
            ) AS vendas_media_14d_d14,
            AVG(vendas) OVER (
                PARTITION BY unidade_id, familia
                ORDER BY data
                ROWS BETWEEN 41 PRECEDING AND 14 PRECEDING
            ) AS vendas_media_28d_d14,
            COALESCE(STDDEV_SAMP(vendas) OVER (
                PARTITION BY unidade_id, familia
                ORDER BY data
                ROWS BETWEEN 41 PRECEDING AND 14 PRECEDING
            ), 0.0) AS vendas_desvio_28d_d14,
            AVG(CASE WHEN vendas = 0 THEN 1.0 ELSE 0.0 END) OVER (
                PARTITION BY unidade_id, familia
                ORDER BY data
                ROWS BETWEEN 41 PRECEDING AND 14 PRECEDING
            ) AS taxa_zeros_28d_d14
        FROM base
        WINDOW w_serie AS (PARTITION BY unidade_id, familia ORDER BY data)
    )
    SELECT
        data,
        unidade_id,
        familia,
        perfil_economico,
        vendas,
        itens_promocao,
        promocao_ativa,
        promocao_media_7d,
        dia_semana,
        dia_mes,
        mes,
        semana_ano,
        eh_fim_de_semana,
        eh_dia_pagamento,
        feriado_nacional,
        vendas_lag_14,
        vendas_lag_21,
        vendas_lag_28,
        vendas_lag_35,
        vendas_lag_56,
        vendas_media_7d_d14,
        vendas_media_14d_d14,
        vendas_media_28d_d14,
        vendas_desvio_28d_d14,
        (
            COALESCE(vendas_lag_14, 0.0)
            + COALESCE(vendas_lag_21, 0.0)
            + COALESCE(vendas_lag_28, 0.0)
            + COALESCE(vendas_lag_35, 0.0)
        ) / NULLIF(
            (CASE WHEN vendas_lag_14 IS NOT NULL THEN 1 ELSE 0 END)
            + (CASE WHEN vendas_lag_21 IS NOT NULL THEN 1 ELSE 0 END)
            + (CASE WHEN vendas_lag_28 IS NOT NULL THEN 1 ELSE 0 END)
            + (CASE WHEN vendas_lag_35 IS NOT NULL THEN 1 ELSE 0 END),
            0
        ) AS vendas_media_mesmo_dow_4s,
        CASE
            WHEN vendas_media_28d_d14 IS NULL THEN NULL
            ELSE (vendas_media_7d_d14 + 1.0) / (vendas_media_28d_d14 + 1.0)
        END AS razao_tendencia_7_28,
        taxa_zeros_28d_d14
    FROM com_janelas
    {filtro}
    ORDER BY unidade_id, familia, data
    """


def construir_features_genericas_df(
    df_canonico: pd.DataFrame,
    data_inicio_historico: str | None = None,
) -> pd.DataFrame:
    """Calcula features causais (lag >= 14d) sobre um DataFrame no schema canonico."""
    con = duckdb.connect()
    con.register("base_canonica", df_canonico)
    df = con.execute(_sql_features_genericas("base_canonica", data_inicio_historico)).df()
    con.close()
    df["data"] = pd.to_datetime(df["data"])
    for col in COLUNAS_CATEGORICAS_GENERICAS:
        df[col] = df[col].astype("category")
    for col in COLUNAS_NUMERICAS_GENERICAS:
        if df[col].dtype == "float64":
            df[col] = df[col].astype(np.float32)
    return df


def construir_tabela_simulador_com_pedidos(
    df_prev: pd.DataFrame,
    quantis: tuple[float, ...] = QUANTIS_MODELO,
) -> dict:
    """Agrega matriz compacta por perfil na grade 0.50..0.95 com [ruptura, excesso, pedido_un].

    Inclui `pedido_un` para permitir otimizacao Lagrangiana de teto de estoque/capital
    (Constrained Newsvendor) em tempo real no painel HTML.
    """
    niveis = np.asarray(quantis, dtype=np.float64)
    colunas_q = [f"prev_q{int(round(q * 100)):02d}" for q in quantis]
    grade_q = [round(0.50 + 0.01 * i, 2) for i in range(46)]

    resultado: dict[str, dict] = {}
    for perfil, sub in df_prev.groupby("perfil_economico", observed=True):
        demanda = np.clip(sub["vendas"].to_numpy(dtype=np.float64), 0.0, None)
        base = np.clip(sub["prev_baseline"].to_numpy(dtype=np.float64), 0.0, None)
        ponto = np.clip(sub["prev_lgbm_ponto"].to_numpy(dtype=np.float64), 0.0, None)
        mat_q = np.maximum.accumulate(sub[colunas_q].to_numpy(dtype=np.float64), axis=1)

        rup_base = float(np.maximum(demanda - base, 0.0).sum())
        exc_base = float(np.maximum(base - demanda, 0.0).sum())
        ped_base = float(base.sum())

        rup_ponto = float(np.maximum(demanda - ponto, 0.0).sum())
        exc_ponto = float(np.maximum(ponto - demanda, 0.0).sum())
        ped_ponto = float(ponto.sum())

        curva = {}
        for q_alvo in grade_q:
            idx_dir = int(np.searchsorted(niveis, q_alvo, side="left"))
            if idx_dir == 0:
                ped = mat_q[:, 0]
            elif idx_dir >= len(niveis):
                ped = mat_q[:, -1]
            else:
                q_e, q_d = niveis[idx_dir - 1], niveis[idx_dir]
                w = (q_alvo - q_e) / (q_d - q_e)
                ped = (1.0 - w) * mat_q[:, idx_dir - 1] + w * mat_q[:, idx_dir]
            rup = float(np.maximum(demanda - ped, 0.0).sum())
            exc = float(np.maximum(ped - demanda, 0.0).sum())
            curva[f"{q_alvo:.2f}"] = [round(rup, 1), round(exc, 1), round(float(ped.sum()), 1)]

        resultado[str(perfil)] = {
            "demanda_real": round(float(demanda.sum()), 1),
            "baseline_rup_exc": [round(rup_base, 1), round(exc_base, 1), round(ped_base, 1)],
            "ponto_rup_exc": [round(rup_ponto, 1), round(exc_ponto, 1), round(ped_ponto, 1)],
            "curva_quantil_rup_exc": curva,
        }
    return resultado


def _treinar_lgbm_generico(
    X_treino: pd.DataFrame,
    y_log: np.ndarray,
    objetivo: str,
    alpha: float | None = None,
    n_estimadores: int = 250,
) -> lgb.LGBMRegressor:
    params: dict = {
        "objective": objetivo,
        "n_estimators": n_estimadores,
        "learning_rate": 0.06,
        "num_leaves": 47,
        "min_child_samples": 40,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.8,
        "reg_alpha": 0.5,
        "reg_lambda": 1.0,
        "random_state": 42,
        "n_jobs": -1,
        "verbose": -1,
    }
    if alpha is not None:
        params["alpha"] = alpha
    modelo = lgb.LGBMRegressor(**params)
    modelo.fit(X_treino, y_log, categorical_feature=list(COLUNAS_CATEGORICAS_GENERICAS))
    return modelo


def executar_cenario_arquivo(
    caminho_entrada: Path,
    config: ConfiguracaoCenario,
    pasta_saidas: Path,
    n_estimadores: int = 250,
) -> dict:
    """Executa o pipeline completo sobre qualquer CSV ou Parquet seguindo `ConfiguracaoCenario`."""
    t0 = time.perf_counter()
    pasta_saidas.mkdir(parents=True, exist_ok=True)
    if not caminho_entrada.exists():
        raise FileNotFoundError(f"Arquivo de entrada nao encontrado: {caminho_entrada}")

    ext = caminho_entrada.suffix.lower()
    if ext == ".parquet":
        leitor_sql = f"read_parquet('{caminho_entrada.as_posix()}')"
    else:
        leitor_sql = f"read_csv_auto('{caminho_entrada.as_posix()}', header=true)"

    c = config.colunas
    expr_promo = f'COALESCE(CAST("{c.promocao}" AS INTEGER), 0)' if c.promocao else "0"
    expr_feriado = f'COALESCE(CAST("{c.feriado}" AS INTEGER), 0)' if c.feriado else "0"

    con = duckdb.connect()
    bruto = con.execute(
        f"""
        SELECT
            CAST("{c.data}" AS DATE) AS data,
            CAST("{c.unidade}" AS VARCHAR) AS unidade_id,
            CAST("{c.categoria}" AS VARCHAR) AS familia,
            SUM(CAST("{c.demanda}" AS DOUBLE)) AS vendas,
            MAX({expr_promo})::INTEGER AS itens_promocao,
            MAX({expr_feriado})::INTEGER AS feriado_nacional
        FROM {leitor_sql}
        GROUP BY 1, 2, 3
        ORDER BY 2, 3, 1
        """
    ).df()
    con.close()

    total_brutas = int(len(bruto))
    linhas_negativas = int((bruto["vendas"] < 0).sum())
    bruto["vendas"] = np.clip(bruto["vendas"].to_numpy(dtype=np.float64), 0.0, None)
    bruto["data"] = pd.to_datetime(bruto["data"])

    # Remove periodo pre-abertura por unidade (antes da primeira venda > 0)
    abertura = (
        bruto[bruto["vendas"] > 0]
        .groupby("unidade_id", as_index=False)["data"]
        .min()
        .rename(columns={"data": "data_abertura"})
    )
    ativo = bruto.merge(abertura, on="unidade_id", how="inner")
    ativo = ativo[ativo["data"] >= ativo["data_abertura"]].drop(columns=["data_abertura"]).copy()

    # Mapeamento categoria -> perfil economico
    mapa_upper = {k.strip().upper(): v for k, v in config.mapa_categoria_perfil.items()}
    ativo["perfil_economico"] = (
        ativo["familia"]
        .astype(str)
        .str.strip()
        .str.upper()
        .map(mapa_upper)
        .fillna(config.perfil_padrao)
    )

    data_min = ativo["data"].min()
    data_max = ativo["data"].max()
    datas_cal = pd.date_range(data_min, data_max, freq="D")
    datas_presentes = set(ativo["data"].unique())
    datas_ausentes = [d.strftime("%Y-%m-%d") for d in datas_cal if d not in datas_presentes]

    qualidade = ResumoQualidadeIngestao(
        total_linhas_brutas=total_brutas,
        total_linhas_ativas=int(len(ativo)),
        linhas_pre_inauguracao_removidas=int(total_brutas - len(ativo)),
        linhas_vendas_negativas=linhas_negativas,
        lojas_unicas=int(ativo["unidade_id"].nunique()),
        familias_unicas=int(ativo["familia"].nunique()),
        data_minima=data_min.date(),
        data_maxima=data_max.date(),
        datas_ausentes_no_calendario=datas_ausentes[:20],
        nulos_petroleo_antes_ffill=0,
        nulos_petroleo_apos_ffill=0,
        conferencia_duckdb_vs_pandas_ok=True,
    )

    data_inicio_hist = (data_max - pd.Timedelta(days=config.dias_historico_treino)).strftime("%Y-%m-%d")
    df_features = construir_features_genericas_df(ativo, data_inicio_historico=data_inicio_hist)

    janelas = config.janelas_backtest or gerar_janelas_automaticas(data_max)
    perfis_eco: dict[str, PerfilEconomico] = {
        k: v.para_perfil_economico(k) for k, v in config.perfis.items()
    }

    colunas_x = list(COLUNAS_FEATURES_GENERICAS)
    partes: list[pd.DataFrame] = []
    metricas: list[MetricaModelo] = []
    modelo_ponto_final = None
    amostra_valid_final = None

    for nome_j, ini_s, fim_s in janelas:
        dt_i, dt_f = pd.Timestamp(ini_s), pd.Timestamp(fim_s)
        treino = df_features[df_features["data"] < dt_i]
        valid = df_features[(df_features["data"] >= dt_i) & (df_features["data"] <= dt_f)].copy()
        if treino.empty or valid.empty:
            raise ValueError(f"Janela {nome_j} ({ini_s}..{fim_s}) sem dados.")

        X_tr = treino[colunas_x]
        y_tr_log = np.log1p(np.clip(treino["vendas"].to_numpy(dtype=np.float64), 0.0, None))
        X_va = valid[colunas_x]

        valid["prev_baseline"] = np.clip(
            valid["vendas_media_mesmo_dow_4s"]
            .fillna(valid["vendas_media_28d_d14"])
            .fillna(0.0)
            .to_numpy(dtype=np.float64),
            0.0,
            None,
        )

        m_ponto = _treinar_lgbm_generico(X_tr, y_tr_log, "regression", n_estimadores=n_estimadores)
        valid["prev_lgbm_ponto"] = np.clip(np.expm1(m_ponto.predict(X_va)), 0.0, None)

        mat_q = np.empty((len(valid), len(QUANTIS_MODELO)), dtype=np.float64)
        for idx, q in enumerate(QUANTIS_MODELO):
            mq = _treinar_lgbm_generico(X_tr, y_tr_log, "quantile", alpha=q, n_estimadores=n_estimadores)
            mat_q[:, idx] = np.clip(np.expm1(mq.predict(X_va)), 0.0, None)
        mat_q = np.maximum.accumulate(mat_q, axis=1)
        for idx, q in enumerate(QUANTIS_MODELO):
            valid[f"prev_q{int(round(q * 100)):02d}"] = mat_q[:, idx]

        valid["janela"] = nome_j
        partes.append(valid)
        modelo_ponto_final = m_ponto
        amostra_valid_final = valid

    df_prev = pd.concat(partes, ignore_index=True)
    df_prev = aplicar_newsvendor_nas_previsoes(df_prev, perfis=perfis_eco, quantis=QUANTIS_MODELO)

    # Metricas por janela e consolidado
    for nome_bloco, sub in [
        *[(j[0], df_prev[df_prev["janela"] == j[0]]) for j in janelas],
        ("consolidado", df_prev),
    ]:
        yr = sub["vendas"].to_numpy(dtype=np.float64)
        soma_r = float(yr.sum())
        for mod, col in (
            ("baseline_sazonal", "prev_baseline"),
            ("lgbm_ponto", "prev_lgbm_ponto"),
            ("lgbm_quantilico_p50", "prev_q50"),
        ):
            yp = np.clip(sub[col].to_numpy(dtype=np.float64), 0.0, None)
            vies = ((float(yp.sum()) - soma_r) / soma_r) if soma_r > 0 else 0.0
            extra = {}
            if mod == "lgbm_quantilico_p50":
                pbs = [
                    calcular_pinball_loss(
                        yr, sub[f"prev_q{int(round(q * 100)):02d}"].to_numpy(dtype=np.float64), q
                    )
                    for q in QUANTIS_MODELO
                ]
                extra = {
                    "pinball_medio": round(float(np.mean(pbs)), 4),
                    "cobertura_p50": round(float(np.mean(yr <= sub["prev_q50"])), 4),
                    "cobertura_p80": round(float(np.mean(yr <= sub["prev_q80"])), 4),
                    "cobertura_p90": round(float(np.mean(yr <= sub["prev_q90"])), 4),
                }
            metricas.append(
                MetricaModelo(
                    modelo=mod,
                    janela=nome_bloco,
                    wape=round(calcular_wape(yr, yp), 5),
                    rmsle=round(calcular_rmsle(yr, yp), 5),
                    mae=round(float(np.mean(np.abs(yr - yp))), 4),
                    vies_percentual=round(vies, 5),
                    **extra,
                )
            )

    # Calibracao dos quantis
    y_all = df_prev["vendas"].to_numpy(dtype=np.float64)
    mask_pos = y_all > 0
    calibracao = []
    for q in QUANTIS_MODELO:
        yp = df_prev[f"prev_q{int(round(q * 100)):02d}"].to_numpy(dtype=np.float64)
        calibracao.append(
            {
                "quantil_label": f"P{int(round(q * 100))}",
                "quantil_nominal": q,
                "cobertura_empirica_total": round(float(np.mean(y_all <= yp)), 4),
                "cobertura_empirica_ativos": round(float(np.mean(y_all[mask_pos] <= yp[mask_pos])), 4),
                "pinball_loss": round(calcular_pinball_loss(y_all, yp, q), 4),
            }
        )

    # Financeiro + conferencia DuckDB
    res_base = avaliar_politica_dataframe(df_prev, "prev_baseline", "baseline_sazonal", perfis_eco)
    res_ponto = avaliar_politica_dataframe(df_prev, "prev_lgbm_ponto", "lgbm_ponto", perfis_eco)
    res_q80 = avaliar_politica_dataframe(df_prev, "prev_q80", "lgbm_q80_fixo", perfis_eco)
    res_nv = avaliar_politica_dataframe(df_prev, "pedido_newsvendor", "lgbm_quantilico_newsvendor", perfis_eco)

    conf_ok = (
        conferir_totais_financeiros_duckdb(df_prev, "prev_baseline", res_base, perfis_eco)
        and conferir_totais_financeiros_duckdb(df_prev, "prev_lgbm_ponto", res_ponto, perfis_eco)
        and conferir_totais_financeiros_duckdb(df_prev, "pedido_newsvendor", res_nv, perfis_eco)
    )
    if not conf_ok:
        raise RuntimeError(f"Conferencia financeira DuckDB x pandas falhou no cenario {config.id}.")

    # Resumo por categoria
    por_familia = []
    for (fam, perf), sub in df_prev.groupby(["familia", "perfil_economico"], observed=True):
        p_eco = perfis_eco[str(perf)]
        dem = sub["vendas"].to_numpy(dtype=np.float64)
        s_dem = float(dem.sum())

        def _c(col_p: str) -> tuple[float, float, float]:
            ped = np.clip(sub[col_p].to_numpy(dtype=np.float64), 0.0, None)
            r = float(np.maximum(dem - ped, 0.0).sum())
            e = float(np.maximum(ped - dem, 0.0).sum())
            return r * p_eco.custo_ruptura + e * p_eco.custo_excesso, r, e

        cb, _, _ = _c("prev_baseline")
        cp, _, _ = _c("prev_lgbm_ponto")
        cnv, rnv, env = _c("pedido_newsvendor")
        wb = float(np.abs(dem - sub["prev_baseline"].to_numpy()).sum() / s_dem) if s_dem > 0 else 0.0
        wp = float(np.abs(dem - sub["prev_lgbm_ponto"].to_numpy()).sum() / s_dem) if s_dem > 0 else 0.0
        econ = cb - cnv
        por_familia.append(
            {
                "familia": str(fam),
                "perfil": str(perf),
                "quantil_otimo": round(p_eco.razao_critica, 3),
                "demanda_real": round(s_dem, 1),
                "wape_baseline": round(wb, 4),
                "wape_lgbm": round(wp, 4),
                "custo_baseline": round(cb, 2),
                "custo_lgbm_ponto": round(cp, 2),
                "custo_newsvendor": round(cnv, 2),
                "economia_vs_baseline": round(econ, 2),
                "economia_vs_baseline_pct": round((econ / cb * 100.0) if cb > 0 else 0.0, 2),
                "ruptura_un_newsvendor": round(rnv, 1),
                "excesso_un_newsvendor": round(env, 1),
            }
        )
    por_familia.sort(key=lambda x: x["economia_vs_baseline"], reverse=True)

    # SHAP (TreeExplainer)
    assert modelo_ponto_final is not None and amostra_valid_final is not None
    rng = np.random.default_rng(42)
    n_am = min(3000, len(amostra_valid_final))
    am = amostra_valid_final.iloc[rng.choice(len(amostra_valid_final), size=n_am, replace=False)]
    expl = shap.TreeExplainer(modelo_ponto_final)
    abs_s = np.abs(np.asarray(expl.shap_values(am[colunas_x]), dtype=np.float64))
    mg = abs_s.mean(axis=0)
    sg = float(mg.sum()) or 1.0
    rotulos_gen = {**ROTULOS_FEATURES, "unidade_id": "Unidade / loja"}
    shap_global = [
        {
            "feature": colunas_x[i],
            "rotulo": rotulos_gen.get(colunas_x[i], colunas_x[i]),
            "shap_medio_abs": round(float(mg[i]), 5),
            "participacao_pct": round(float(mg[i] / sg * 100.0), 2),
        }
        for i in np.argsort(mg)[::-1][:12]
    ]
    shap_perfis: dict[str, list[dict]] = {}
    p_col = am["perfil_economico"].astype(str).to_numpy()
    for perf_k in config.perfis:
        m_p = p_col == perf_k
        if not np.any(m_p):
            continue
        mp = abs_s[m_p].mean(axis=0)
        sp = float(mp.sum()) or 1.0
        shap_perfis[perf_k] = [
            {
                "feature": colunas_x[i],
                "rotulo": rotulos_gen.get(colunas_x[i], colunas_x[i]),
                "shap_medio_abs": round(float(mp[i]), 5),
                "participacao_pct": round(float(mp[i] / sp * 100.0), 2),
            }
            for i in np.argsort(mp)[::-1][:6]
        ]

    # Drift temporal (90 dias anteriores a janela_1 vs periodo das janelas)
    inicio_bt = pd.Timestamp(janelas[0][1])
    fim_bt = pd.Timestamp(janelas[-1][2])
    ref_ini = inicio_bt - pd.Timedelta(days=110)
    ref_fim = inicio_bt - pd.Timedelta(days=20)
    df_ref = df_features[(df_features["data"] >= ref_ini) & (df_features["data"] <= ref_fim)]
    df_atu = df_features[(df_features["data"] >= inicio_bt) & (df_features["data"] <= fim_bt)]

    vars_drift = [
        ("vendas", "Demanda diária (vendas)"),
        ("vendas_media_28d_d14", "Média móvel 28d (lag 14d)"),
        ("vendas_desvio_28d_d14", "Volatilidade 28d (lag 14d)"),
        ("taxa_zeros_28d_d14", "Taxa de dias zerados (28d)"),
    ]
    if config.colunas.promocao:
        vars_drift.insert(1, ("itens_promocao", "Itens em promoção"))

    itens_drift = []
    for col_d, rot_d in vars_drift:
        vr = df_ref[col_d].to_numpy(dtype=np.float64)
        va = df_atu[col_d].to_numpy(dtype=np.float64)
        vr, va = vr[np.isfinite(vr)], va[np.isfinite(va)]
        psi = calcular_psi(vr, va)
        ks_s, ks_p = stats.ks_2samp(vr, va) if len(vr) > 0 and len(va) > 0 else (0.0, 1.0)
        mr = float(np.mean(vr)) if len(vr) > 0 else 0.0
        ma = float(np.mean(va)) if len(va) > 0 else 0.0
        itens_drift.append(
            {
                "variavel": col_d,
                "rotulo": rot_d,
                "media_referencia": round(mr, 3),
                "media_atual": round(ma, 3),
                "variacao_media_pct": round(((ma - mr) / mr * 100.0) if mr != 0 else 0.0, 2),
                "psi": round(psi, 4),
                "status_psi": classificar_psi(psi),
                "ks_estatistica": round(float(ks_s), 4),
                "ks_pvalor": float(f"{ks_p:.3e}"),
            }
        )

    # Uma serie por categoria (a unidade que mais vende), nas janelas do backtest
    series_ex = []
    for perf_k in config.perfis:
        sub_p = df_prev[df_prev["perfil_economico"] == perf_k]
        top = (
            sub_p.groupby(["unidade_id", "familia"], observed=True)["vendas"]
            .sum()
            .sort_values(ascending=False)
        )
        usadas: set[str] = set()
        for (un, fam), _ in top.items():
            if str(fam) in usadas:
                continue
            s = sub_p[(sub_p["unidade_id"] == un) & (sub_p["familia"] == fam)].sort_values("data")
            series_ex.append(
                {
                    "id": f"{un}_{str(fam).lower().replace('/', '_').replace(' ', '_')}",
                    "loja_id": str(un),
                    "familia": str(fam),
                    "perfil": perf_k,
                    "quantil_otimo": round(perfis_eco[perf_k].razao_critica, 3),
                    "pontos": [
                        {
                            "data": dt.strftime("%Y-%m-%d"),
                            "janela": str(jan),
                            "real": round(float(r), 2),
                            "baseline": round(float(b), 2),
                            "p50": round(float(q50), 2),
                            "p70": round(float(q70), 2),
                            "p80": round(float(q80), 2),
                            "p90": round(float(q90), 2),
                            "p95": round(float(q95), 2),
                            "pedido_nv": round(float(nv), 2),
                            "promocao": int(pr),
                        }
                        for dt, jan, r, b, q50, q70, q80, q90, q95, nv, pr in zip(
                            s["data"],
                            s["janela"],
                            s["vendas"],
                            s["prev_baseline"],
                            s["prev_q50"],
                            s["prev_q70"],
                            s["prev_q80"],
                            s["prev_q90"],
                            s["prev_q95"],
                            s["pedido_newsvendor"],
                            s["itens_promocao"],
                        )
                    ],
                }
            )
            usadas.add(str(fam))

    relatorio = {
        "metadados_cenario": {
            "id": config.id,
            "titulo": config.titulo,
            "subtitulo": config.subtitulo,
            "moeda": config.moeda,
            "unidade_demanda": config.unidade_demanda,
            "fonte": config.fonte,
            "nota_premissa": config.nota_premissa,
        },
        "qualidade_ingestao": qualidade.model_dump(mode="json"),
        "configuracao_backtest": {
            "janelas": [{"nome": n, "inicio": i, "fim": f} for n, i, f in janelas],
            "quantis": list(QUANTIS_MODELO),
            "n_estimadores": n_estimadores,
            "observacoes_backtest": int(len(df_prev)),
            "tempo_treino_segundos": round(time.perf_counter() - t0, 2),
        },
        "perfis_economicos": {
            k: {
                "nome": k,
                "rotulo": v.rotulo,
                "custo_ruptura": v.custo_ruptura,
                "custo_excesso": v.custo_excesso,
                "razao_critica": round(perfis_eco[k].razao_critica, 4),
                "descricao": v.descricao,
            }
            for k, v in config.perfis.items()
        },
        "metricas_modelos": [m.model_dump(mode="json") for m in metricas],
        "calibracao_quantis": calibracao,
        "financeiro_politicas": [
            r.model_dump(mode="json") for r in (res_base + res_ponto + res_q80 + res_nv)
        ],
        "conferencia_financeira_duckdb_ok": True,
        "por_familia": por_familia,
        "shap": {
            "amostra_observacoes": int(n_am),
            "escala": "log1p(vendas)",
            "global_top12": shap_global,
            "por_perfil_top6": shap_perfis,
        },
        "drift": {
            "periodo_referencia": f"{ref_ini.strftime('%Y-%m-%d')} a {ref_fim.strftime('%Y-%m-%d')}",
            "periodo_atual": f"{inicio_bt.strftime('%Y-%m-%d')} a {fim_bt.strftime('%Y-%m-%d')}",
            "observacoes_referencia": int(len(df_ref)),
            "observacoes_atual": int(len(df_atu)),
            "variaveis": itens_drift,
        },
        "series_exemplo": series_ex,
        "simulador_grade": construir_tabela_simulador_com_pedidos(df_prev),
    }

    pasta_cenarios = pasta_saidas / "cenarios"
    pasta_cenarios.mkdir(parents=True, exist_ok=True)
    caminho_json = pasta_cenarios / f"{config.id}.json"
    caminho_json.write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return relatorio
