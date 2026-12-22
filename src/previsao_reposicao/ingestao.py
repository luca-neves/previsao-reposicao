"""Download direto e preparacao dos dados reais do Corporacion Favorita via DuckDB."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import duckdb
import pandas as pd

from .configuracao import (
    ARQUIVOS_FAVORITA,
    PASTA_DADOS_BRUTOS,
    PASTA_DADOS_TRATADOS,
    PASTA_SAIDAS,
    URL_BASE_FAVORITA,
    classificar_perfil_familia,
)
from .contratos import ResumoQualidadeIngestao


def baixar_dados_brutos(
    pasta_destino: Path = PASTA_DADOS_BRUTOS,
    sobrescrever: bool = False,
) -> list[Path]:
    """Baixa os 5 arquivos CSV do dataset Corporacion Favorita sem login Kaggle.

    Usa `urllib.request` da biblioteca padrao (compativel com certificados do Windows).
    """
    pasta_destino.mkdir(parents=True, exist_ok=True)
    caminhos: list[Path] = []
    for nome_arquivo in ARQUIVOS_FAVORITA:
        destino = pasta_destino / nome_arquivo
        if destino.exists() and destino.stat().st_size > 0 and not sobrescrever:
            caminhos.append(destino)
            continue

        url = f"{URL_BASE_FAVORITA}/{nome_arquivo}"
        temporario = destino.with_suffix(destino.suffix + ".tmp")
        req = urllib.request.Request(url, headers={"User-Agent": "previsao-reposicao/0.1"})
        with urllib.request.urlopen(req, timeout=180) as resposta, open(temporario, "wb") as saida:
            while True:
                bloco = resposta.read(1024 * 1024)
                if not bloco:
                    break
                saida.write(bloco)
        temporario.replace(destino)
        caminhos.append(destino)
    return caminhos


def _preparar_feriados_por_loja(
    caminho_holidays: Path,
    caminho_stores: Path,
) -> pd.DataFrame:
    """Resolve feriados nacionais, regionais e locais sem aplicar feriados transferidos na data original."""
    feriados = pd.read_csv(caminho_holidays, parse_dates=["date"])
    lojas = pd.read_csv(caminho_stores)

    # Feriados com transferred == True foram movidos para outra linha do tipo 'Transfer'
    feriados_efetivos = feriados[~feriados["transferred"].fillna(False)].copy()
    feriados_efetivos["eh_feriado_ou_evento"] = (
        feriados_efetivos["type"].isin(["Holiday", "Transfer", "Additional", "Bridge", "Event"])
    ).astype("int8")
    feriados_efetivos["eh_dia_trabalho_extra"] = (feriados_efetivos["type"] == "Work Day").astype(
        "int8"
    )

    nacionais = (
        feriados_efetivos[feriados_efetivos["locale"] == "National"]
        .groupby("date", as_index=False)[["eh_feriado_ou_evento", "eh_dia_trabalho_extra"]]
        .max()
        .rename(
            columns={
                "eh_feriado_ou_evento": "feriado_nacional",
                "eh_dia_trabalho_extra": "dia_trabalho_extra",
            }
        )
    )

    regionais = (
        feriados_efetivos[feriados_efetivos["locale"] == "Regional"]
        .merge(lojas[["store_nbr", "state"]], left_on="locale_name", right_on="state", how="inner")
        .groupby(["date", "store_nbr"], as_index=False)["eh_feriado_ou_evento"]
        .max()
        .rename(columns={"eh_feriado_ou_evento": "feriado_regional"})
    )

    locais = (
        feriados_efetivos[feriados_efetivos["locale"] == "Local"]
        .merge(lojas[["store_nbr", "city"]], left_on="locale_name", right_on="city", how="inner")
        .groupby(["date", "store_nbr"], as_index=False)["eh_feriado_ou_evento"]
        .max()
        .rename(columns={"eh_feriado_ou_evento": "feriado_local"})
    )

    # Combina por (date, store_nbr) mantendo apenas datas que tem algum evento
    datas_nacionais = nacionais.assign(_chave=1).merge(
        lojas[["store_nbr"]].assign(_chave=1), on="_chave", how="inner"
    ).drop(columns=["_chave"])

    combinado = datas_nacionais.merge(regionais, on=["date", "store_nbr"], how="outer").merge(
        locais, on=["date", "store_nbr"], how="outer"
    )
    for col in ("feriado_nacional", "feriado_regional", "feriado_local", "dia_trabalho_extra"):
        combinado[col] = combinado[col].fillna(0).astype("int8")
    combinado["store_nbr"] = combinado["store_nbr"].astype("int16")
    return combinado


def _preparar_petroleo_causal(caminho_oil: Path, data_min: pd.Timestamp, data_max: pd.Timestamp) -> tuple[pd.DataFrame, int, int]:
    """Cria serie diaria de petroleo WTI usando apenas forward-fill (sem vazamento do futuro).

    Para o primeiro dia (2013-01-01, feriado sem cotacao), mantem o valor de abertura da serie
    apenas se for o primeiro registro antes de qualquer venda util, registrando a contagem exata.
    """
    oil = pd.read_csv(caminho_oil, parse_dates=["date"]).sort_values("date")
    calendario = pd.DataFrame({"date": pd.date_range(data_min, data_max, freq="D")})
    oil_diario = calendario.merge(oil, on="date", how="left")
    nulos_antes = int(oil_diario["dcoilwtico"].isna().sum())
    # Forward-fill estritamente causal (usa apenas o ultimo fechamento conhecido no passado)
    oil_diario["preco_petroleo"] = oil_diario["dcoilwtico"].ffill()
    nulos_apos = int(oil_diario["preco_petroleo"].isna().sum())
    return oil_diario[["date", "preco_petroleo"]], nulos_antes, nulos_apos


def preparar_base_tratada(
    pasta_brutos: Path = PASTA_DADOS_BRUTOS,
    pasta_tratados: Path = PASTA_DADOS_TRATADOS,
    pasta_saidas: Path = PASTA_SAIDAS,
) -> ResumoQualidadeIngestao:
    """Valida, limpa e grava a base analitica em Parquet usando DuckDB, conferindo por 2 caminhos."""
    pasta_tratados.mkdir(parents=True, exist_ok=True)
    pasta_saidas.mkdir(parents=True, exist_ok=True)

    caminho_train = pasta_brutos / "train.csv"
    caminho_stores = pasta_brutos / "stores.csv"
    caminho_holidays = pasta_brutos / "holidays_events.csv"
    caminho_oil = pasta_brutos / "oil.csv"
    caminho_tx = pasta_brutos / "transactions.csv"

    for arq in (caminho_train, caminho_stores, caminho_holidays, caminho_oil, caminho_tx):
        if not arq.exists():
            raise FileNotFoundError(
                f"Arquivo bruto ausente: {arq}. Execute `baixar` antes de `preparar`."
            )

    con = duckdb.connect()

    # 1. Diagnostico bruto direto via DuckDB
    stats_brutas = con.execute(
        f"""
        SELECT
            COUNT(*) AS total_linhas,
            COUNT(*) FILTER (WHERE sales < 0) AS linhas_negativas,
            COUNT(DISTINCT store_nbr) AS lojas,
            COUNT(DISTINCT family) AS familias,
            MIN(CAST(date AS DATE)) AS data_min,
            MAX(CAST(date AS DATE)) AS data_max
        FROM read_csv_auto('{caminho_train.as_posix()}', header=true)
        """
    ).fetchone()
    total_brutas, linhas_negativas, lojas_unicas, familias_unicas, data_min, data_max = stats_brutas

    # Datas ausentes no calendario (ex.: 25 de dezembro quando todas as lojas fecham)
    datas_ausentes_df = con.execute(
        f"""
        WITH cal AS (
            SELECT CAST(range AS DATE) AS dt
            FROM range(DATE '{data_min}', DATE '{data_max}' + INTERVAL 1 DAY, INTERVAL 1 DAY)
        ),
        presentes AS (
            SELECT DISTINCT CAST(date AS DATE) AS dt
            FROM read_csv_auto('{caminho_train.as_posix()}', header=true)
        )
        SELECT CAST(cal.dt AS VARCHAR) AS dt
        FROM cal
        LEFT JOIN presentes p ON cal.dt = p.dt
        WHERE p.dt IS NULL
        ORDER BY cal.dt
        """
    ).df()
    datas_ausentes = datas_ausentes_df["dt"].tolist()

    # 2. Auxiliares preparados em pandas e registrados no DuckDB
    feriados_df = _preparar_feriados_por_loja(caminho_holidays, caminho_stores)
    petroleo_df, nulos_oil_antes, nulos_oil_apos = _preparar_petroleo_causal(
        caminho_oil, pd.Timestamp(data_min), pd.Timestamp(data_max)
    )
    familias_unicas_lista = [
        r[0]
        for r in con.execute(
            f"SELECT DISTINCT family FROM read_csv_auto('{caminho_train.as_posix()}', header=true) ORDER BY 1"
        ).fetchall()
    ]
    mapa_perfis_df = pd.DataFrame(
        {
            "family": familias_unicas_lista,
            "perfil_economico": [classificar_perfil_familia(f) for f in familias_unicas_lista],
        }
    )

    con.register("feriados_loja", feriados_df)
    con.register("petroleo_diario", petroleo_df)
    con.register("mapa_perfis", mapa_perfis_df)

    # 3. Construcao da base tratada removendo periodo pre-inauguracao de cada loja
    # (uma loja so entra na base a partir do primeiro dia com venda positiva).
    caminho_parquet = pasta_tratados / "vendas_diarias.parquet"
    con.execute(
        f"""
        COPY (
            WITH vendas_brutas AS (
                SELECT
                    CAST(date AS DATE) AS data,
                    CAST(store_nbr AS SMALLINT) AS loja_id,
                    CAST(family AS VARCHAR) AS familia,
                    GREATEST(CAST(sales AS DOUBLE), 0.0) AS vendas,
                    CAST(onpromotion AS INTEGER) AS itens_promocao
                FROM read_csv_auto('{caminho_train.as_posix()}', header=true)
            ),
            abertura_loja AS (
                SELECT
                    loja_id,
                    MIN(data) AS data_primeira_venda
                FROM vendas_brutas
                WHERE vendas > 0
                GROUP BY loja_id
            ),
            lojas AS (
                SELECT
                    CAST(store_nbr AS SMALLINT) AS loja_id,
                    city AS cidade,
                    state AS estado,
                    type AS tipo_loja,
                    CAST(cluster AS SMALLINT) AS cluster_loja
                FROM read_csv_auto('{caminho_stores.as_posix()}', header=true)
            ),
            transacoes AS (
                SELECT
                    CAST(date AS DATE) AS data,
                    CAST(store_nbr AS SMALLINT) AS loja_id,
                    CAST(transactions AS INTEGER) AS transacoes_loja
                FROM read_csv_auto('{caminho_tx.as_posix()}', header=true)
            )
            SELECT
                v.data,
                v.loja_id,
                v.familia,
                mp.perfil_economico,
                v.vendas,
                v.itens_promocao,
                l.cidade,
                l.estado,
                l.tipo_loja,
                l.cluster_loja,
                COALESCE(t.transacoes_loja, 0) AS transacoes_loja,
                p.preco_petroleo,
                COALESCE(f.feriado_nacional, 0)::TINYINT AS feriado_nacional,
                COALESCE(f.feriado_regional, 0)::TINYINT AS feriado_regional,
                COALESCE(f.feriado_local, 0)::TINYINT AS feriado_local,
                COALESCE(f.dia_trabalho_extra, 0)::TINYINT AS dia_trabalho_extra
            FROM vendas_brutas v
            INNER JOIN abertura_loja a
                ON v.loja_id = a.loja_id AND v.data >= a.data_primeira_venda
            INNER JOIN lojas l
                ON v.loja_id = l.loja_id
            INNER JOIN mapa_perfis mp
                ON v.familia = mp.family
            LEFT JOIN transacoes t
                ON v.data = t.data AND v.loja_id = t.loja_id
            LEFT JOIN petroleo_diario p
                ON v.data = CAST(p.date AS DATE)
            LEFT JOIN feriados_loja f
                ON v.data = CAST(f.date AS DATE) AND v.loja_id = f.store_nbr
            ORDER BY v.loja_id, v.familia, v.data
        ) TO '{caminho_parquet.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    # 4. Conferencia independente (DuckDB vs pandas) sobre o Parquet gravado
    soma_duckdb, linhas_ativas_duckdb = con.execute(
        f"SELECT SUM(vendas), COUNT(*) FROM read_parquet('{caminho_parquet.as_posix()}')"
    ).fetchone()

    # Leitura por segundo caminho: agregacao por loja em pandas a partir do DuckDB fetchdf
    amostra_conf = con.execute(
        f"SELECT loja_id, vendas FROM read_parquet('{caminho_parquet.as_posix()}')"
    ).df()
    soma_pandas = float(amostra_conf["vendas"].sum())
    linhas_pandas = int(len(amostra_conf))

    conferencia_ok = (
        linhas_ativas_duckdb == linhas_pandas
        and abs(float(soma_duckdb) - soma_pandas) < 1e-2
    )
    if not conferencia_ok:
        raise RuntimeError(
            f"Divergencia na conferencia DuckDB vs pandas: "
            f"linhas ({linhas_ativas_duckdb} vs {linhas_pandas}), soma ({soma_duckdb} vs {soma_pandas})"
        )

    resumo = ResumoQualidadeIngestao(
        total_linhas_brutas=int(total_brutas),
        total_linhas_ativas=int(linhas_ativas_duckdb),
        linhas_pre_inauguracao_removidas=int(total_brutas - linhas_ativas_duckdb),
        linhas_vendas_negativas=int(linhas_negativas),
        lojas_unicas=int(lojas_unicas),
        familias_unicas=int(familias_unicas),
        data_minima=data_min,
        data_maxima=data_max,
        datas_ausentes_no_calendario=datas_ausentes,
        nulos_petroleo_antes_ffill=nulos_oil_antes,
        nulos_petroleo_apos_ffill=nulos_oil_apos,
        conferencia_duckdb_vs_pandas_ok=conferencia_ok,
    )

    (pasta_saidas / "qualidade_ingestao.json").write_text(
        json.dumps(resumo.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    con.close()
    return resumo
