"""Testes de metricas de previsao, PSI/drift e geracao do painel HTML."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from previsao_reposicao.diagnostico import calcular_psi, classificar_psi
from previsao_reposicao.modelos import calcular_pinball_loss, calcular_rmsle, calcular_wape
from previsao_reposicao.painel import gerar_painel_html


def test_metricas_previsao_casos_conhecidos():
    y_real = np.array([10.0, 20.0, 30.0])
    y_prev = np.array([12.0, 18.0, 30.0])

    # Soma erro abs = 4, soma real = 60 -> WAPE = 4/60
    assert abs(calcular_wape(y_real, y_prev) - (4.0 / 60.0)) < 1e-9
    assert calcular_rmsle(y_real, y_real) == 0.0
    assert calcular_rmsle(y_real, y_prev) > 0.0

    # Pinball loss no quantil 0.5 e exatamente metade do MAE
    mae = float(np.mean(np.abs(y_real - y_prev)))
    assert abs(calcular_pinball_loss(y_real, y_prev, 0.5) - mae / 2.0) < 1e-9


def test_psi_separa_distribuicao_estavel_de_drift_critico():
    rng = np.random.default_rng(99)
    ref = rng.normal(100.0, 15.0, size=5000)
    estavel = rng.normal(100.5, 15.0, size=5000)
    deslocada = rng.normal(135.0, 20.0, size=5000)

    psi_estavel = calcular_psi(ref, estavel)
    psi_critico = calcular_psi(ref, deslocada)

    assert classificar_psi(psi_estavel) == "estavel"
    assert classificar_psi(psi_critico) == "critico"
    assert psi_critico > 0.25


def test_gerar_painel_html_escapa_fechamento_script(tmp_path: Path):
    """Garante que `</script>` nos dados JSON nao quebra o HTML gerado."""
    fake_json = tmp_path / "res.json"
    fake_json.write_text(json.dumps({"nota": "</script><script>alert(1)</script>"}), encoding="utf-8")
    saida = tmp_path / "painel.html"
    gerar_painel_html(fake_json, saida)
    conteudo = saida.read_text(encoding="utf-8")
    assert "<!doctype html>" in conteudo
    assert "DIREÇÃO" in conteudo
    assert "</script><script>alert(1)</script>" not in conteudo
    assert "<\\/script>" in conteudo
