"""Engenharia de atributos estritamente causal em DuckDB para previsao multi-horizonte.

Regra de causalidade:
    Para janelas de previsao de ate 14 dias (`HORIZONTE_MAX_JANELA = 14`), todo atributo
    derivado de `vendas`, `transacoes_loja` ou `preco_petroleo` usa defasagem minima
    de 14 dias (`>= 14`). Assim, nenhum ponto dentro de uma janela de teste de 14 dias
    le qualquer observacao posterior a data de corte da janela.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .configuracao import DATA_TERREMOTO, DIAS_IMPACTO_TERREMOTO

DEFASAGEM_MINIMA_CAUSAL = 14

COLUNAS_CATEGORICAS: tuple[str, ...] = (
    "loja_id",
    "familia",
    "perfil_economico",
    "tipo_loja",
    "cidade",
    "estado",
)

COLUNAS_NUMERICAS: tuple[str, ...] = (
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
    "feriado_regional",
    "feriado_local",
    "dia_trabalho_extra",
    "pos_terremoto",
    "cluster_loja",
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
    "transacoes_media_14d_d14",
    "petroleo_lag_14",
)

COLUNAS_FEATURES: tuple[str, ...] = COLUNAS_CATEGORICAS + COLUNAS_NUMERICAS


def _sql_construir_features(origem_sql: str, data_inicio_historico: str | None = None) -> str:
    """Gera SQL DuckDB para features causais a partir de uma tabela ou Parquet."""
    filtro_data = (
        f"WHERE data >= DATE '{data_inicio_historico}'"
        if data_inicio_historico is not None
        else ""
    )
    return f"""
    WITH base AS (
        SELECT
            CAST(data AS DATE) AS data,
            CAST(loja_id AS INTEGER) AS loja_id,
            CAST(familia AS VARCHAR) AS familia,
            CAST(perfil_economico AS VARCHAR) AS perfil_economico,
            CAST(vendas AS DOUBLE) AS vendas,
            CAST(itens_promocao AS INTEGER) AS itens_promocao,
            CAST(cidade AS VARCHAR) AS cidade,
            CAST(estado AS VARCHAR) AS estado,
            CAST(tipo_loja AS VARCHAR) AS tipo_loja,
            CAST(cluster_loja AS INTEGER) AS cluster_loja,
            CAST(transacoes_loja AS DOUBLE) AS transacoes_loja,
            CAST(preco_petroleo AS DOUBLE) AS preco_petroleo,
            CAST(feriado_nacional AS INTEGER) AS feriado_nacional,
            CAST(feriado_regional AS INTEGER) AS feriado_regional,
            CAST(feriado_local AS INTEGER) AS feriado_local,
            CAST(dia_trabalho_extra AS INTEGER) AS dia_trabalho_extra
        FROM {origem_sql}
    ),
    com_janelas AS (
        SELECT
            *,
            -- Calendario e regras conhecidas a priori (Equador: pagamento dia 15 e ultimo dia do mes)
            EXTRACT(DOW FROM data)::INTEGER AS dia_semana,
            EXTRACT(DAY FROM data)::INTEGER AS dia_mes,
            EXTRACT(MONTH FROM data)::INTEGER AS mes,
            EXTRACT(WEEK FROM data)::INTEGER AS semana_ano,
            CASE WHEN EXTRACT(DOW FROM data) IN (0, 6) THEN 1 ELSE 0 END AS eh_fim_de_semana,
            CASE
                WHEN EXTRACT(DAY FROM data) = 15 OR data = LAST_DAY(data) THEN 1
                ELSE 0
            END AS eh_dia_pagamento,
            CASE
                WHEN data >= DATE '{DATA_TERREMOTO}'
                     AND data < DATE '{DATA_TERREMOTO}' + INTERVAL '{DIAS_IMPACTO_TERREMOTO} days'
                THEN 1 ELSE 0
            END AS pos_terremoto,
            CASE WHEN itens_promocao > 0 THEN 1 ELSE 0 END AS promocao_ativa,
            -- Promocao planejada na janela recente (exogena conhecida no planejamento comercial)
            AVG(itens_promocao) OVER (
                PARTITION BY loja_id, familia
                ORDER BY data
                ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
            ) AS promocao_media_7d,

            -- Lags estritamente causais (>= 14 dias) de vendas
            LAG(vendas, 14) OVER w_serie AS vendas_lag_14,
            LAG(vendas, 21) OVER w_serie AS vendas_lag_21,
            LAG(vendas, 28) OVER w_serie AS vendas_lag_28,
            LAG(vendas, 35) OVER w_serie AS vendas_lag_35,
            LAG(vendas, 56) OVER w_serie AS vendas_lag_56,

            -- Estatisticas moveis encerradas 14 dias antes da data prevista
            AVG(vendas) OVER (
                PARTITION BY loja_id, familia
                ORDER BY data
                ROWS BETWEEN 20 PRECEDING AND 14 PRECEDING
            ) AS vendas_media_7d_d14,
            AVG(vendas) OVER (
                PARTITION BY loja_id, familia
                ORDER BY data
                ROWS BETWEEN 27 PRECEDING AND 14 PRECEDING
            ) AS vendas_media_14d_d14,
            AVG(vendas) OVER (
                PARTITION BY loja_id, familia
                ORDER BY data
                ROWS BETWEEN 41 PRECEDING AND 14 PRECEDING
            ) AS vendas_media_28d_d14,
            COALESCE(STDDEV_SAMP(vendas) OVER (
                PARTITION BY loja_id, familia
                ORDER BY data
                ROWS BETWEEN 41 PRECEDING AND 14 PRECEDING
            ), 0.0) AS vendas_desvio_28d_d14,
            AVG(CASE WHEN vendas = 0 THEN 1.0 ELSE 0.0 END) OVER (
                PARTITION BY loja_id, familia
                ORDER BY data
                ROWS BETWEEN 41 PRECEDING AND 14 PRECEDING
            ) AS taxa_zeros_28d_d14,

            -- Fluxo de loja e petroleo estritamente defasados em >= 14 dias
            AVG(transacoes_loja) OVER (
                PARTITION BY loja_id, familia
                ORDER BY data
                ROWS BETWEEN 27 PRECEDING AND 14 PRECEDING
            ) AS transacoes_media_14d_d14,
            LAG(preco_petroleo, 14) OVER w_serie AS petroleo_lag_14
        FROM base
        WINDOW w_serie AS (PARTITION BY loja_id, familia ORDER BY data)
    ),
    final AS (
        SELECT
            data,
            loja_id,
            familia,
            perfil_economico,
            vendas,
            itens_promocao,
            promocao_ativa,
            promocao_media_7d,
            cidade,
            estado,
            tipo_loja,
            cluster_loja,
            dia_semana,
            dia_mes,
            mes,
            semana_ano,
            eh_fim_de_semana,
            eh_dia_pagamento,
            feriado_nacional,
            feriado_regional,
            feriado_local,
            dia_trabalho_extra,
            pos_terremoto,
            vendas_lag_14,
            vendas_lag_21,
            vendas_lag_28,
            vendas_lag_35,
            vendas_lag_56,
            vendas_media_7d_d14,
            vendas_media_14d_d14,
            vendas_media_28d_d14,
            vendas_desvio_28d_d14,
            -- Media das 4 ultimas ocorrencias do mesmo dia da semana com lag >= 14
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
            taxa_zeros_28d_d14,
            transacoes_media_14d_d14,
            petroleo_lag_14
        FROM com_janelas
    )
    SELECT *
    FROM final
    {filtro_data}
    ORDER BY loja_id, familia, data
    """


def construir_features_de_parquet(
    caminho_parquet: Path,
    data_inicio_historico: str | None = "2015-07-01",
) -> pd.DataFrame:
    """Constroi a tabela de features causais direto do Parquet tratado via DuckDB."""
    con = duckdb.connect()
    sql = _sql_construir_features(
        f"read_parquet('{caminho_parquet.as_posix()}')",
        data_inicio_historico=data_inicio_historico,
    )
    df = con.execute(sql).df()
    con.close()
    return _tipar_dataframe_features(df)


def construir_features_de_dataframe(
    df_vendas: pd.DataFrame,
    data_inicio_historico: str | None = None,
) -> pd.DataFrame:
    """Constroi features causais a partir de um DataFrame em memoria (util em testes de vazamento)."""
    con = duckdb.connect()
    con.register("vendas_mem", df_vendas)
    sql = _sql_construir_features("vendas_mem", data_inicio_historico=data_inicio_historico)
    df = con.execute(sql).df()
    con.close()
    return _tipar_dataframe_features(df)


def _tipar_dataframe_features(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza tipos categoricos e numericos para o LightGBM sem copias desnecessarias."""
    df["data"] = pd.to_datetime(df["data"])
    for col in COLUNAS_CATEGORICAS:
        df[col] = df[col].astype("category")
    for col in COLUNAS_NUMERICAS:
        if df[col].dtype == "float64":
            df[col] = df[col].astype(np.float32)
    return df
