"""Gera o painel HTML de arquivo unico a partir do modelo `painel.html` e dos JSON de cenario."""
from __future__ import annotations

import json
from pathlib import Path

MODELO = Path(__file__).with_name("painel.html")


def gerar_painel_multi_cenario(caminhos_json: list[Path], caminho_saida: Path) -> Path:
    """Combina um ou mais arquivos JSON de cenario em um unico HTML autonomo multi-cenario."""
    cenarios = [json.loads(p.read_text(encoding="utf-8")) for p in caminhos_json]
    # "</" escapado: um "</script>" dentro do dado fecharia o bloco e quebraria a pagina.
    embutido = json.dumps({"cenarios": cenarios}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_text(
        MODELO.read_text(encoding="utf-8").replace("__JSON_DADOS__", embutido), encoding="utf-8", newline="\n"
    )
    return caminho_saida


def gerar_painel_html(caminho_json: Path, caminho_saida: Path) -> Path:
    """Compatibilidade de cenario unico: delega para `gerar_painel_multi_cenario`."""
    return gerar_painel_multi_cenario([caminho_json], caminho_saida)
