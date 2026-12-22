"""Conferencia de interacao do painel HTML (Playwright Python + Chrome instalado, sem janela).

Uso:
    python -X utf8 testes/conferir_interacao_painel.py
"""

from __future__ import annotations

import sys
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
            f"sim={custo_nv_sim} | kpi={kpi_texto[:140]}",
        )
        badge_perc_inicial = p.locator("#badge-q-perecivel_curto").inner_text()
        checar("q* =" in badge_perc_inicial, "badge de razao critica renderizada", badge_perc_inicial)

        # 2. Alterar slider de custo de ruptura altera q* e custo simulado
        p.evaluate(
            """() => {
                const el = document.getElementById('cu-perecivel_curto');
                el.value = '7.5';
                el.dispatchEvent(new Event('input', { bubbles: true }));
            }"""
        )
        p.wait_for_timeout(150)
        sim_apos = p.locator("#sim-resumo").inner_text()
        badge_perc_apos = p.locator("#badge-q-perecivel_curto").inner_text()
        checar(sim_apos != sim_inicial, "mover slider de ruptura atualiza o custo simulado", sim_apos)
        checar(
            badge_perc_apos != badge_perc_inicial,
            "mover slider atualiza a razao critica q*",
            f"{badge_perc_inicial} -> {badge_perc_apos}",
        )

        # 3. Filtrar tabela para 1 familia e resetar simulador (reset nao pode apagar filtro da tabela)
        p.fill("#busca-familia", "PRODUCE")
        p.wait_for_timeout(150)
        contagem = p.locator("#contagem-familias").inner_text()
        checar(contagem == "1 família exibida", "plural singular correto para 1 familia", contagem)

        p.locator("#btn-reset-sim").click()
        p.wait_for_timeout(150)
        checar(
            p.locator("#sim-resumo").inner_text() == sim_inicial,
            "botao restaurar devolve exatamente o resumo simulado padrao",
        )
        checar(
            p.locator("#contagem-familias").inner_text() == "1 família exibida",
            "restaurar simulador preserva filtro ativo na tabela",
        )

        # Limpa busca e confere 33 familias
        p.fill("#busca-familia", "")
        p.wait_for_timeout(150)
        checar(
            p.locator("#contagem-familias").inner_text() == "33 famílias exibidas",
            "limpar busca mostra todas as 33 familias",
        )

        # 4. Troca de serie temporal no grafico
        resumo_serie_1 = p.locator("#resumo-serie-ativa").inner_text()
        opcoes = p.locator("#seletor-serie option").count()
        checar(opcoes >= 4, f"seletor de series tem opcoes dos 3 perfis ({opcoes})")
        segundo_val = p.locator("#seletor-serie option").nth(2).get_attribute("value")
        p.select_option("#seletor-serie", segundo_val)
        p.wait_for_timeout(150)
        resumo_serie_2 = p.locator("#resumo-serie-ativa").inner_text()
        checar(resumo_serie_2 != resumo_serie_1, "trocar serie atualiza resumo e grafico SVG")

        # 5. Troca de perfil no grafico SHAP
        shap_global = p.locator("#grafico-shap").text_content()
        p.locator("#filtros-shap button[data-perfil='perecivel_curto']").click()
        p.wait_for_timeout(150)
        shap_perc = p.locator("#grafico-shap").text_content()
        checar(shap_perc != shap_global, "filtro SHAP por perfil atualiza os drivers exibidos")

        # 6. Ordenacao da tabela por clique no cabecalho
        primeiro_antes = p.locator("#tabela-familias tbody tr td").first.inner_text()
        p.locator("#tabela-familias th[data-col='familia']").click()
        p.wait_for_timeout(150)
        primeiro_depois = p.locator("#tabela-familias tbody tr td").first.inner_text()
        checar(primeiro_depois != primeiro_antes, "ordenacao por clique no cabecalho funciona")

        # 7. Sem erros de console
        checar(not erros, "zero erros no console ou pageerror", "; ".join(erros[:3]))

        ctx.close()
        navegador.close()

    print(f"\nResumo interacao: {len(falhas)} falha(s).")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
