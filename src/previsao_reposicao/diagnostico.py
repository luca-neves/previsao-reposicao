"""Interpretabilidade com SHAP (TreeExplainer) e deteccao de drift temporal (PSI e KS)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import shap
from scipy import stats

from .features import COLUNAS_FEATURES


ROTULOS_FEATURES: dict[str, str] = {
    "vendas_media_mesmo_dow_4s": "Média mesmo dia da semana (4 sem.)",
    "vendas_media_7d_d14": "Média móvel 7d (lag 14d)",
    "vendas_media_14d_d14": "Média móvel 14d (lag 14d)",
    "vendas_media_28d_d14": "Média móvel 28d (lag 14d)",
    "vendas_desvio_28d_d14": "Volatilidade 28d (lag 14d)",
    "vendas_lag_14": "Vendas t-14d",
    "vendas_lag_21": "Vendas t-21d",
    "vendas_lag_28": "Vendas t-28d",
    "vendas_lag_35": "Vendas t-35d",
    "vendas_lag_56": "Vendas t-56d",
    "itens_promocao": "Itens em promoção no dia",
    "promocao_ativa": "Flag promoção ativa",
    "promocao_media_7d": "Média itens em promoção (7d)",
    "dia_semana": "Dia da semana",
    "dia_mes": "Dia do mês",
    "mes": "Mês",
    "semana_ano": "Semana do ano",
    "eh_fim_de_semana": "Fim de semana",
    "eh_dia_pagamento": "Dia de pagamento (15/fim)",
    "feriado_nacional": "Feriado nacional",
    "feriado_regional": "Feriado regional",
    "feriado_local": "Feriado local",
    "dia_trabalho_extra": "Dia de trabalho extra",
    "pos_terremoto": "Janela pós-terremoto (2016)",
    "loja_id": "Loja",
    "familia": "Família de produto",
    "perfil_economico": "Perfil econômico",
    "tipo_loja": "Tipo de loja",
    "cluster_loja": "Cluster da loja",
    "cidade": "Cidade",
    "estado": "Estado",
    "razao_tendencia_7_28": "Tendência 7d / 28d",
    "taxa_zeros_28d_d14": "Taxa de dias zerados (28d)",
    "transacoes_media_14d_d14": "Fluxo médio de clientes (14d)",
    "petroleo_lag_14": "Petróleo WTI (lag 14d)",
}


def calcular_shap_resumo(
    modelo,
    df_validacao: pd.DataFrame,
    tamanho_amostra: int = 3500,
    semente: int = 42,
) -> dict:
    """Calcula importancia global e por perfil economico usando TreeExplainer sobre amostra real."""
    rng = np.random.default_rng(semente)
    n_total = len(df_validacao)
    n_amostra = min(tamanho_amostra, n_total)
    indices = rng.choice(n_total, size=n_amostra, replace=False)
    amostra = df_validacao.iloc[indices].reset_index(drop=True)

    colunas = list(COLUNAS_FEATURES)
    X_amostra = amostra[colunas]

    explainer = shap.TreeExplainer(modelo)
    valores_shap = np.asarray(explainer.shap_values(X_amostra), dtype=np.float64)
    abs_shap = np.abs(valores_shap)

    media_global = abs_shap.mean(axis=0)
    ordem = np.argsort(media_global)[::-1]
    soma_global = float(media_global.sum()) or 1.0

    importancia_global = [
        {
            "feature": colunas[i],
            "rotulo": ROTULOS_FEATURES.get(colunas[i], colunas[i]),
            "shap_medio_abs": round(float(media_global[i]), 5),
            "participacao_pct": round(float(media_global[i] / soma_global * 100.0), 2),
        }
        for i in ordem[:12]
    ]

    por_perfil: dict[str, list[dict[str, float | str]]] = {}
    perfis_col = amostra["perfil_economico"].astype(str).to_numpy()
    for perfil in ("perecivel_curto", "semiperecivel", "mercearia_seco"):
        mascara = perfis_col == perfil
        if not np.any(mascara):
            continue
        medias_p = abs_shap[mascara].mean(axis=0)
        soma_p = float(medias_p.sum()) or 1.0
        ordem_p = np.argsort(medias_p)[::-1]
        por_perfil[perfil] = [
            {
                "feature": colunas[i],
                "rotulo": ROTULOS_FEATURES.get(colunas[i], colunas[i]),
                "shap_medio_abs": round(float(medias_p[i]), 5),
                "participacao_pct": round(float(medias_p[i] / soma_p * 100.0), 2),
            }
            for i in ordem_p[:6]
        ]

    return {
        "amostra_observacoes": int(n_amostra),
        "escala": "log1p(vendas)",
        "global_top12": importancia_global,
        "por_perfil_top6": por_perfil,
    }


def calcular_psi(referencia: np.ndarray, atual: np.ndarray, n_faixas: int = 10) -> float:
    """Calcula Population Stability Index (PSI) usando quebras quantilicas da referencia."""
    ref = referencia[np.isfinite(referencia)]
    cur = atual[np.isfinite(atual)]
    if len(ref) == 0 or len(cur) == 0:
        return 0.0

    cortes = np.unique(np.quantile(ref, np.linspace(0.0, 1.0, n_faixas + 1)))
    if len(cortes) < 3:
        return 0.0
    cortes[0] = -np.inf
    cortes[-1] = np.inf

    cont_ref, _ = np.histogram(ref, bins=cortes)
    cont_cur, _ = np.histogram(cur, bins=cortes)

    eps = 1e-6
    prop_ref = np.clip(cont_ref / len(ref), eps, None)
    prop_cur = np.clip(cont_cur / len(cur), eps, None)
    return float(np.sum((prop_cur - prop_ref) * np.log(prop_cur / prop_ref)))


def classificar_psi(psi: float) -> str:
    if psi < 0.10:
        return "estavel"
    if psi < 0.25:
        return "atencao"
    return "critico"


def calcular_drift_temporal(
    df_features: pd.DataFrame,
    ref_inicio: str = "2017-03-01",
    ref_fim: str = "2017-05-31",
    atual_inicio: str = "2017-06-21",
    atual_fim: str = "2017-08-15",
) -> dict:
    """Compara distribuicoes entre trimestre de referencia e periodo recente de backtest."""
    ref_df = df_features[
        (df_features["data"] >= pd.Timestamp(ref_inicio))
        & (df_features["data"] <= pd.Timestamp(ref_fim))
    ]
    atual_df = df_features[
        (df_features["data"] >= pd.Timestamp(atual_inicio))
        & (df_features["data"] <= pd.Timestamp(atual_fim))
    ]

    variaveis = [
        ("vendas", "Demanda diária (vendas)"),
        ("itens_promocao", "Itens em promoção"),
        ("vendas_media_28d_d14", "Média móvel 28d (lag 14d)"),
        ("transacoes_media_14d_d14", "Fluxo médio de clientes"),
        ("petroleo_lag_14", "Petróleo WTI (lag 14d)"),
    ]

    itens = []
    for col, rotulo in variaveis:
        v_ref = ref_df[col].to_numpy(dtype=np.float64)
        v_cur = atual_df[col].to_numpy(dtype=np.float64)
        v_ref_limpo = v_ref[np.isfinite(v_ref)]
        v_cur_limpo = v_cur[np.isfinite(v_cur)]

        psi = calcular_psi(v_ref_limpo, v_cur_limpo)
        ks_stat, ks_p = stats.ks_2samp(v_ref_limpo, v_cur_limpo)
        media_ref = float(np.mean(v_ref_limpo))
        media_cur = float(np.mean(v_cur_limpo))
        variacao_pct = ((media_cur - media_ref) / media_ref * 100.0) if media_ref != 0 else 0.0

        itens.append(
            {
                "variavel": col,
                "rotulo": rotulo,
                "media_referencia": round(media_ref, 3),
                "media_atual": round(media_cur, 3),
                "variacao_media_pct": round(variacao_pct, 2),
                "psi": round(psi, 4),
                "status_psi": classificar_psi(psi),
                "ks_estatistica": round(float(ks_stat), 4),
                "ks_pvalor": float(f"{ks_p:.3e}"),
            }
        )

    return {
        "periodo_referencia": f"{ref_inicio} a {ref_fim}",
        "periodo_atual": f"{atual_inicio} a {atual_fim}",
        "observacoes_referencia": int(len(ref_df)),
        "observacoes_atual": int(len(atual_df)),
        "variaveis": itens,
    }
