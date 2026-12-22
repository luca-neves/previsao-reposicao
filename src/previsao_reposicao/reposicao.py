"""Politica economica de reposicao (Newsvendor) e conferencia cruzada DuckDB x pandas."""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from .configuracao import PERFIS_ECONOMICOS, QUANTIS_MODELO, PerfilEconomico
from .contratos import ParametrosNewsvendor, ResultadoFinanceiroPolitica


def calcular_razao_critica(custo_ruptura: float, custo_excesso: float) -> float:
    """Retorna o quantil otimo de Newsvendor q* = cu / (cu + co)."""
    params = ParametrosNewsvendor(custo_ruptura=custo_ruptura, custo_excesso=custo_excesso)
    return params.razao_critica


def interpolar_quantil_otimo(
    matriz_quantis: np.ndarray,
    niveis_quantis: tuple[float, ...] | list[float],
    quantis_alvo: np.ndarray,
) -> np.ndarray:
    """Interpola linearmente o pedido otimo para cada linha a partir dos quantis previstos.

    `matriz_quantis` tem shape (n_linhas, n_quantis) ordenada de forma nao-decrescente.
    Valores de `quantis_alvo` fora do intervalo [min(niveis), max(niveis)] sao limitados
    aos extremos disponiveis sem extrapolacao artificial.
    """
    niveis = np.asarray(niveis_quantis, dtype=np.float64)
    if matriz_quantis.ndim != 2 or matriz_quantis.shape[1] != len(niveis):
        raise ValueError("Dimensao de matriz_quantis incompativel com niveis_quantis.")

    # Garante monotonicidade antes da interpolacao
    q_monotono = np.maximum.accumulate(matriz_quantis.astype(np.float64), axis=1)
    alvo = np.clip(np.asarray(quantis_alvo, dtype=np.float64), niveis[0], niveis[-1])

    resultado = np.empty(len(alvo), dtype=np.float64)
    for idx in range(len(niveis) - 1):
        q_esq, q_dir = niveis[idx], niveis[idx + 1]
        if idx == len(niveis) - 2:
            mascara = (alvo >= q_esq) & (alvo <= q_dir)
        else:
            mascara = (alvo >= q_esq) & (alvo < q_dir)
        if not np.any(mascara):
            continue
        peso = (alvo[mascara] - q_esq) / (q_dir - q_esq)
        resultado[mascara] = (1.0 - peso) * q_monotono[mascara, idx] + peso * q_monotono[
            mascara, idx + 1
        ]
    return np.clip(resultado, 0.0, None)


def avaliar_politica_dataframe(
    df_previsoes: pd.DataFrame,
    coluna_pedido: str,
    nome_politica: str,
    perfis: dict[str, PerfilEconomico] | None = None,
) -> list[ResultadoFinanceiroPolitica]:
    """Calcula custo de ruptura, custo de excesso e taxa de atendimento por perfil e consolidado."""
    perfis_ativos = perfis or PERFIS_ECONOMICOS
    df = df_previsoes[["perfil_economico", "vendas", coluna_pedido]].copy()
    df["pedido"] = np.clip(df[coluna_pedido].to_numpy(dtype=np.float64), 0.0, None)
    df["demanda"] = np.clip(df["vendas"].to_numpy(dtype=np.float64), 0.0, None)
    df["ruptura_un"] = np.maximum(df["demanda"] - df["pedido"], 0.0)
    df["excesso_un"] = np.maximum(df["pedido"] - df["demanda"], 0.0)
    df["atendido_un"] = np.minimum(df["demanda"], df["pedido"])

    mapa_cu = {k: v.custo_ruptura for k, v in perfis_ativos.items()}
    mapa_co = {k: v.custo_excesso for k, v in perfis_ativos.items()}
    df["custo_ruptura"] = df["ruptura_un"] * df["perfil_economico"].map(mapa_cu).astype(np.float64)
    df["custo_excesso"] = df["excesso_un"] * df["perfil_economico"].map(mapa_co).astype(np.float64)
    df["custo_total"] = df["custo_ruptura"] + df["custo_excesso"]

    resultados: list[ResultadoFinanceiroPolitica] = []
    grupos: list[tuple[str, pd.DataFrame]] = [
        (perfil, sub) for perfil, sub in df.groupby("perfil_economico", observed=True)
    ]
    grupos.append(("consolidado", df))

    for nome_perfil, sub in grupos:
        demanda_total = float(sub["demanda"].sum())
        atendido_total = float(sub["atendido_un"].sum())
        taxa_atend = (atendido_total / demanda_total) if demanda_total > 0 else 1.0
        custo_rup = round(float(sub["custo_ruptura"].sum()), 2)
        custo_exc = round(float(sub["custo_excesso"].sum()), 2)
        resultados.append(
            ResultadoFinanceiroPolitica(
                politica=nome_politica,
                perfil=str(nome_perfil),
                unidades_demanda_real=round(demanda_total, 2),
                unidades_pedidas=round(float(sub["pedido"].sum()), 2),
                unidades_ruptura=round(float(sub["ruptura_un"].sum()), 2),
                unidades_excesso=round(float(sub["excesso_un"].sum()), 2),
                taxa_atendimento=round(min(max(taxa_atend, 0.0), 1.0), 6),
                custo_ruptura_total=custo_rup,
                custo_excesso_total=custo_exc,
                custo_total=round(custo_rup + custo_exc, 2),
            )
        )
    return resultados


