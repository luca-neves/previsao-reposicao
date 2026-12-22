"""Interface de linha de comando (`python -m previsao_reposicao`)."""

from __future__ import annotations

import argparse
import sys

from .configuracao import PASTA_DADOS_BRUTOS, PASTA_DADOS_TRATADOS, PASTA_RELATORIO, PASTA_SAIDAS
from .ingestao import baixar_dados_brutos, preparar_base_tratada
from .pipeline import executar_pipeline_completo


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="previsao-reposicao",
        description="Previsao probabilistica de demanda e politica Newsvendor (Corporacion Favorita).",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p_baixar = sub.add_parser("baixar", help="Baixa os 5 CSVs do dataset Favorita sem login.")
    p_baixar.add_argument("--forcar", action="store_true", help="Sobrescreve arquivos existentes.")

    sub.add_parser("preparar", help="Valida e gera o Parquet tratado em DuckDB.")

    p_exec = sub.add_parser(
        "executar",
        help="Executa pipeline completo (ingestao, backtest, Newsvendor, SHAP, drift e painel).",
    )
    p_exec.add_argument(
        "--arvores",
        type=int,
        default=300,
        help="Numero de arvores por modelo LightGBM (padrao: 300).",
    )
    p_exec.add_argument("--forcar-download", action="store_true", help="Rebaixa os CSVs brutos.")
    p_exec.add_argument(
        "--sem-painel",
        action="store_true",
        help="Nao gera o arquivo relatorio/painel.html ao final.",
    )

    sub.add_parser("painel", help="Gera relatorio/painel.html a partir de saidas/resultado_completo.json.")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = construir_parser().parse_args(argv)

    if args.comando == "baixar":
        arqs = baixar_dados_brutos(PASTA_DADOS_BRUTOS, sobrescrever=args.forcar)
        print(f"Arquivos prontos ({len(arqs)}): " + ", ".join(a.name for a in arqs))
        return 0

    if args.comando == "preparar":
        resumo = preparar_base_tratada(PASTA_DADOS_BRUTOS, PASTA_DADOS_TRATADOS, PASTA_SAIDAS)
        print(
            f"Base tratada pronta: {resumo.total_linhas_ativas:,} linhas ativas "
            f"({resumo.linhas_pre_inauguracao_removidas:,} pre-inauguracao removidas)."
        )
        return 0

    if args.comando == "executar":
        relatorio = executar_pipeline_completo(
            PASTA_DADOS_BRUTOS,
            PASTA_DADOS_TRATADOS,
            PASTA_SAIDAS,
            n_estimadores=args.arvores,
            forcar_download=args.forcar_download,
        )
        fin = {
            (r["politica"], r["perfil"]): r for r in relatorio["financeiro_politicas"]
        }
        c_base = fin[("baseline_sazonal", "consolidado")]["custo_total"]
        c_ponto = fin[("lgbm_ponto", "consolidado")]["custo_total"]
        c_nv = fin[("lgbm_quantilico_newsvendor", "consolidado")]["custo_total"]
        econ = c_base - c_nv
        econ_pct = econ / c_base * 100.0 if c_base > 0 else 0.0
        print(
            f"Backtest concluido em {relatorio['configuracao_backtest']['tempo_treino_segundos']}s | "
            f"Custo Baseline: {c_base:,.2f} | Ponto: {c_ponto:,.2f} | "
            f"Newsvendor: {c_nv:,.2f} (economia: {econ:,.2f} / {econ_pct:.2f}%)"
        )
        if not args.sem_painel:
            from .painel import gerar_painel_html

            caminho = gerar_painel_html(
                PASTA_SAIDAS / "resultado_completo.json",
                PASTA_RELATORIO / "painel.html",
            )
            gerar_painel_html(
                PASTA_SAIDAS / "resultado_completo.json",
                PASTA_RELATORIO.parent / "docs" / "index.html",
            )
            print(f"Painel HTML gerado em: {caminho}")
        return 0

    if args.comando == "painel":
        from .painel import gerar_painel_html

        caminho = gerar_painel_html(
            PASTA_SAIDAS / "resultado_completo.json",
            PASTA_RELATORIO / "painel.html",
        )
        gerar_painel_html(
            PASTA_SAIDAS / "resultado_completo.json",
            PASTA_RELATORIO.parent / "docs" / "index.html",
        )
        print(f"Painel HTML gerado em: {caminho}")
        return 0

    return 1
