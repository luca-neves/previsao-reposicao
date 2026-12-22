"""Conferencia de interacao do painel HTML multi-cenario (Playwright Python + Chrome instalado).

Uso:
    python -X utf8 testes/conferir_interacao_painel.py
"""

from __future__ import annotations

import sys
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

RAIZ = Path(__file__).resolve().parents[1]
PAGINA = (RAIZ / "relatorio" / "painel.html").as_uri()

falhas: list[str] = []


def checar(condicao: bool, descricao: str, detalhe: str = "") -> None:
    prefixo = "ok     " if condicao else "FALHA  "
    extra = f" [{detalhe}]" if detalhe and not condicao else ""
    print(f"{prefixo}{descricao}{extra}")
    if not condicao:
        falhas.append(descricao)


def main() -> int:
    if not (RAIZ / "relatorio" / "painel.html").exists():
        print("FALHA  relatorio/painel.html nao existe.")
        return 1

    with sync_playwright() as pw:
        navegador = pw.chromium.launch(channel="chrome", headless=True)
        ctx = navegador.new_context(viewport={"width": 1920, "height": 1080})
        p = ctx.new_page()
        erros: list[str] = []
        p.on("pageerror", lambda e: erros.append(str(e)))
        p.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)

        p.goto(PAGINA, wait_until="networkidle")
        p.wait_for_timeout(400)

        # 1. Consistencia inicial entre faixa KPI e simulador (mesmo numero em todo lugar)
        kpi_texto = p.locator("#faixa-kpi").inner_text()
        sim_inicial = p.locator("#sim-resumo").inner_text()
        custo_nv_sim = p.locator("#sim-resumo .val").first.inner_text().strip()
        checar(
            custo_nv_sim in kpi_texto,
            "custo Newsvendor no simulador padrao bate exatamente com o KPI do topo",
            f"sim={custo_nv_sim}",
        )

        # 1b. O pedido desenhado no navegador e o mesmo que o pipeline calculou (JSON, outro caminho)
        dados = json.loads((RAIZ / "saidas" / "resultado_completo.json").read_text(encoding="utf-8"))
        checar(
            {s["familia"] for s in dados["series_exemplo"]} == {f["familia"] for f in dados["por_familia"]},
            "toda categoria da tabela tem serie para abrir",
        )
        for familia in ("PRODUCE", "GROCERY I", "BOOKS"):
            p.locator(f"#tabela-familias tr[data-fam='{familia}'] button").click()
            serie = next(s for s in dados["series_exemplo"] if s["familia"] == familia)
            faltou = sum(max(0, d["real"] - d["pedido_nv"]) for d in serie["pontos"])
            na_tela = p.locator("#resumo-serie-ativa b").first.inner_text()
            valor = int("".join(c for c in na_tela.split(" ")[0] if c.isdigit()))
            checar(abs(valor - faltou) <= 1 + faltou * 0.002, f"falta de {familia} na tela = JSON", f"{valor} x {faltou:.1f}")

        # 2. Alterar slider de custo de ruptura altera q* e custo simulado
        badge_perc_inicial = p.locator("#badge-q-perecivel_curto").inner_text()
        p.evaluate(
            """() => {
                const el = document.getElementById('cu-perecivel_curto');
                el.value = '7.5';
                el.dispatchEvent(new Event('input', { bubbles: true }));
            }"""
        )
        p.wait_for_timeout(150)
        checar(p.locator("#sim-resumo").inner_text() != sim_inicial, "mover slider atualiza custo simulado")
        checar(
            p.locator("#badge-q-perecivel_curto").inner_text() != badge_perc_inicial,
            "mover slider atualiza a razao critica q*",
        )

        # 3. Preset de restricao de capital ativa Lagrange (lambda > 0)
        p.locator("#sim-presets button[data-preset='capital_restrito']").click()
        p.wait_for_timeout(150)
        txt_teto = p.locator("#val-teto-estoque").inner_text()
        checar("92%" in txt_teto and "λ =" in txt_teto, "preset capital restrito aciona Lagrange", txt_teto)

        # 4. Filtrar tabela e restaurar simulador (reset nao pode apagar filtro da tabela)
        p.fill("#busca-familia", "PRODUCE")
        p.wait_for_timeout(150)
        checar(
            p.locator("#contagem-familias").inner_text() == "1 categoria exibida",
            "plural singular correto para 1 categoria",
        )
        p.locator("#btn-reset-sim").click()
        p.wait_for_timeout(150)
        checar(
            p.locator("#sim-resumo").inner_text() == sim_inicial,
            "restaurar simulador devolve exatamente o resumo padrao",
        )
        checar(
            p.locator("#contagem-familias").inner_text() == "1 categoria exibida",
            "restaurar simulador preserva filtro ativo na tabela",
        )
        p.fill("#busca-familia", "")
        p.wait_for_timeout(150)

        # 5. Troca de cenario para Walmart M5
        botoes_cen = p.locator("#botoes-cenarios button[data-cenario-idx]")
        n_cens = botoes_cen.count()
        checar(n_cens >= 2, f"barra superior lista multiplos cenarios reais ({n_cens})")
        if n_cens >= 2:
            titulo_1 = p.locator("#titulo-cenario").inner_text()
            botoes_cen.nth(1).click()
            p.wait_for_timeout(250)
            titulo_2 = p.locator("#titulo-cenario").inner_text()
            checar(titulo_2 != titulo_1 and "Walmart" in titulo_2, "troca para cenario Walmart M5 atualiza tela", titulo_2)
            kpi_m5 = p.locator("#faixa-kpi").inner_text()
            custo_m5_sim = p.locator("#sim-resumo .val").first.inner_text().strip()
            checar(custo_m5_sim in kpi_m5, "KPI e simulador padrao batem tambem no cenario Walmart M5", custo_m5_sim)

        # 6. Modo Testar seu CSV no navegador (100% local)
        p.locator("#aba-testar-csv").click()
        p.wait_for_timeout(200)
        checar(p.locator("#visao-csv").is_visible(), "aba Testar seu CSV abre visao local")
        checar(not p.locator("#visao-cenario").is_visible(), "visao de cenario fica oculta no modo CSV")
        p.locator("#btn-exemplo-farmacia").click()
        p.wait_for_timeout(250)
        checar(p.locator("#resultado-csv-bloco").is_visible(), "exemplo Farmacia calcula backtest no navegador")
        checar(
            "TERMOLABEIS" in p.locator("#tabela-csv-categorias").inner_text(),
            "tabela do CSV mostra categorias calculadas (TERMOLABEIS)",
        )
        checar(
            "previsao_reposicao rodar" in p.locator("#comando-cli-csv").inner_text(),
            "comando CLI gerado automaticamente para replicacao completa",
        )

        # Volta ao cenario principal
        p.locator("#botoes-cenarios button[data-cenario-idx]").first.click()
        p.wait_for_timeout(200)
        checar(p.locator("#visao-cenario").is_visible(), "retorno ao cenario principal funciona")

        # 7. Sem erros de console
        checar(not erros, "zero erros no console ou pageerror", "; ".join(erros[:3]))

        ctx.close()
        navegador.close()

    print(f"\nResumo interacao: {len(falhas)} falha(s).")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
