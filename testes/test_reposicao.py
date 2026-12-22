"""Testes da politica economica Newsvendor, invariantes e conferencia DuckDB x pandas."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from previsao_reposicao.configuracao import PERFIS_ECONOMICOS, PerfilEconomico
from previsao_reposicao.reposicao import (
    aplicar_newsvendor_nas_previsoes,
    avaliar_politica_dataframe,
    calcular_razao_critica,
    conferir_totais_financeiros_duckdb,
    interpolar_quantil_otimo,
)


def test_razao_critica_invariantes_economicos():
    """Subir custo de ruptura aumenta o quantil otimo; subir custo de excesso reduz."""
    q_base = calcular_razao_critica(custo_ruptura=3.0, custo_excesso=1.0)
    assert abs(q_base - 0.75) < 1e-9

    q_maior_ruptura = calcular_razao_critica(custo_ruptura=6.0, custo_excesso=1.0)
    q_maior_excesso = calcular_razao_critica(custo_ruptura=3.0, custo_excesso=3.0)

    assert q_maior_ruptura > q_base
    assert q_maior_excesso < q_base

    with pytest.raises(Exception):
        calcular_razao_critica(custo_ruptura=0.0, custo_excesso=1.0)


def test_interpolacao_quantil_exata_e_monotona():
    """Interpolacao linear bate valores exatos e corrige cruzamento de quantis."""
    matriz = np.array(
        [
            [10.0, 20.0, 30.0, 40.0, 50.0],
            [15.0, 12.0, 25.0, 30.0, 40.0],  # linha 2 com cruzamento P70 < P50
        ]
    )
    niveis = (0.50, 0.70, 0.80, 0.90, 0.95)
    alvos = np.array([0.75, 0.70])
    pedidos = interpolar_quantil_otimo(matriz, niveis, alvos)

    assert abs(pedidos[0] - 25.0) < 1e-9
    assert abs(pedidos[1] - 15.0) < 1e-9  # P70 corrigido para >= P50


def test_newsvendor_vence_mediana_em_custo_assimetrico():
    """Sob demanda normal e custo de ruptura muito maior que excesso, pedir no quantil
    otimo Newsvendor tem custo esperado estritamente menor que pedir na mediana (P50).
    """
    rng = np.random.default_rng(7)
    n = 5000
    demanda = np.clip(rng.normal(loc=100.0, scale=25.0, size=n), 0.0, None)
    # Quantis teoricos da mesma distribuicao
    from scipy.stats import norm

    quantis = (0.50, 0.70, 0.80, 0.90, 0.95)
    df = pd.DataFrame(
        {
            "perfil_economico": ["mercearia_seco"] * n,
            "vendas": demanda,
        }
    )
    for q in quantis:
        df[f"prev_q{int(round(q * 100)):02d}"] = norm.ppf(q, loc=100.0, scale=25.0)

    df_nv = aplicar_newsvendor_nas_previsoes(df, PERFIS_ECONOMICOS, quantis)
    res_p50 = avaliar_politica_dataframe(df_nv, "prev_q50", "p50")
    res_nv = avaliar_politica_dataframe(df_nv, "pedido_newsvendor", "newsvendor")

    custo_p50 = next(r.custo_total for r in res_p50 if r.perfil == "consolidado")
    custo_nv = next(r.custo_total for r in res_nv if r.perfil == "consolidado")

    assert custo_nv < custo_p50 * 0.75
    assert conferir_totais_financeiros_duckdb(df_nv, "pedido_newsvendor", res_nv)


def test_conferencia_duckdb_detecta_divergencia():
    """Se o resultado pandas for adulterado, a conferencia independente DuckDB falha."""
    df = pd.DataFrame(
        {
            "perfil_economico": ["perecivel_curto", "mercearia_seco"],
            "vendas": [100.0, 50.0],
            "pedido": [90.0, 60.0],
        }
    )
    res = avaliar_politica_dataframe(df, "pedido", "teste")
    assert conferir_totais_financeiros_duckdb(df, "pedido", res)

    # Adultera o custo consolidado e prova que o verificador pega
    res_adulterado = [r.model_copy() for r in res]
    for r in res_adulterado:
        if r.perfil == "consolidado":
            r.custo_total += 10.0
    assert not conferir_totais_financeiros_duckdb(df, "pedido", res_adulterado)


def test_arredondamento_soma_ruptura_mais_excesso_sempre_fecha():
    """Garante que arredondamento de centavos nunca viola o contrato custo_total == ruptura + excesso."""
    # 0.004 + 0.004 = 0.008 (arredonda para 0.01), enquanto cada parcela arredondaria para 0.00
    df = pd.DataFrame(
        {
            "perfil_economico": ["perecivel_curto", "perecivel_curto"],
            "vendas": [1.00125, 1.0],
            "pedido": [1.0, 1.0015384615],
        }
    )
    res = avaliar_politica_dataframe(df, "pedido", "centavos")
    for r in res:
        assert abs(r.custo_total - (r.custo_ruptura_total + r.custo_excesso_total)) < 1e-9