def aplicar_newsvendor_nas_previsoes(
    df_previsoes: pd.DataFrame,
    perfis: dict[str, PerfilEconomico] | None = None,
    quantis: tuple[float, ...] = QUANTIS_MODELO,
) -> pd.DataFrame:
    """Adiciona a coluna `pedido_newsvendor` com base na razao critica de cada perfil."""
    perfis_ativos = perfis or PERFIS_ECONOMICOS
    colunas_q = [f"prev_q{int(round(q * 100)):02d}" for q in quantis]
    matriz = df_previsoes[colunas_q].to_numpy(dtype=np.float64)
    mapa_q = {k: v.razao_critica for k, v in perfis_ativos.items()}
    alvo = df_previsoes["perfil_economico"].astype(str).map(mapa_q).to_numpy(dtype=np.float64)

    df_out = df_previsoes.copy()
    df_out["quantil_otimo"] = alvo
    df_out["pedido_newsvendor"] = interpolar_quantil_otimo(matriz, quantis, alvo)
    return df_out


def conferir_totais_financeiros_duckdb(
    df_previsoes: pd.DataFrame,
    coluna_pedido: str,
    resultados_pandas: list[ResultadoFinanceiroPolitica],
    perfis: dict[str, PerfilEconomico] | None = None,
) -> bool:
    """Recalcula os custos financeiros via SQL no DuckDB para conferencia independente."""
    perfis_ativos = perfis or PERFIS_ECONOMICOS
    tabela_perfis = pd.DataFrame(
        [
            {
                "perfil_economico": k,
                "cu": v.custo_ruptura,
                "co": v.custo_excesso,
            }
            for k, v in perfis_ativos.items()
        ]
    )
    con = duckdb.connect()
    con.register("prevs", df_previsoes[["perfil_economico", "vendas", coluna_pedido]])
    con.register("perfis_tbl", tabela_perfis)

    custo_sql, ruptura_sql, excesso_sql = con.execute(
        f"""
        SELECT
            SUM(GREATEST(p.vendas - GREATEST(p.{coluna_pedido}, 0.0), 0.0) * t.cu
                + GREATEST(GREATEST(p.{coluna_pedido}, 0.0) - p.vendas, 0.0) * t.co) AS custo_total,
            SUM(GREATEST(p.vendas - GREATEST(p.{coluna_pedido}, 0.0), 0.0) * t.cu) AS custo_ruptura,
            SUM(GREATEST(GREATEST(p.{coluna_pedido}, 0.0) - p.vendas, 0.0) * t.co) AS custo_excesso
        FROM prevs p
        INNER JOIN perfis_tbl t ON CAST(p.perfil_economico AS VARCHAR) = t.perfil_economico
        """
    ).fetchone()
    con.close()

    consolidado_pd = next(r for r in resultados_pandas if r.perfil == "consolidado")
    tol = 0.05
    return (
        abs(float(custo_sql) - consolidado_pd.custo_total) <= tol
        and abs(float(ruptura_sql) - consolidado_pd.custo_ruptura_total) <= tol
        and abs(float(excesso_sql) - consolidado_pd.custo_excesso_total) <= tol
    )
