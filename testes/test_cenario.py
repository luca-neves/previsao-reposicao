"""Testes do motor generico de cenario: causalidade, execucao ponta a ponta por CSV e multi-cenario."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from previsao_reposicao.cenario import (
    COLUNAS_NUMERICAS_GENERICAS,
    ConfigPerfil,
    ConfiguracaoCenario,
    MapeamentoColunas,
    construir_features_genericas_df,
    executar_cenario_arquivo,
    gerar_janelas_automaticas,
)
from previsao_reposicao.painel import gerar_painel_multi_cenario


def _criar_csv_dominio_sintetico(caminho: Path, n_dias: int = 130) -> None:
    datas = pd.date_range("2025-01-01", periods=n_dias, freq="D")
    rng = np.random.default_rng(77)
    linhas = []
    for loja in ("L1", "L2"):
        for cat, base in (("TERMOLABEIS", 45.0), ("OTC", 140.0)):
            for idx, dt in enumerate(datas):
                saz = 1.25 if dt.day_of_week in (4, 5) else 0.95
                venda = max(0.0, round(base * saz + rng.normal(0, base * 0.12), 2))
                linhas.append(
                    {
                        "dt": dt.strftime("%Y-%m-%d"),
                        "filial": loja,
                        "grupo": cat,
                        "qtd": venda,
                    }
                )
    pd.DataFrame(linhas).to_csv(caminho, index=False)


def test_zero_vazamento_temporal_features_genericas():
    """Altera vendas >= data_corte e prova que nenhuma feature generica na janela [T, T+13] muda."""
    datas = pd.date_range("2025-01-01", periods=100, freq="D")
    rng = np.random.default_rng(11)
    df = pd.DataFrame(
        {
            "data": datas,
            "unidade_id": "U1",
            "familia": "CAT_A",
            "perfil_economico": "padrao",
            "vendas": rng.uniform(10, 100, size=100),
            "itens_promocao": 0,
            "feriado_nacional": 0,
        }
    )
    corte = pd.Timestamp("2025-03-15")
    fim_janela = corte + pd.Timedelta(days=13)

    df_pert = df.copy()
    df_pert.loc[df_pert["data"] >= corte, "vendas"] = 888_888.0

    f_orig = construir_features_genericas_df(df)
    f_pert = construir_features_genericas_df(df_pert)

    r_orig = f_orig[f_orig["data"] <= fim_janela].reset_index(drop=True)
    r_pert = f_pert[f_pert["data"] <= fim_janela].reset_index(drop=True)

    for col in COLUNAS_NUMERICAS_GENERICAS:
        np.testing.assert_allclose(
            r_orig[col].to_numpy(dtype=np.float64),
            r_pert[col].to_numpy(dtype=np.float64),
            rtol=0.0,
            atol=0.0,
            equal_nan=True,
            err_msg=f"Vazamento temporal detectado em feature generica '{col}'",
        )


def test_motor_generico_roda_csv_de_outro_dominio_e_gera_painel(tmp_path: Path):
    """Prova replicacao ponta a ponta: CSV arbitrario -> LightGBM + Newsvendor + SHAP + HTML."""
    csv_arq = tmp_path / "farmacia.csv"
    _criar_csv_dominio_sintetico(csv_arq, n_dias=130)

    cfg = ConfiguracaoCenario(
        id="farmacia_teste",
        titulo="Farmácia — Teste",
        subtitulo="Teste unitário de domínio externo.",
        moeda="R$",
        unidade_demanda="cx",
        fonte="Sintético teste",
        nota_premissa="Premissa de teste.",
        colunas=MapeamentoColunas(data="dt", unidade="filial", categoria="grupo", demanda="qtd"),
        perfis={
            "termolabil": ConfigPerfil(rotulo="Termolábil", custo_ruptura=8.0, custo_excesso=5.0),
            "otc": ConfigPerfil(rotulo="OTC", custo_ruptura=4.0, custo_excesso=0.6),
        },
        mapa_categoria_perfil={"TERMOLABEIS": "termolabil", "OTC": "otc"},
        perfil_padrao="otc",
        janelas_backtest=gerar_janelas_automaticas(pd.Timestamp("2025-05-10"), n_janelas=2, tamanho_dias=10, passo_dias=14),
        dias_historico_treino=150,
    )

    rel = executar_cenario_arquivo(csv_arq, cfg, pasta_saidas=tmp_path / "saidas", n_estimadores=15)
    assert rel["conferencia_financeira_duckdb_ok"] is True
    assert rel["metadados_cenario"]["id"] == "farmacia_teste"
    assert len(rel["por_familia"]) == 2
    assert len(rel["shap"]["global_top12"]) > 0

    # Grade do simulador deve conter tupla de 3 elementos (ruptura, excesso, pedido)
    tupla = next(iter(rel["simulador_grade"]["otc"]["curva_quantil_rup_exc"].values()))
    assert len(tupla) == 3 and tupla[2] >= 0

    # Gera painel multi-cenario com o JSON produzido
    arq_json = tmp_path / "saidas" / "cenarios" / "farmacia_teste.json"
    assert arq_json.exists()
    html_out = tmp_path / "painel.html"
    gerar_painel_multi_cenario([arq_json], html_out)
    html_txt = html_out.read_text(encoding="utf-8")
    assert "farmacia_teste" in html_txt
    assert "Testar seu CSV" in html_txt
