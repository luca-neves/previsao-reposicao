"""Orquestracao completa do pipeline: ingestao, features, backtest, Newsvendor, SHAP e drift."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .cenario import construir_tabela_simulador_com_pedidos
from .configuracao import (
    JANELAS_BACKTEST,
    PASTA_DADOS_BRUTOS,
    PASTA_DADOS_TRATADOS,
    PASTA_SAIDAS,
    PERFIS_ECONOMICOS,
    QUANTIS_MODELO,
)
from .diagnostico import calcular_drift_temporal, calcular_shap_resumo
from .features import construir_features_de_parquet
from .ingestao import baixar_dados_brutos, preparar_base_tratada
from .modelos import executar_backtest_temporal
from .reposicao import (
    aplicar_newsvendor_nas_previsoes,
    avaliar_politica_dataframe,
    conferir_totais_financeiros_duckdb,
)


def _resumir_por_familia(df_prev: pd.DataFrame) -> list[dict]:
    """Gera tabela consolidada por familia comparando Baseline, LightGBM Ponto e Newsvendor."""
    linhas = []
    for (familia, perfil), sub in df_prev.groupby(["familia", "perfil_economico"], observed=True):
        p = PERFIS_ECONOMICOS[str(perfil)]
        demanda = sub["vendas"].to_numpy(dtype=np.float64)
        soma_demanda = float(demanda.sum())

        def _custo(col: str) -> tuple[float, float, float]:
            ped = np.clip(sub[col].to_numpy(dtype=np.float64), 0.0, None)
            rup = float(np.maximum(demanda - ped, 0.0).sum())
            exc = float(np.maximum(ped - demanda, 0.0).sum())
            custo = rup * p.custo_ruptura + exc * p.custo_excesso
            return custo, rup, exc

        custo_base, _, _ = _custo("prev_baseline")
        custo_ponto, _, _ = _custo("prev_lgbm_ponto")
        custo_nv, rup_nv, exc_nv = _custo("pedido_newsvendor")
        wape_base = float(np.abs(demanda - sub["prev_baseline"].to_numpy()).sum() / soma_demanda) if soma_demanda > 0 else 0.0
        wape_ponto = float(np.abs(demanda - sub["prev_lgbm_ponto"].to_numpy()).sum() / soma_demanda) if soma_demanda > 0 else 0.0
        economia_vs_base = custo_base - custo_nv
        economia_pct = (economia_vs_base / custo_base * 100.0) if custo_base > 0 else 0.0

        linhas.append(
            {
                "familia": str(familia),
                "perfil": str(perfil),
                "quantil_otimo": round(p.razao_critica, 3),
                "demanda_real": round(soma_demanda, 1),
                "wape_baseline": round(wape_base, 4),
                "wape_lgbm": round(wape_ponto, 4),
                "custo_baseline": round(custo_base, 2),
                "custo_lgbm_ponto": round(custo_ponto, 2),
                "custo_newsvendor": round(custo_nv, 2),
                "economia_vs_baseline": round(economia_vs_base, 2),
                "economia_vs_baseline_pct": round(economia_pct, 2),
                "ruptura_un_newsvendor": round(rup_nv, 1),
                "excesso_un_newsvendor": round(exc_nv, 1),
            }
        )
    linhas.sort(key=lambda x: x["economia_vs_baseline"], reverse=True)
    return linhas


def _extrair_series_exemplo(df_prev: pd.DataFrame) -> list[dict]:
    """Seleciona 6 pares (loja, familia) representativos dos 3 perfis na janela mais recente."""
    ultima_janela = JANELAS_BACKTEST[-1][0]
    sub = df_prev[df_prev["janela"] == ultima_janela].copy()

    # Escolhe 2 familias de alto giro por perfil na loja de maior volume do perfil
    escolhas: list[tuple[int, str]] = []
    for perfil in ("perecivel_curto", "semiperecivel", "mercearia_seco"):
        sub_p = sub[sub["perfil_economico"] == perfil]
        top_pares = (
            sub_p.groupby(["loja_id", "familia"], observed=True)["vendas"]
            .sum()
            .sort_values(ascending=False)
        )
        familias_usadas: set[str] = set()
        for (loja, fam), _ in top_pares.items():
            if str(fam) in familias_usadas:
                continue
            escolhas.append((int(loja), str(fam)))
            familias_usadas.add(str(fam))
            if len(familias_usadas) >= 2:
                break

    series = []
    for loja_id, familia in escolhas:
        s = sub[(sub["loja_id"] == loja_id) & (sub["familia"] == familia)].sort_values("data")
        perfil = str(s["perfil_economico"].iloc[0])
        series.append(
            {
                "id": f"loja_{loja_id}_{familia.lower().replace('/', '_').replace(' ', '_')}",
                "loja_id": loja_id,
                "familia": familia,
                "perfil": perfil,
                "quantil_otimo": round(PERFIS_ECONOMICOS[perfil].razao_critica, 3),
                "pontos": [
                    {
                        "data": dt.strftime("%Y-%m-%d"),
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
                    for dt, r, b, q50, q70, q80, q90, q95, nv, pr in zip(
                        s["data"],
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
    return series


def _construir_tabela_simulador(df_prev: pd.DataFrame) -> dict:
    """Agrega matriz compacta por perfil e grade de quantis (0.50..0.95 a cada 0.01)
    para o simulador interativo do painel HTML recalcular custos reais sem aproximacao.
    """
    niveis = np.asarray(QUANTIS_MODELO, dtype=np.float64)
    colunas_q = [f"prev_q{int(round(q * 100)):02d}" for q in QUANTIS_MODELO]
    grade_q = [round(0.50 + 0.01 * i, 2) for i in range(46)]  # 0.50 a 0.95

    resultado: dict[str, dict] = {}
    for perfil, sub in df_prev.groupby("perfil_economico", observed=True):
        demanda = np.clip(sub["vendas"].to_numpy(dtype=np.float64), 0.0, None)
        base = np.clip(sub["prev_baseline"].to_numpy(dtype=np.float64), 0.0, None)
        ponto = np.clip(sub["prev_lgbm_ponto"].to_numpy(dtype=np.float64), 0.0, None)
        mat_q = np.maximum.accumulate(sub[colunas_q].to_numpy(dtype=np.float64), axis=1)

        rup_base = float(np.maximum(demanda - base, 0.0).sum())
        exc_base = float(np.maximum(base - demanda, 0.0).sum())
        rup_ponto = float(np.maximum(demanda - ponto, 0.0).sum())
        exc_ponto = float(np.maximum(ponto - demanda, 0.0).sum())

        curva = {}
        for q_alvo in grade_q:
            # Interpolacao linear exata nos quantis treinados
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
            curva[f"{q_alvo:.2f}"] = [round(rup, 1), round(exc, 1)]

        resultado[str(perfil)] = {
            "demanda_real": round(float(demanda.sum()), 1),
            "baseline_rup_exc": [round(rup_base, 1), round(exc_base, 1)],
            "ponto_rup_exc": [round(rup_ponto, 1), round(exc_ponto, 1)],
            "curva_quantil_rup_exc": curva,
        }
    return resultado


def executar_pipeline_completo(
    pasta_brutos: Path = PASTA_DADOS_BRUTOS,
    pasta_tratados: Path = PASTA_DADOS_TRATADOS,
    pasta_saidas: Path = PASTA_SAIDAS,
    n_estimadores: int = 300,
    forcar_download: bool = False,
) -> dict:
    """Executa todas as etapas e grava os artefatos estruturados em `saidas/`."""
    pasta_saidas.mkdir(parents=True, exist_ok=True)

    # 1. Ingestao e qualidade
    baixar_dados_brutos(pasta_brutos, sobrescrever=forcar_download)
    qualidade = preparar_base_tratada(pasta_brutos, pasta_tratados, pasta_saidas)

    # 2. Engenharia de features estritamente causal (2 anos completos de historico)
    caminho_parquet = pasta_tratados / "vendas_diarias.parquet"
    df_features = construir_features_de_parquet(
        caminho_parquet, data_inicio_historico="2015-07-01"
    )

    # 3. Backtesting temporal (3 janelas fechadas)
    backtest = executar_backtest_temporal(df_features, n_estimadores=n_estimadores)

    # 4. Politica economica Newsvendor + conferencia independente DuckDB x pandas
    df_prev = aplicar_newsvendor_nas_previsoes(backtest.previsoes)
    res_baseline = avaliar_politica_dataframe(df_prev, "prev_baseline", "baseline_sazonal")
    res_ponto = avaliar_politica_dataframe(df_prev, "prev_lgbm_ponto", "lgbm_ponto")
    res_q80_fixo = avaliar_politica_dataframe(df_prev, "prev_q80", "lgbm_q80_fixo")
    res_newsvendor = avaliar_politica_dataframe(
        df_prev, "pedido_newsvendor", "lgbm_quantilico_newsvendor"
    )

    conf_base = conferir_totais_financeiros_duckdb(df_prev, "prev_baseline", res_baseline)
    conf_ponto = conferir_totais_financeiros_duckdb(df_prev, "prev_lgbm_ponto", res_ponto)
    conf_nv = conferir_totais_financeiros_duckdb(df_prev, "pedido_newsvendor", res_newsvendor)
    if not (conf_base and conf_ponto and conf_nv):
        raise RuntimeError(
            f"Conferencia independente DuckDB x pandas falhou: "
            f"baseline={conf_base}, ponto={conf_ponto}, newsvendor={conf_nv}"
        )

    # Grava previsoes completas do backtest em Parquet via DuckDB
    caminho_prev_parquet = pasta_saidas / "previsoes_backtest.parquet"
    con = duckdb.connect()
    con.register("df_prev_out", df_prev)
    con.execute(
        f"COPY df_prev_out TO '{caminho_prev_parquet.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    con.close()

    # 5. Explicabilidade (SHAP) e deteccao de drift (PSI/KS)
    shap_resumo = calcular_shap_resumo(
        backtest.modelo_ponto_final,
        backtest.amostra_validacao_final,
        tamanho_amostra=3500,
    )
    drift_resumo = calcular_drift_temporal(df_features)

    # 6. Consolidado JSON unico para auditoria, README e painel HTML
    rotulos_favorita = {
        "perecivel_curto": "Perecível curto",
        "semiperecivel": "Semiperecível",
        "mercearia_seco": "Mercearia / seco",
    }
    todas_politicas = res_baseline + res_ponto + res_q80_fixo + res_newsvendor
    relatorio = {
        "metadados_cenario": {
            "id": "favorita_supermercado",
            "titulo": "Supermercado — Corporación Favorita",
            "subtitulo": "54 lojas, 33 famílias de varejo alimentar (Equador · 2013 a 2017 · base pública real).",
            "moeda": "$",
            "unidade_demanda": "un.",
            "fonte": "Corporación Favorita (espelho público HuggingFace)",
            "nota_premissa": "A base pública Corporación Favorita registra demanda diária em unidades (sales), sem preço ou margem unitária. Os custos unitários de ruptura (cu) e excesso/perda (co) são parâmetros econômicos explícitos de simulação, calibrados por perecibilidade e ajustáveis em tempo real.",
        },
        "qualidade_ingestao": qualidade.model_dump(mode="json"),
        "configuracao_backtest": {
            "janelas": [
                {"nome": n, "inicio": i, "fim": f} for n, i, f in JANELAS_BACKTEST
            ],
            "quantis": list(QUANTIS_MODELO),
            "n_estimadores": n_estimadores,
            "observacoes_backtest": int(len(df_prev)),
            "tempo_treino_segundos": backtest.tempo_treino_segundos,
        },
        "perfis_economicos": {
            k: {
                "nome": v.nome,
                "rotulo": rotulos_favorita.get(k, k),
                "custo_ruptura": v.custo_ruptura,
                "custo_excesso": v.custo_excesso,
                "razao_critica": round(v.razao_critica, 4),
                "descricao": v.descricao,
            }
            for k, v in PERFIS_ECONOMICOS.items()
        },
        "metricas_modelos": [m.model_dump(mode="json") for m in backtest.metricas],
        "calibracao_quantis": backtest.calibracao_quantis,
        "financeiro_politicas": [r.model_dump(mode="json") for r in todas_politicas],
        "conferencia_financeira_duckdb_ok": True,
        "por_familia": _resumir_por_familia(df_prev),
        "shap": shap_resumo,
        "drift": drift_resumo,
        "series_exemplo": _extrair_series_exemplo(df_prev),
        "simulador_grade": construir_tabela_simulador_com_pedidos(df_prev),
    }

    (pasta_saidas / "resultado_completo.json").write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    pd.DataFrame(relatorio["metricas_modelos"]).to_csv(
        pasta_saidas / "metricas_modelos.csv", index=False
    )
    pd.DataFrame(relatorio["financeiro_politicas"]).to_csv(
        pasta_saidas / "financeiro_politicas.csv", index=False
    )
    pd.DataFrame(relatorio["por_familia"]).to_csv(
        pasta_saidas / "resumo_por_familia.csv", index=False
    )
    return relatorio
