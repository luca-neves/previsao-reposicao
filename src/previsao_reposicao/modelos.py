"""Modelagem (baseline sazonal, LightGBM ponto e quantilico) e backtesting temporal."""

from __future__ import annotations

import time
from dataclasses import dataclass

import lightgbm as lgb
import numpy as np
import pandas as pd

from .configuracao import JANELAS_BACKTEST, QUANTIS_MODELO
from .contratos import MetricaModelo
from .features import COLUNAS_CATEGORICAS, COLUNAS_FEATURES


@dataclass
class ResultadoBacktest:
    """Saida consolidada do rolling-origin backtesting."""

    previsoes: pd.DataFrame
    metricas: list[MetricaModelo]
    calibracao_quantis: list[dict[str, float | str]]
    modelo_ponto_final: lgb.LGBMRegressor
    modelo_q80_final: lgb.LGBMRegressor
    amostra_validacao_final: pd.DataFrame
    tempo_treino_segundos: float


def calcular_wape(y_real: np.ndarray, y_prev: np.ndarray) -> float:
    denom = float(np.sum(np.abs(y_real)))
    if denom == 0.0:
        return 0.0
    return float(np.sum(np.abs(y_real - y_prev)) / denom)


def calcular_rmsle(y_real: np.ndarray, y_prev: np.ndarray) -> float:
    yr = np.clip(y_real, 0.0, None)
    yp = np.clip(y_prev, 0.0, None)
    return float(np.sqrt(np.mean((np.log1p(yr) - np.log1p(yp)) ** 2)))


def calcular_pinball_loss(y_real: np.ndarray, y_prev: np.ndarray, quantil: float) -> float:
    erro = y_real - y_prev
    return float(np.mean(np.maximum(quantil * erro, (quantil - 1.0) * erro)))


def _treinar_lgbm(
    X_treino: pd.DataFrame,
    y_treino_log: np.ndarray,
    objetivo: str,
    alpha: float | None = None,
    n_estimadores: int = 300,
) -> lgb.LGBMRegressor:
    params: dict = {
        "objective": objetivo,
        "n_estimators": n_estimadores,
        "learning_rate": 0.06,
        "num_leaves": 63,
        "min_child_samples": 60,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.8,
        "reg_alpha": 0.5,
        "reg_lambda": 1.0,
        "random_state": 42,
        "n_jobs": -1,
        "verbose": -1,
    }
    if alpha is not None:
        params["alpha"] = alpha

    modelo = lgb.LGBMRegressor(**params)
    modelo.fit(
        X_treino,
        y_treino_log,
        categorical_feature=list(COLUNAS_CATEGORICAS),
    )
    return modelo


def _calcular_metricas_bloco(
    df_bloco: pd.DataFrame,
    nome_janela: str,
    quantis: tuple[float, ...] = QUANTIS_MODELO,
) -> list[MetricaModelo]:
    y_real = df_bloco["vendas"].to_numpy(dtype=np.float64)
    soma_real = float(np.sum(y_real))

    lista: list[MetricaModelo] = []
    for nome_modelo, coluna in (
        ("baseline_sazonal", "prev_baseline"),
        ("lgbm_ponto", "prev_lgbm_ponto"),
        ("lgbm_quantilico_p50", "prev_q50"),
    ):
        y_prev = np.clip(df_bloco[coluna].to_numpy(dtype=np.float64), 0.0, None)
        vies = ((float(np.sum(y_prev)) - soma_real) / soma_real) if soma_real > 0 else 0.0
        extra: dict[str, float | None] = {
            "pinball_medio": None,
            "cobertura_p50": None,
            "cobertura_p80": None,
            "cobertura_p90": None,
        }
        if nome_modelo == "lgbm_quantilico_p50":
            pinballs = [
                calcular_pinball_loss(
                    y_real,
                    df_bloco[f"prev_q{int(round(q * 100)):02d}"].to_numpy(dtype=np.float64),
                    q,
                )
                for q in quantis
            ]
            extra["pinball_medio"] = round(float(np.mean(pinballs)), 4)
            extra["cobertura_p50"] = round(float(np.mean(y_real <= df_bloco["prev_q50"])), 4)
            extra["cobertura_p80"] = round(float(np.mean(y_real <= df_bloco["prev_q80"])), 4)
            extra["cobertura_p90"] = round(float(np.mean(y_real <= df_bloco["prev_q90"])), 4)

        lista.append(
            MetricaModelo(
                modelo=nome_modelo,
                janela=nome_janela,
                wape=round(calcular_wape(y_real, y_prev), 5),
                rmsle=round(calcular_rmsle(y_real, y_prev), 5),
                mae=round(float(np.mean(np.abs(y_real - y_prev))), 4),
                vies_percentual=round(vies, 5),
                **extra,
            )
        )
    return lista


