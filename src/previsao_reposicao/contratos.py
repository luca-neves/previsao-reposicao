"""Contratos de dados (Pydantic v2) para validacao de ingestao, backtest e reposicao."""

from __future__ import annotations

from datetime import date
from pydantic import BaseModel, Field, field_validator


class ResumoQualidadeIngestao(BaseModel):
    """Resumo auditado da ingestao e validacao dos dados reais."""

    total_linhas_brutas: int = Field(gt=0)
    total_linhas_ativas: int = Field(gt=0)
    linhas_pre_inauguracao_removidas: int = Field(ge=0)
    linhas_vendas_negativas: int = Field(ge=0)
    lojas_unicas: int = Field(gt=0)
    familias_unicas: int = Field(gt=0)
    data_minima: date
    data_maxima: date
    datas_ausentes_no_calendario: list[str]
    nulos_petroleo_antes_ffill: int = Field(ge=0)
    nulos_petroleo_apos_ffill: int = Field(ge=0)
    conferencia_duckdb_vs_pandas_ok: bool


class ParametrosNewsvendor(BaseModel):
    """Parametros economicos por perfil, validados para evitar divisao por zero ou sinal trocado."""

    custo_ruptura: float = Field(gt=0)
    custo_excesso: float = Field(gt=0)

    @property
    def razao_critica(self) -> float:
        return self.custo_ruptura / (self.custo_ruptura + self.custo_excesso)


class MetricaModelo(BaseModel):
    """Metricas tecnicas de previsao em uma janela ou consolidado."""

    modelo: str
    janela: str
    wape: float = Field(ge=0)
    rmsle: float = Field(ge=0)
    mae: float = Field(ge=0)
    vies_percentual: float
    pinball_medio: float | None = Field(default=None, ge=0)
    cobertura_p50: float | None = Field(default=None, ge=0, le=1)
    cobertura_p80: float | None = Field(default=None, ge=0, le=1)
    cobertura_p90: float | None = Field(default=None, ge=0, le=1)


class ResultadoFinanceiroPolitica(BaseModel):
    """Resultado financeiro consolidado de uma politica de reposicao no backtest."""

    politica: str
    perfil: str
    unidades_demanda_real: float = Field(ge=0)
    unidades_pedidas: float = Field(ge=0)
    unidades_ruptura: float = Field(ge=0)
    unidades_excesso: float = Field(ge=0)
    taxa_atendimento: float = Field(ge=0, le=1)
    custo_ruptura_total: float = Field(ge=0)
    custo_excesso_total: float = Field(ge=0)
    custo_total: float = Field(ge=0)

    @field_validator("custo_total")
    @classmethod
    def conferir_soma_custos(cls, valor: float, info) -> float:
        dados = info.data
        if "custo_ruptura_total" in dados and "custo_excesso_total" in dados:
            esperado = dados["custo_ruptura_total"] + dados["custo_excesso_total"]
            if abs(valor - esperado) > 1e-2:
                raise ValueError(
                    f"custo_total ({valor}) diverge da soma ruptura+excesso ({esperado})"
                )
        return valor
