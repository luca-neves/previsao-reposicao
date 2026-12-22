"""Testes de integridade temporal: provam ausencia de vazamento (data leakage)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from previsao_reposicao.features import (
    COLUNAS_NUMERICAS,
    DEFASAGEM_MINIMA_CAUSAL,
    construir_features_de_dataframe,
)


def _gerar_base_sintetica(n_dias: int = 120) -> pd.DataFrame:
    datas = pd.date_range("2017-01-01", periods=n_dias, freq="D")
    rng = np.random.default_rng(123)
    linhas = []
    for loja_id in (1, 2):
        for familia, perfil in (("PRODUCE", "perecivel_curto"), ("GROCERY I", "mercearia_seco")):
            vendas = rng.uniform(20, 200, size=n_dias).round(2)
            for idx, dt in enumerate(datas):
                linhas.append(
                    {
                        "data": dt,
                        "loja_id": loja_id,
                        "familia": familia,
                        "perfil_economico": perfil,
                        "vendas": float(vendas[idx]),
                        "itens_promocao": int(idx % 5 == 0),
                        "cidade": "Quito",
                        "estado": "Pichincha",
                        "tipo_loja": "A",
                        "cluster_loja": 5,
                        "transacoes_loja": int(1000 + idx * 3),
                        "preco_petroleo": float(50.0 + (idx % 10)),
                        "feriado_nacional": 0,
                        "feriado_regional": 0,
                        "feriado_local": 0,
                        "dia_trabalho_extra": 0,
                    }
                )
    return pd.DataFrame(linhas)


def test_zero_vazamento_temporal_na_janela_de_14_dias():
    """Altera vendas, transacoes e petroleo a partir da data de corte T e prova que
    NENHUMA feature da janela [T, T+13] muda sequer 1 bit.
    """
    base_original = _gerar_base_sintetica(120)
    data_corte = pd.Timestamp("2017-04-10")
    fim_janela = data_corte + pd.Timedelta(days=DEFASAGEM_MINIMA_CAUSAL - 1)

    base_perturbada = base_original.copy()
    mascara_futuro = base_perturbada["data"] >= data_corte
    base_perturbada.loc[mascara_futuro, "vendas"] = 999_999.0
    base_perturbada.loc[mascara_futuro, "transacoes_loja"] = 999_999
    base_perturbada.loc[mascara_futuro, "preco_petroleo"] = 9_999.0

    feat_orig = construir_features_de_dataframe(base_original)
    feat_pert = construir_features_de_dataframe(base_perturbada)

    # Verifica tanto todo o periodo de treino (< data_corte) quanto toda a janela de previsao [T, T+13]
    recorte_orig = feat_orig[feat_orig["data"] <= fim_janela].reset_index(drop=True)
    recorte_pert = feat_pert[feat_pert["data"] <= fim_janela].reset_index(drop=True)

    colunas_causais = [c for c in COLUNAS_NUMERICAS]
    for col in colunas_causais:
        np.testing.assert_allclose(
            recorte_orig[col].to_numpy(dtype=np.float64),
            recorte_pert[col].to_numpy(dtype=np.float64),
            rtol=0.0,
            atol=0.0,
            equal_nan=True,
            err_msg=f"Vazamento temporal detectado na feature '{col}'!",
        )


def test_primeiro_dia_apos_janela_enxerga_o_corte():
    """Contraprova: garante que o teste acima nao e vacuo — no dia T+14 o lag_14
    deve finalmente enxergar a perturbacao aplicada em T.
    """
    base_original = _gerar_base_sintetica(120)
    data_corte = pd.Timestamp("2017-04-10")
    dia_seguinte_janela = data_corte + pd.Timedelta(days=DEFASAGEM_MINIMA_CAUSAL)

    base_perturbada = base_original.copy()
    base_perturbada.loc[base_perturbada["data"] >= data_corte, "vendas"] = 999_999.0

    feat_orig = construir_features_de_dataframe(base_original)
    feat_pert = construir_features_de_dataframe(base_perturbada)

    orig_lag = feat_orig.loc[feat_orig["data"] == dia_seguinte_janela, "vendas_lag_14"].to_numpy()
    pert_lag = feat_pert.loc[feat_pert["data"] == dia_seguinte_janela, "vendas_lag_14"].to_numpy()

    assert np.all(pert_lag == 999_999.0)
    assert not np.allclose(orig_lag, pert_lag)