def executar_backtest_temporal(
    df_features: pd.DataFrame,
    janelas: tuple[tuple[str, str, str], ...] = JANELAS_BACKTEST,
    quantis: tuple[float, ...] = QUANTIS_MODELO,
    n_estimadores: int = 300,
) -> ResultadoBacktest:
    """Executa rolling-origin backtesting estrito (treino sempre < inicio_janela)."""
    t0 = time.perf_counter()
    partes_previsao: list[pd.DataFrame] = []
    metricas: list[MetricaModelo] = []

    modelo_ponto_final: lgb.LGBMRegressor | None = None
    modelo_q80_final: lgb.LGBMRegressor | None = None
    amostra_validacao_final: pd.DataFrame | None = None

    colunas_x = list(COLUNAS_FEATURES)

    for nome_janela, inicio_str, fim_str in janelas:
        dt_inicio = pd.Timestamp(inicio_str)
        dt_fim = pd.Timestamp(fim_str)

        # Corte temporal estrito: treino nunca ve nenhum dado da janela ou posterior
        treino = df_features[df_features["data"] < dt_inicio]
        valid = df_features[
            (df_features["data"] >= dt_inicio) & (df_features["data"] <= dt_fim)
        ].copy()

        if treino.empty or valid.empty:
            raise ValueError(f"Janela {nome_janela} ({inicio_str}..{fim_str}) sem dados.")

        X_treino = treino[colunas_x]
        y_treino_log = np.log1p(np.clip(treino["vendas"].to_numpy(dtype=np.float64), 0.0, None))
        X_valid = valid[colunas_x]

        # 1. Baseline sazonal causal (media das 4 ultimas semanas no mesmo dia da semana, lag >= 14)
        baseline = (
            valid["vendas_media_mesmo_dow_4s"]
            .fillna(valid["vendas_media_28d_d14"])
            .fillna(0.0)
            .to_numpy(dtype=np.float64)
        )
        valid["prev_baseline"] = np.clip(baseline, 0.0, None)

        # 2. LightGBM Ponto (treinado em log1p para otimizar RMSLE)
        modelo_ponto = _treinar_lgbm(
            X_treino,
            y_treino_log,
            objetivo="regression",
            n_estimadores=n_estimadores,
        )
        valid["prev_lgbm_ponto"] = np.clip(np.expm1(modelo_ponto.predict(X_valid)), 0.0, None)

        # 3. LightGBM Quantilico (log1p preserva quantis exatos por monotonicidade estrita)
        matriz_q = np.empty((len(valid), len(quantis)), dtype=np.float64)
        modelo_q80_atual: lgb.LGBMRegressor | None = None
        for idx, q in enumerate(quantis):
            modelo_q = _treinar_lgbm(
                X_treino,
                y_treino_log,
                objetivo="quantile",
                alpha=q,
                n_estimadores=n_estimadores,
            )
            matriz_q[:, idx] = np.clip(np.expm1(modelo_q.predict(X_valid)), 0.0, None)
            if abs(q - 0.80) < 1e-6:
                modelo_q80_atual = modelo_q

        # Garante nao-cruzamento de quantis (P50 <= P70 <= P80 <= P90 <= P95)
        matriz_q = np.maximum.accumulate(matriz_q, axis=1)
        for idx, q in enumerate(quantis):
            valid[f"prev_q{int(round(q * 100)):02d}"] = matriz_q[:, idx]

        valid["janela"] = nome_janela
        metricas.extend(_calcular_metricas_bloco(valid, nome_janela, quantis))

        colunas_saida = [
            "janela",
            "data",
            "loja_id",
            "familia",
            "perfil_economico",
            "vendas",
            "itens_promocao",
            "prev_baseline",
            "prev_lgbm_ponto",
            *[f"prev_q{int(round(q * 100)):02d}" for q in quantis],
        ]
        partes_previsao.append(valid[colunas_saida].copy())

        modelo_ponto_final = modelo_ponto
        modelo_q80_final = modelo_q80_atual or modelo_ponto
        amostra_validacao_final = valid

    previsoes_todas = pd.concat(partes_previsao, ignore_index=True)
    metricas.extend(_calcular_metricas_bloco(previsoes_todas, "consolidado", quantis))

    # Calibracao empirica por quantil (todas as janelas + apenas dias com demanda > 0)
    y_all = previsoes_todas["vendas"].to_numpy(dtype=np.float64)
    mask_pos = y_all > 0
    calibracao: list[dict[str, float | str]] = []
    for q in quantis:
        col = f"prev_q{int(round(q * 100)):02d}"
        yp = previsoes_todas[col].to_numpy(dtype=np.float64)
        calibracao.append(
            {
                "quantil_label": f"P{int(round(q * 100))}",
                "quantil_nominal": q,
                "cobertura_empirica_total": round(float(np.mean(y_all <= yp)), 4),
                "cobertura_empirica_ativos": round(float(np.mean(y_all[mask_pos] <= yp[mask_pos])), 4),
                "pinball_loss": round(calcular_pinball_loss(y_all, yp, q), 4),
            }
        )

    assert modelo_ponto_final is not None
    assert modelo_q80_final is not None
    assert amostra_validacao_final is not None

    return ResultadoBacktest(
        previsoes=previsoes_todas,
        metricas=metricas,
        calibracao_quantis=calibracao,
        modelo_ponto_final=modelo_ponto_final,
        modelo_q80_final=modelo_q80_final,
        amostra_validacao_final=amostra_validacao_final,
        tempo_treino_segundos=round(time.perf_counter() - t0, 2),
    )
