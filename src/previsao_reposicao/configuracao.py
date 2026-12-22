"""Configuracoes centrais, fontes publicas e perfis economicos do projeto."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
PASTA_DADOS_BRUTOS = RAIZ_PROJETO / "dados" / "brutos"
PASTA_DADOS_TRATADOS = RAIZ_PROJETO / "dados" / "tratados"
PASTA_SAIDAS = RAIZ_PROJETO / "saidas"
PASTA_RELATORIO = RAIZ_PROJETO / "relatorio"

# Espelho publico do dataset Corporacion Favorita (Store Sales - Time Series Forecasting)
# Acesso direto por HTTP sem login ou chave de API.
URL_BASE_FAVORITA = (
    "https://huggingface.co/datasets/t4tiana/store-sales-time-series-forecasting/resolve/main"
)

ARQUIVOS_FAVORITA: tuple[str, ...] = (
    "train.csv",
    "stores.csv",
    "holidays_events.csv",
    "oil.csv",
    "transactions.csv",
)

# Horizonte operacional de reposicao (7 dias) e quantis da distribuicao prevista
HORIZONTE_DIAS = 7
QUANTIS_MODELO: tuple[float, ...] = (0.50, 0.70, 0.80, 0.90, 0.95)

# Tres janelas fechadas de validacao temporal (rolling-origin backtesting, 14 dias cada)
# Ultima data do dataset Favorita train.csv e 2017-08-15.
JANELAS_BACKTEST: tuple[tuple[str, str, str], ...] = (
    ("janela_1", "2017-06-21", "2017-07-04"),
    ("janela_2", "2017-07-12", "2017-07-25"),
    ("janela_3", "2017-08-02", "2017-08-15"),
)

# Terremoto de magnitude 7.8 no Equador (evento real documentado no dataset)
DATA_TERREMOTO = "2016-04-16"
DIAS_IMPACTO_TERREMOTO = 21


@dataclass(frozen=True)
class PerfilEconomico:
    """Premissas de custo unitario (em USD simbolico) para politica Newsvendor.

    O dataset Favorita informa unidades vendidas (`sales`), nao preco/custo unitario.
    Estes parametros sao premissas economicas explicitas de simulacao, ajustaveis
    no CLI e no simulador interativo do painel HTML.
    """

    nome: str
    custo_ruptura: float  # cu: margem perdida por unidade nao atendida
    custo_excesso: float  # co: perda por descarte ou custo de carregamento por unidade excedente
    descricao: str

    @property
    def razao_critica(self) -> float:
        """Quantil otimo de Newsvendor: q* = cu / (cu + co)."""
        return self.custo_ruptura / (self.custo_ruptura + self.custo_excesso)


PERFIS_ECONOMICOS: dict[str, PerfilEconomico] = {
    "perecivel_curto": PerfilEconomico(
        nome="perecivel_curto",
        custo_ruptura=3.20,
        custo_excesso=2.60,
        descricao="Validade curta (FLV, padaria, acougue, peixaria, prontos): excesso vira descarte rapido.",
    ),
    "semiperecivel": PerfilEconomico(
        nome="semiperecivel",
        custo_ruptura=3.00,
        custo_excesso=1.20,
        descricao="Resfriados, laticinios, ovos e bebidas: tolera estoque entre ciclos com risco moderado.",
    ),
    "mercearia_seco": PerfilEconomico(
        nome="mercearia_seco",
        custo_ruptura=2.80,
        custo_excesso=0.45,
        descricao="Secos, limpeza e nao-alimentos: excesso custa capital/espaco, ruptura perde venda.",
    ),
}

# Mapeamento das 33 familias do Corporacion Favorita para os 3 perfis economicos
FAMILIAS_PERECIVEL_CURTO: frozenset[str] = frozenset(
    {
        "PRODUCE",
        "BREAD/BAKERY",
        "POULTRY",
        "MEATS",
        "SEAFOOD",
        "PREPARED FOODS",
    }
)

FAMILIAS_SEMIPERECIVEL: frozenset[str] = frozenset(
    {
        "DAIRY",
        "DELI",
        "EGGS",
        "FROZEN FOODS",
        "BEVERAGES",
        "LIQUOR,WINE,BEER",
    }
)


def classificar_perfil_familia(familia: str) -> str:
    """Retorna o nome do perfil economico de uma familia de produtos."""
    fam = familia.strip().upper()
    if fam in FAMILIAS_PERECIVEL_CURTO:
        return "perecivel_curto"
    if fam in FAMILIAS_SEMIPERECIVEL:
        return "semiperecivel"
    return "mercearia_seco"
