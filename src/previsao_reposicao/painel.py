"""Gerador do painel HTML interativo autonomo (regime bancada, zero dependencia de CDN)."""

from __future__ import annotations

import json
from pathlib import Path


HTML_TEMPLATE = """<!doctype html>
<!--
DIREÇÃO
Assunto e leitor: previsão probabilística de demanda e política de reposição Newsvendor no varejo alimentar (Corporación Favorita); recrutador técnico, cientista de dados ou gestor de abastecimento avaliando o projeto no navegador.
Regime: bancada.
Referência: folha de pedido de abastecimento de centro de distribuição e quadro de controle de ruptura e quebra por família.
Paleta: papel frio #F6F7F5 (fundo da página) · superfície #FFFFFF (blocos e tabelas) · grafite #19211F (texto principal) · ardósia #51605B (texto secundário) · pinho #1F5B4D (destaque único: série Newsvendor e seleção) · carmim #A62B2B (ruptura e alerta crítico) · âmbar #9A5B13 (atenção de drift e excesso).
Tipografia: IBM Plex Sans (interface, títulos e números tabulares) · IBM Plex Mono (apenas fórmulas de razão crítica e códigos de quantil).
Composição: malha de bancada ocupando até 1760 px com áreas nomeadas; topo com resumo de backtest e quatro indicadores principais sem cartão genérico; em seguida simulador econômico Newsvendor ao lado do gráfico de série temporal (real × P50 × faixa P50–P95 × pedido ótimo); depois calibração de quantis e importância SHAP lado a lado; por fim diagnóstico de drift (PSI/KS) e tabela ordenável das 33 famílias.
Ordem de leitura: 1) economia financeira líquida da política Newsvendor contra o baseline sazonal e o LightGBM ponto; 2) impacto da escolha de custos de ruptura e excesso no simulador interativo; 3) aderência diária da faixa probabilística nas séries reais; 4) calibração dos quantis, drivers SHAP e estabilidade temporal (drift); 5) detalhamento auditável por família.
Motion: apenas transição curta (140 ms) em hover/foco e realce breve em mudança de valor no simulador; nada se move em repouso.
Recusado: tema escuro com neon, cartões idênticos com ícones e bordas arredondadas grandes, animações de entrada por rolagem e dependência de bibliotecas externas via CDN.
-->
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Previsão Probabilística e Reposição Newsvendor — Corporación Favorita</title>
<style>
  :root {
    --papel: #F6F7F5;
    --superficie: #FFFFFF;
    --superficie-suave: #EEF2F0;
    --texto: #19211F;
    --texto-sec: #4E5D58;
    --fio: #D4DDD9;
    --fio-forte: #B5C3BD;
    --destaque: #1F5B4D;
    --destaque-suave: #E3EFEA;
    --ruptura: #A62B2B;
    --ruptura-suave: #FBEAEA;
    --atencao: #9A5B13;
    --atencao-suave: #FCF3E4;
    --ok: #1E6B47;
    --ok-suave: #E4F3EC;
    --fonte-sans: "IBM Plex Sans", "Segoe UI", system-ui, -apple-system, sans-serif;
    --fonte-mono: "IBM Plex Mono", "Cascadia Mono", Consolas, monospace;
  }

  *, *::before, *::after { box-sizing: border-box; }
  [hidden] { display: none !important; }

  html {
    background: var(--papel);
    color: var(--texto);
    font-family: var(--fonte-sans);
    font-size: 14px;
    line-height: 1.45;
    scrollbar-color: var(--fio-forte) var(--papel);
  }

  body {
    margin: 0;
    padding: 0;
    background: var(--papel);
    color: var(--texto);
  }

  ::selection {
    background: var(--destaque);
    color: #FFFFFF;
  }

  :focus-visible {
    outline: 2px solid var(--destaque);
    outline-offset: 2px;
  }

  .pagina {
    max-width: 1760px;
    margin: 0 auto;
    padding: 20px 28px 40px;
  }

  /* Cabecalho de bancada */
  .cabecalho {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    padding-bottom: 14px;
    border-bottom: 2px solid var(--texto);
    margin-bottom: 18px;
  }

  .cabecalho h1 {
    margin: 0;
    font-size: 24px;
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.15;
    text-wrap: balance;
  }

  .subtitulo {
    margin: 5px 0 0;
    color: var(--texto-sec);
    font-size: 13.5px;
    max-width: 82ch;
    text-wrap: pretty;
  }

  .meta-fonte {
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    font-size: 12.5px;
    color: var(--texto-sec);
    font-variant-numeric: tabular-nums;
  }

  .meta-fonte span {
    padding-left: 12px;
    border-left: 1px solid var(--fio-forte);
  }

  .meta-fonte span:first-child {
    padding-left: 0;
    border-left: none;
  }

  .aviso-premissa {
    background: var(--superficie);
    border: 1px solid var(--fio);
    border-left: 3px solid var(--destaque);
    padding: 9px 14px;
    font-size: 12.5px;
    color: var(--texto-sec);
    margin-bottom: 18px;
    border-radius: 2px;
  }

  .aviso-premissa strong {
    color: var(--texto);
  }

  /* Faixa principal de indicadores (fios, sem cartoes iguais) */
  .faixa-kpi {
    display: grid;
    grid-template-columns: 1.45fr 1fr 1fr 1fr;
    gap: 0;
    background: var(--superficie);
    border: 1px solid var(--fio);
    border-radius: 3px;
    margin-bottom: 20px;
  }

  .kpi-bloco {
    padding: 16px 20px;
    border-right: 1px solid var(--fio);
    min-width: 0;
  }

  .kpi-bloco:last-child { border-right: none; }
  .kpi-destaque { background: var(--destaque-suave); }

  .kpi-rotulo {
    font-size: 12px;
    font-weight: 600;
    color: var(--texto-sec);
    margin-bottom: 6px;
  }

  .kpi-valor {
    font-size: 30px;
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
    color: var(--texto);
  }

  .kpi-destaque .kpi-valor { color: var(--destaque); }

  .kpi-detalhe {
    margin-top: 6px;
    font-size: 12px;
    color: var(--texto-sec);
    font-variant-numeric: tabular-nums;
  }

  /* Secoes e grades */
  .grade-duas {
    display: grid;
    grid-template-columns: var(--colunas, 1fr 1fr);
    gap: 20px;
    margin-bottom: 20px;
    align-items: start;
  }

  .grade-duas > * {
    --colunas: initial;
    min-width: 0;
  }

  .painel {
    background: var(--superficie);
    border: 1px solid var(--fio);
    border-radius: 3px;
    padding: 18px 20px;
    min-width: 0;
  }

  .painel-topo {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: baseline;
    gap: 10px;
    padding-bottom: 10px;
    border-bottom: 1px solid var(--fio);
    margin-bottom: 14px;
  }

  .painel h2 {
    margin: 0;
    font-size: 16px;
    font-weight: 700;
    color: var(--texto);
  }

  .painel-legenda {
    font-size: 12px;
    color: var(--texto-sec);
  }

  /* Controles de bancada */
  .controles-linha {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }

  select, input[type="search"] {
    font-family: var(--fonte-sans);
    font-size: 13px;
    color: var(--texto);
    background: var(--superficie);
    border: 1px solid var(--fio-forte);
    border-radius: 3px;
    padding: 5px 10px;
    height: 32px;
  }

  button.btn {
    font-family: var(--fonte-sans);
    font-size: 12.5px;
    font-weight: 600;
    color: var(--texto);
    background: var(--superficie-suave);
    border: 1px solid var(--fio-forte);
    border-radius: 3px;
    padding: 5px 12px;
    height: 32px;
    cursor: pointer;
    transition: background-color 140ms ease, border-color 140ms ease;
  }

  button.btn:hover {
    background: var(--destaque-suave);
    border-color: var(--destaque);
  }

  button.btn-ativo {
    background: var(--destaque);
    border-color: var(--destaque);
    color: #FFFFFF;
  }

  button.btn-ativo:hover {
    background: #17473B;
  }

  /* Simulador Newsvendor */
  .sim-perfis {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 14px;
  }

  .sim-perfil {
    background: var(--papel);
    border: 1px solid var(--fio);
    border-radius: 3px;
    padding: 11px 12px;
  }

  .sim-perfil-cab {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 6px;
    margin-bottom: 8px;
  }

  .sim-perfil-nome {
    font-weight: 700;
    font-size: 13px;
  }

  .sim-q-badge {
    font-family: var(--fonte-mono);
    font-size: 12px;
    font-weight: 600;
    color: var(--destaque);
    background: var(--destaque-suave);
    padding: 2px 6px;
    border-radius: 2px;
    font-variant-numeric: tabular-nums;
  }

  .controle-slider {
    margin-bottom: 8px;
  }

  .controle-slider:last-child { margin-bottom: 0; }

  .controle-slider label {
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    color: var(--texto-sec);
    margin-bottom: 2px;
    font-variant-numeric: tabular-nums;
  }

  .controle-slider strong {
    color: var(--texto);
    font-variant-numeric: tabular-nums;
  }

  .controle-slider input[type="range"] {
    width: 100%;
    accent-color: var(--destaque);
    margin: 0;
    cursor: pointer;
  }

  .sim-resumo {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--fio);
  }

  .sim-metrica {
    font-variant-numeric: tabular-nums;
  }

  .sim-metrica .rot {
    font-size: 11.5px;
    color: var(--texto-sec);
  }

  .sim-metrica .val {
    font-size: 18px;
    font-weight: 700;
    margin-top: 2px;
    font-variant-numeric: tabular-nums;
  }

  .sim-metrica .sub {
    font-size: 11.5px;
    color: var(--texto-sec);
    margin-top: 2px;
    font-variant-numeric: tabular-nums;
  }

  .val-positivo { color: var(--ok); }
  .val-ruptura { color: var(--ruptura); }

  /* Area SVG responsiva */
  .grafico-caixa {
    width: 100%;
    min-height: 280px;
    position: relative;
  }

  .grafico-caixa svg {
    display: block;
    width: 100%;
    height: auto;
  }

  .legenda-inline {
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    font-size: 12px;
    color: var(--texto-sec);
    margin-top: 8px;
  }

  .legenda-item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }

  .amostra-cor {
    display: inline-block;
    width: 14px;
    height: 3px;
    border-radius: 1px;
  }

  .amostra-faixa {
    display: inline-block;
    width: 14px;
    height: 10px;
    border-radius: 1px;
  }

  /* Tabelas tecnicas */
  .tabela-wrap {
    width: 100%;
    overflow-x: auto;
    max-height: 480px;
    border-top: 1px solid var(--fio);
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }

  th, td {
    padding: 8px 10px;
    border-bottom: 1px solid var(--fio);
    text-align: left;
    vertical-align: middle;
  }

  th {
    position: sticky;
    top: 0;
    background: var(--superficie-suave);
    font-weight: 600;
    font-size: 12px;
    color: var(--texto);
    white-space: nowrap;
    z-index: 1;
  }

  th.ordenavel { cursor: pointer; user-select: none; }
  th.ordenavel:hover { background: var(--destaque-suave); }

  th.num, td.num {
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  tbody tr:hover {
    background: #F3F6F4;
  }

  .selo {
    display: inline-block;
    padding: 2px 7px;
    font-size: 11.5px;
    font-weight: 600;
    border-radius: 2px;
    white-space: nowrap;
  }

  .selo-estavel { background: var(--ok-suave); color: var(--ok); }
  .selo-atencao { background: var(--atencao-suave); color: var(--atencao); }
  .selo-critico { background: var(--ruptura-suave); color: var(--ruptura); }
  .selo-perfil { background: var(--superficie-suave); color: var(--texto-sec); }

  .barra-celula {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    justify-content: flex-end;
    width: 100%;
  }

  .barra-trilho {
    width: 72px;
    height: 7px;
    background: var(--superficie-suave);
    border-radius: 1px;
    overflow: hidden;
    flex-shrink: 0;
  }

  .barra-preenchimento {
    height: 100%;
    background: var(--destaque);
  }

  .rodape-bloco {
    margin-top: 10px;
    font-size: 11.5px;
    color: var(--texto-sec);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 8px;
    font-variant-numeric: tabular-nums;
  }

  .formula {
    font-family: var(--fonte-mono);
    font-size: 12px;
    color: var(--texto);
  }

  @media (max-width: 1120px) {
    .faixa-kpi { grid-template-columns: 1fr 1fr; }
    .kpi-bloco { border-bottom: 1px solid var(--fio); }
    .grade-duas { grid-template-columns: 1fr; }
    .sim-perfis { grid-template-columns: 1fr; }
  }

  @media (max-width: 640px) {
    .pagina { padding: 14px 14px 28px; }
    .faixa-kpi { grid-template-columns: 1fr; }
    .kpi-bloco { border-right: none; }
    .sim-resumo { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<main class="pagina">
  <header class="cabecalho">
    <div>
      <h1>Previsão probabilística de demanda e política de reposição</h1>
      <p class="subtitulo">Backtest temporal em três janelas fechadas (54 lojas, 33 famílias, Corporación Favorita) ligando previsão quantílica em LightGBM à decisão econômica de compra via razão crítica de Newsvendor.</p>
    </div>
    <div class="meta-fonte" id="meta-fonte"></div>
  </header>

  <div class="aviso-premissa">
    <strong>Premissa econômica explícita:</strong> a base pública Corporación Favorita registra demanda diária em unidades (<code>sales</code>), sem preço ou margem unitária. Os custos unitários de ruptura (<em>c<sub>u</sub></em>) e excesso/perda (<em>c<sub>o</sub></em>) abaixo são parâmetros econômicos transparentes de simulação, calibrados por perecibilidade e ajustáveis em tempo real no simulador.
  </div>

  <section class="faixa-kpi" id="faixa-kpi" aria-label="Indicadores principais do backtest"></section>

  <div class="grade-duas" style="--colunas: 1.08fr 1fr;">
    <section class="painel" aria-label="Simulador econômico Newsvendor">
      <div class="painel-topo">
        <div>
          <h2>Simulador de política Newsvendor</h2>
          <div class="painel-legenda">Recalcula sobre a grade real de previsões do backtest (<span class="formula">q* = c_u / (c_u + c_o)</span>).</div>
        </div>
        <button type="button" class="btn" id="btn-reset-sim">Restaurar premissas padrão</button>
      </div>

      <div class="sim-perfis" id="sim-perfis"></div>

      <div class="sim-resumo" id="sim-resumo"></div>

      <div class="tabela-wrap" style="margin-top: 12px; max-height: 220px;">
        <table id="tabela-politicas">
          <thead>
            <tr>
              <th>Política avaliada</th>
              <th class="num">Taxa atendimento</th>
              <th class="num">Custo ruptura ($)</th>
              <th class="num">Custo excesso ($)</th>
              <th class="num">Custo total ($)</th>
              <th class="num">Vs. baseline</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
      <div class="rodape-bloco">
        <span>Conferência financeira independente DuckDB × pandas: <strong id="status-conferencia">verificado</strong></span>
        <span id="rodape-obs-backtest"></span>
      </div>
    </section>

    <section class="painel" aria-label="Série temporal real versus previsão probabilística">
      <div class="painel-topo">
        <div>
          <h2>Demanda diária real × faixa probabilística</h2>
          <div class="painel-legenda" id="legenda-serie">Última janela fechada (02/08/2017 a 15/08/2017)</div>
        </div>
        <div class="controles-linha">
          <label for="seletor-serie" style="font-size:12px;color:var(--texto-sec);">Série:</label>
          <select id="seletor-serie"></select>
        </div>
      </div>
      <div class="grafico-caixa" id="grafico-serie"></div>
      <div class="legenda-inline">
        <span class="legenda-item"><span class="amostra-cor" style="background:#19211F;height:2.5px;"></span>Real (vendas)</span>
        <span class="legenda-item"><span class="amostra-cor" style="background:#1F5B4D;height:2.5px;"></span>Pedido Newsvendor</span>
        <span class="legenda-item"><span class="amostra-cor" style="background:#7A8A84;border-top:2px dashed #7A8A84;height:0;"></span>Baseline sazonal</span>
        <span class="legenda-item"><span class="amostra-faixa" style="background:rgba(31,91,77,0.16);border:1px solid rgba(31,91,77,0.35);"></span>Faixa P50–P95</span>
      </div>
      <div class="rodape-bloco" id="resumo-serie-ativa"></div>
    </section>
  </div>

  <div class="grade-duas" style="--colunas: 1fr 1.15fr;">
    <section class="painel" aria-label="Calibração dos quantis e métricas de backtest">
      <div class="painel-topo">
        <div>
          <h2>Calibração dos quantis e acurácia temporal</h2>
          <div class="painel-legenda">Cobertura empírica medida nas 3 janelas fechadas contra o quantil nominal.</div>
        </div>
      </div>
      <div class="grafico-caixa" id="grafico-calibracao" style="min-height: 235px;"></div>
      <div class="tabela-wrap" style="margin-top: 10px; max-height: 230px;">
        <table id="tabela-metricas">
          <thead>
            <tr>
              <th>Modelo</th>
              <th>Janela</th>
              <th class="num">WAPE</th>
              <th class="num">RMSLE</th>
              <th class="num">MAE (un.)</th>
              <th class="num">Viés</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
    </section>

    <section class="painel" aria-label="Importância SHAP por atributo">
      <div class="painel-topo">
        <div>
          <h2>Explicabilidade do modelo (SHAP TreeExplainer)</h2>
          <div class="painel-legenda" id="legenda-shap">Contribuição média absoluta na escala log1p(vendas).</div>
        </div>
        <div class="controles-linha" id="filtros-shap">
          <button type="button" class="btn btn-ativo" data-perfil="global">Global (top 12)</button>
          <button type="button" class="btn" data-perfil="perecivel_curto">Perecível curto</button>
          <button type="button" class="btn" data-perfil="semiperecivel">Semiperecível</button>
          <button type="button" class="btn" data-perfil="mercearia_seco">Mercearia / seco</button>
        </div>
      </div>
      <div class="grafico-caixa" id="grafico-shap" style="min-height: 360px;"></div>
      <div class="rodape-bloco" id="rodape-shap"></div>
    </section>
  </div>

  <section class="painel" style="margin-bottom: 20px;" aria-label="Diagnóstico de drift temporal">
    <div class="painel-topo">
      <div>
        <h2>Monitor de drift temporal (PSI e teste KS)</h2>
        <div class="painel-legenda" id="legenda-drift"></div>
      </div>
    </div>
    <div class="tabela-wrap" style="max-height: 280px;">
      <table id="tabela-drift">
        <thead>
          <tr>
            <th>Variável monitorada</th>
            <th class="num">Média referência</th>
            <th class="num">Média recente</th>
            <th class="num">Variação</th>
            <th class="num">PSI</th>
            <th>Status PSI</th>
            <th class="num">Estatística KS</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </section>

  <section class="painel" aria-label="Desempenho detalhado por família de produto">
    <div class="painel-topo">
      <div>
        <h2>Desempenho por família de produto (33 famílias)</h2>
        <div class="painel-legenda">Clique no cabeçalho para ordenar; premissas padrão de custo.</div>
      </div>
      <div class="controles-linha">
        <select id="filtro-perfil-familia" aria-label="Filtrar por perfil econômico">
          <option value="todos">Todos os perfis</option>
          <option value="perecivel_curto">Perecível curto</option>
          <option value="semiperecivel">Semiperecível</option>
          <option value="mercearia_seco">Mercearia / seco</option>
        </select>
        <input type="search" id="busca-familia" placeholder="Filtrar família..." aria-label="Buscar família">
      </div>
    </div>
    <div class="tabela-wrap">
      <table id="tabela-familias">
        <thead>
          <tr>
            <th class="ordenavel" data-col="familia">Família</th>
            <th class="ordenavel" data-col="perfil">Perfil</th>
            <th class="num ordenavel" data-col="quantil_otimo">q* ótimo</th>
            <th class="num ordenavel" data-col="demanda_real">Demanda real (un.)</th>
            <th class="num ordenavel" data-col="wape_baseline">WAPE baseline</th>
            <th class="num ordenavel" data-col="wape_lgbm">WAPE LightGBM</th>
            <th class="num ordenavel" data-col="custo_baseline">Custo baseline ($)</th>
            <th class="num ordenavel" data-col="custo_newsvendor">Custo Newsvendor ($)</th>
            <th class="num ordenavel" data-col="economia_vs_baseline" aria-sort="descending">Economia ($)</th>
            <th class="num ordenavel" data-col="economia_vs_baseline_pct">Economia (%)</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
    <div class="rodape-bloco">
      <span>Fonte: Corporación Favorita (espelho público HuggingFace) · Base limpa em DuckDB sem linhas pré-inauguração</span>
      <span id="contagem-familias"></span>
    </div>
  </section>
</main>

<script type="application/json" id="dados-painel">__JSON_DADOS__</script>
<script>
(function () {
  "use strict";

  const DADOS = JSON.parse(document.getElementById("dados-painel").textContent);

  const fmtInt = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
  const fmtDec1 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const fmtDec2 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const fmtDec3 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
  const fmtMoeda = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 0 });

  const NOMES_PERFIS = {
    perecivel_curto: "Perecível curto",
    semiperecivel: "Semiperecível",
    mercearia_seco: "Mercearia / seco",
  };

  const NOMES_MODELOS = {
    baseline_sazonal: "Baseline sazonal (4 sem.)",
    lgbm_ponto: "LightGBM ponto (log1p)",
    lgbm_quantilico_p50: "LightGBM quantílico (P50)",
    lgbm_q80_fixo: "LightGBM P80 fixo",
    lgbm_quantilico_newsvendor: "LightGBM Quantílico + Newsvendor",
  };

  function fmtPct(fracao, casas = 1) {
    return (fracao * 100).toLocaleString("pt-BR", {
      minimumFractionDigits: casas,
      maximumFractionDigits: casas,
    }) + "%";
  }

  function fmtSinalPct(pct, casas = 1) {
    const sinal = pct > 0 ? "+" : "";
    return sinal + pct.toLocaleString("pt-BR", {
      minimumFractionDigits: casas,
      maximumFractionDigits: casas,
    }) + "%";
  }

  // 1. Cabecalho e KPIs principais
  const qIng = DADOS.qualidade_ingestao;
  const cfgBt = DADOS.configuracao_backtest;
  document.getElementById("meta-fonte").innerHTML = [
    `<span>Base ativa: <strong>${fmtInt.format(qIng.total_linhas_ativas)}</strong> linhas</span>`,
    `<span>Período: <strong>${qIng.data_minima}</strong> a <strong>${qIng.data_maxima}</strong></span>`,
    `<span>Backtest: <strong>${cfgBt.janelas.length}</strong> janelas (${fmtInt.format(cfgBt.observacoes_backtest)} obs.)</span>`,
  ].join("");

  const finMapa = {};
  for (const r of DADOS.financeiro_politicas) {
    finMapa[`${r.politica}__${r.perfil}`] = r;
  }
  const metMapa = {};
  for (const m of DADOS.metricas_modelos) {
    metMapa[`${m.modelo}__${m.janela}`] = m;
  }

  const cBase = finMapa["baseline_sazonal__consolidado"];
  const cPonto = finMapa["lgbm_ponto__consolidado"];
  const cNv = finMapa["lgbm_quantilico_newsvendor__consolidado"];
  const econBase = cBase.custo_total - cNv.custo_total;
  const econBasePct = (econBase / cBase.custo_total) * 100;
  const econPonto = cPonto.custo_total - cNv.custo_total;
  const econPontoPct = (econPonto / cPonto.custo_total) * 100;
  const mBase = metMapa["baseline_sazonal__consolidado"];
  const mPonto = metMapa["lgbm_ponto__consolidado"];
  const mQ50 = metMapa["lgbm_quantilico_p50__consolidado"];

  document.getElementById("faixa-kpi").innerHTML = `
    <div class="kpi-bloco kpi-destaque">
      <div class="kpi-rotulo">Economia líquida Newsvendor vs. baseline (3 janelas)</div>
      <div class="kpi-valor">$ ${fmtMoeda.format(econBase)} (${fmtDec1.format(econBasePct)}%)</div>
      <div class="kpi-detalhe">Custo $ ${fmtMoeda.format(cNv.custo_total)} vs. $ ${fmtMoeda.format(cBase.custo_total)} no baseline · ${fmtDec1.format(econPontoPct)}% abaixo do LightGBM ponto</div>
    </div>
    <div class="kpi-bloco">
      <div class="kpi-rotulo">Acurácia de previsão (WAPE consolidado)</div>
      <div class="kpi-valor">${fmtPct(mPonto.wape, 1)}</div>
      <div class="kpi-detalhe">Baseline sazonal: ${fmtPct(mBase.wape, 1)} · ganho de ${fmtDec1.format((mBase.wape - mPonto.wape) * 100)} p.p.</div>
    </div>
    <div class="kpi-bloco">
      <div class="kpi-rotulo">Erro logarítmico (RMSLE oficial Favorita)</div>
      <div class="kpi-valor">${fmtDec3.format(mPonto.rmsle)}</div>
      <div class="kpi-detalhe">Baseline sazonal: ${fmtDec3.format(mBase.rmsle)} · quantílico P50: ${fmtDec3.format(mQ50.rmsle)}</div>
    </div>
    <div class="kpi-bloco">
      <div class="kpi-rotulo">Taxa de atendimento da demanda (Newsvendor)</div>
      <div class="kpi-valor">${fmtPct(cNv.taxa_atendimento, 1)}</div>
      <div class="kpi-detalhe">Baseline: ${fmtPct(cBase.taxa_atendimento, 1)} · LightGBM ponto: ${fmtPct(cPonto.taxa_atendimento, 1)}</div>
    </div>
  `;

  document.getElementById("status-conferencia").textContent =
    DADOS.conferencia_financeira_duckdb_ok ? "conferido (divergência < $ 0,05)" : "divergência";
  document.getElementById("rodape-obs-backtest").textContent =
    `Treino completo: ${fmtDec1.format(cfgBt.tempo_treino_segundos)} s · ${fmtInt.format(cfgBt.observacoes_backtest)} previsões`;

  // 2. Simulador Newsvendor interativo sobre a grade real do backtest
  const estadoSim = {};
  function restaurarEstadoSim() {
    for (const [k, p] of Object.entries(DADOS.perfis_economicos)) {
      estadoSim[k] = { cu: p.custo_ruptura, co: p.custo_excesso };
    }
  }
  restaurarEstadoSim();

  function buscarCurvaQuantil(curva, q) {
    const qLim = Math.min(0.95, Math.max(0.50, q));
    const idxBaixo = Math.floor(qLim * 100) / 100;
    const idxAlto = Math.min(0.95, Math.ceil(qLim * 100) / 100);
    const p0 = curva[idxBaixo.toFixed(2)] || curva["0.50"];
    const p1 = curva[idxAlto.toFixed(2)] || p0;
    if (idxAlto === idxBaixo) return p0;
    const peso = (qLim - idxBaixo) / (idxAlto - idxBaixo);
    return [
      p0[0] + (p1[0] - p0[0]) * peso,
      p0[1] + (p1[1] - p0[1]) * peso,
    ];
  }

  function estaNoPadraoSim() {
    for (const [k, p] of Object.entries(DADOS.perfis_economicos)) {
      if (Math.abs(estadoSim[k].cu - p.custo_ruptura) > 1e-6) return false;
      if (Math.abs(estadoSim[k].co - p.custo_excesso) > 1e-6) return false;
    }
    return true;
  }

  function montarControlesSimulador() {
    const cont = document.getElementById("sim-perfis");
    cont.innerHTML = "";
    for (const chave of ["perecivel_curto", "semiperecivel", "mercearia_seco"]) {
      const st = estadoSim[chave];
      const qOtimo = st.cu / (st.cu + st.co);
      const bloco = document.createElement("div");
      bloco.className = "sim-perfil";
      bloco.innerHTML = `
        <div class="sim-perfil-cab">
          <span class="sim-perfil-nome">${NOMES_PERFIS[chave]}</span>
          <span class="sim-q-badge" id="badge-q-${chave}">q* = ${(qOtimo * 100).toFixed(1)}%</span>
        </div>
        <div class="controle-slider">
          <label for="cu-${chave}">
            <span>Custo ruptura (c<sub>u</sub>)</span>
            <strong id="val-cu-${chave}">$ ${fmtDec2.format(st.cu)}</strong>
          </label>
          <input type="range" id="cu-${chave}" min="0.5" max="8.0" step="0.1" value="${st.cu}">
        </div>
        <div class="controle-slider">
          <label for="co-${chave}">
            <span>Custo excesso (c<sub>o</sub>)</span>
            <strong id="val-co-${chave}">$ ${fmtDec2.format(st.co)}</strong>
          </label>
          <input type="range" id="co-${chave}" min="0.1" max="5.0" step="0.05" value="${st.co}">
        </div>
      `;
      cont.appendChild(bloco);

      const inCu = bloco.querySelector(`#cu-${chave}`);
      const inCo = bloco.querySelector(`#co-${chave}`);
      inCu.addEventListener("input", () => {
        estadoSim[chave].cu = parseFloat(inCu.value);
        atualizarSimulador();
      });
      inCo.addEventListener("input", () => {
        estadoSim[chave].co = parseFloat(inCo.value);
        atualizarSimulador();
      });
    }
  }

  function atualizarSimulador() {
    let demTotal = 0;
    const acum = {
      baseline: { rupUn: 0, excUn: 0, rup$: 0, exc$: 0 },
      ponto: { rupUn: 0, excUn: 0, rup$: 0, exc$: 0 },
      q80: { rupUn: 0, excUn: 0, rup$: 0, exc$: 0 },
      newsvendor: { rupUn: 0, excUn: 0, rup$: 0, exc$: 0 },
    };

    for (const chave of ["perecivel_curto", "semiperecivel", "mercearia_seco"]) {
      const st = estadoSim[chave];
      const qOtimo = st.cu / (st.cu + st.co);
      document.getElementById(`val-cu-${chave}`).textContent = `$ ${fmtDec2.format(st.cu)}`;
      document.getElementById(`val-co-${chave}`).textContent = `$ ${fmtDec2.format(st.co)}`;
      document.getElementById(`badge-q-${chave}`).textContent = `q* = ${(qOtimo * 100).toFixed(1)}%`;

      const grade = DADOS.simulador_grade[chave];
      demTotal += grade.demanda_real;

      const [rB, eB] = grade.baseline_rup_exc;
      acum.baseline.rupUn += rB; acum.baseline.excUn += eB;
      acum.baseline.rup$ += rB * st.cu; acum.baseline.exc$ += eB * st.co;

      const [rP, eP] = grade.ponto_rup_exc;
      acum.ponto.rupUn += rP; acum.ponto.excUn += eP;
      acum.ponto.rup$ += rP * st.cu; acum.ponto.exc$ += eP * st.co;

      const [r80, e80] = grade.curva_quantil_rup_exc["0.80"];
      acum.q80.rupUn += r80; acum.q80.excUn += e80;
      acum.q80.rup$ += r80 * st.cu; acum.q80.exc$ += e80 * st.co;

      if (estaNoPadraoSim()) {
        const regExato = finMapa[`lgbm_quantilico_newsvendor__${chave}`];
        acum.newsvendor.rupUn += regExato.unidades_ruptura;
        acum.newsvendor.excUn += regExato.unidades_excesso;
        acum.newsvendor.rup$ += regExato.custo_ruptura_total;
        acum.newsvendor.exc$ += regExato.custo_excesso_total;
      } else {
        const [rNv, eNv] = buscarCurvaQuantil(grade.curva_quantil_rup_exc, qOtimo);
        acum.newsvendor.rupUn += rNv; acum.newsvendor.excUn += eNv;
        acum.newsvendor.rup$ += rNv * st.cu; acum.newsvendor.exc$ += eNv * st.co;
      }
    }

    const totalBase = acum.baseline.rup$ + acum.baseline.exc$;
    const totalPonto = acum.ponto.rup$ + acum.ponto.exc$;
    const totalNv = acum.newsvendor.rup$ + acum.newsvendor.exc$;
    const econBase$ = totalBase - totalNv;
    const econBaseP = totalBase > 0 ? (econBase$ / totalBase) * 100 : 0;
    const econPonto$ = totalPonto - totalNv;
    const econPontoP = totalPonto > 0 ? (econPonto$ / totalPonto) * 100 : 0;

    document.getElementById("sim-resumo").innerHTML = `
      <div class="sim-metrica">
        <div class="rot">Custo simulado Newsvendor</div>
        <div class="val">$ ${fmtMoeda.format(totalNv)}</div>
        <div class="sub">Ruptura $ ${fmtMoeda.format(acum.newsvendor.rup$)} · Excesso $ ${fmtMoeda.format(acum.newsvendor.exc$)}</div>
      </div>
      <div class="sim-metrica">
        <div class="rot">Economia vs. baseline sazonal</div>
        <div class="val ${econBase$ >= 0 ? "val-positivo" : "val-ruptura"}">$ ${fmtMoeda.format(econBase$)} (${fmtSinalPct(econBaseP, 1)})</div>
        <div class="sub">Baseline: $ ${fmtMoeda.format(totalBase)}</div>
      </div>
      <div class="sim-metrica">
        <div class="rot">Economia vs. LightGBM ponto</div>
        <div class="val ${econPonto$ >= 0 ? "val-positivo" : "val-ruptura"}">$ ${fmtMoeda.format(econPonto$)} (${fmtSinalPct(econPontoP, 1)})</div>
        <div class="sub">Ponto (P50/média): $ ${fmtMoeda.format(totalPonto)}</div>
      </div>
    `;

    const linhasPol = [
      ["Baseline sazonal (4 sem.)", acum.baseline],
      ["LightGBM ponto (log1p)", acum.ponto],
      ["LightGBM P80 fixo", acum.q80],
      ["LightGBM Quantílico + Newsvendor", acum.newsvendor],
    ];

    const tbody = document.querySelector("#tabela-politicas tbody");
    tbody.innerHTML = linhasPol.map(([nome, obj], idx) => {
      const tot = obj.rup$ + obj.exc$;
      const atend = demTotal > 0 ? Math.max(0, 1 - obj.rupUn / demTotal) : 1;
      const diffPct = totalBase > 0 ? ((tot - totalBase) / totalBase) * 100 : 0;
      const destaque = idx === 3 ? ' style="background:var(--destaque-suave);font-weight:600;"' : "";
      const diffTxt = idx === 0 ? "referência" : fmtSinalPct(diffPct, 1);
      return `<tr${destaque}>
        <td>${nome}</td>
        <td class="num">${fmtPct(atend, 1)}</td>
        <td class="num">${fmtMoeda.format(obj.rup$)}</td>
        <td class="num">${fmtMoeda.format(obj.exc$)}</td>
        <td class="num">${fmtMoeda.format(tot)}</td>
        <td class="num">${diffTxt}</td>
      </tr>`;
    }).join("");
  }

  montarControlesSimulador();
  atualizarSimulador();

  document.getElementById("btn-reset-sim").addEventListener("click", () => {
    restaurarEstadoSim();
    montarControlesSimulador();
    atualizarSimulador();
  });

  // 3. Grafico de serie temporal (SVG desenhado na largura real)
  const seletorSerie = document.getElementById("seletor-serie");
  for (const s of DADOS.series_exemplo) {
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = `Loja ${s.loja_id} — ${s.familia} (${NOMES_PERFIS[s.perfil]})`;
    seletorSerie.appendChild(opt);
  }

  function desenharSerieTemporal() {
    const cont = document.getElementById("grafico-serie");
    const largura = Math.max(320, Math.floor(cont.clientWidth));
    const altura = 285;
    const serie = DADOS.series_exemplo.find(s => s.id === seletorSerie.value) || DADOS.series_exemplo[0];
    const pts = serie.pontos;

    const pad = { top: 20, right: 20, bottom: 38, left: 56 };
    const w = largura - pad.left - pad.right;
    const h = altura - pad.top - pad.bottom;

    const maxY = Math.max(
      1,
      ...pts.flatMap(p => [p.real, p.baseline, p.p95, p.pedido_nv])
    ) * 1.12;

    const sx = (i) => pad.left + (pts.length > 1 ? (i / (pts.length - 1)) * w : w / 2);
    const sy = (v) => pad.top + h - (v / maxY) * h;

    const linha = (fn) => pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(fn(p)).toFixed(1)}`).join(" ");
    const areaSup = pts.map((p, i) => `${sx(i).toFixed(1)},${sy(p.p95).toFixed(1)}`).join(" ");
    const areaInf = [...pts].reverse().map((p, idx) => {
      const i = pts.length - 1 - idx;
      return `${sx(i).toFixed(1)},${sy(p.p50).toFixed(1)}`;
    }).join(" ");

    const ticksY = [0, 0.25, 0.5, 0.75, 1.0].map(f => maxY * f);
    const gradeY = ticksY.map(v => `
      <line x1="${pad.left}" y1="${sy(v).toFixed(1)}" x2="${pad.left + w}" y2="${sy(v).toFixed(1)}" stroke="#E6ECE9" stroke-width="1"/>
      <text x="${pad.left - 8}" y="${(sy(v) + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#51605B">${fmtInt.format(v)}</text>
    `).join("");

    const passoX = largura < 480 ? 3 : 2;
    const rotulosX = pts.map((p, i) => {
      const ehUltimo = i === pts.length - 1;
      const muitoPertoDoUltimo = !ehUltimo && (pts.length - 1 - i) < passoX;
      if (muitoPertoDoUltimo) return "";
      if (i % passoX !== 0 && !ehUltimo) return "";
      const [, mm, dd] = p.data.split("-");
      return `<text x="${sx(i).toFixed(1)}" y="${altura - 12}" text-anchor="middle" font-size="11" fill="#51605B">${dd}/${mm}</text>`;
    }).join("");

    // Destaca o pico real com rotulo direto
    let idxPico = 0;
    for (let i = 1; i < pts.length; i++) {
      if (pts[i].real > pts[idxPico].real) idxPico = i;
    }
    const pico = pts[idxPico];
    const px = sx(idxPico);
    const py = sy(pico.real);
    const ancoraPico = px > pad.left + w * 0.72 ? "end" : "start";
    const dxPico = ancoraPico === "end" ? -8 : 8;

    cont.innerHTML = `
      <svg viewBox="0 0 ${largura} ${altura}" width="${largura}" height="${altura}" role="img" aria-label="Demanda diária e previsão probabilística">
        ${gradeY}
        <polygon points="${areaSup} ${areaInf}" fill="rgba(31, 91, 77, 0.14)" stroke="none"/>
        <path d="${linha(p => p.baseline)}" fill="none" stroke="#7A8A84" stroke-width="1.6" stroke-dasharray="4 3"/>
        <path d="${linha(p => p.pedido_nv)}" fill="none" stroke="#1F5B4D" stroke-width="2.2"/>
        <path d="${linha(p => p.real)}" fill="none" stroke="#19211F" stroke-width="2.2"/>
        <circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="3.5" fill="#19211F"/>
        <text x="${(px + dxPico).toFixed(1)}" y="${Math.max(14, py - 6).toFixed(1)}" text-anchor="${ancoraPico}" font-size="11" font-weight="600" fill="#19211F" stroke="#FFFFFF" stroke-width="3" paint-order="stroke">Pico: ${fmtInt.format(pico.real)} un.</text>
        ${rotulosX}
      </svg>
    `;

    const somaReal = pts.reduce((a, p) => a + p.real, 0);
    const somaNv = pts.reduce((a, p) => a + p.pedido_nv, 0);
    const diasCobertos = pts.filter(p => p.real <= p.pedido_nv).length;
    document.getElementById("resumo-serie-ativa").innerHTML = `
      <span>Perfil: <strong>${NOMES_PERFIS[serie.perfil]}</strong> · quantil ótimo <span class="formula">q* = ${(serie.quantil_otimo * 100).toFixed(1)}%</span></span>
      <span>14 dias: demanda ${fmtInt.format(somaReal)} un. · pedido Newsvendor ${fmtInt.format(somaNv)} un. · ${diasCobertos} de ${pts.length} dias sem ruptura</span>
    `;
  }

  seletorSerie.addEventListener("change", desenharSerieTemporal);

  // 4. Grafico de calibracao dos quantis + tabela de metricas
  function desenharCalibracao() {
    const cont = document.getElementById("grafico-calibracao");
    const largura = Math.max(300, Math.floor(cont.clientWidth));
    const altura = 235;
    const cal = DADOS.calibracao_quantis;

    const pad = { top: 20, right: 24, bottom: 38, left: 52 };
    const w = largura - pad.left - pad.right;
    const h = altura - pad.top - pad.bottom;

    const sx = (v) => pad.left + ((v - 0.45) / 0.55) * w;
    const sy = (v) => pad.top + h - ((v - 0.45) / 0.55) * h;

    const marcas = [0.50, 0.65, 0.80, 0.95];
    const grades = marcas.map(m => `
      <line x1="${pad.left}" y1="${sy(m).toFixed(1)}" x2="${pad.left + w}" y2="${sy(m).toFixed(1)}" stroke="#E6ECE9" stroke-width="1"/>
      <text x="${pad.left - 8}" y="${(sy(m) + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#51605B">${Math.round(m * 100)}%</text>
      <text x="${sx(m).toFixed(1)}" y="${altura - 12}" text-anchor="middle" font-size="11" fill="#51605B">P${Math.round(m * 100)}</text>
    `).join("");

    const ptsAtivos = cal.map(c => `${sx(c.quantil_nominal).toFixed(1)},${sy(c.cobertura_empirica_ativos).toFixed(1)}`).join(" ");
    const pontos = cal.map((c, idx) => {
      const cx = sx(c.quantil_nominal);
      const cy = sy(c.cobertura_empirica_ativos);
      const dy = idx % 2 === 0 ? -10 : 16;
      return `
        <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="4.5" fill="#1F5B4D" stroke="#FFFFFF" stroke-width="1.5"/>
        <text x="${cx.toFixed(1)}" y="${(cy + dy).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="600" fill="#19211F" stroke="#FFFFFF" stroke-width="3" paint-order="stroke">${(c.cobertura_empirica_ativos * 100).toFixed(1)}%</text>
      `;
    }).join("");

    cont.innerHTML = `
      <svg viewBox="0 0 ${largura} ${altura}" width="${largura}" height="${altura}" role="img" aria-label="Curva de calibração dos quantis">
        ${grades}
        <line x1="${sx(0.45).toFixed(1)}" y1="${sy(0.45).toFixed(1)}" x2="${sx(1.0).toFixed(1)}" y2="${sy(1.0).toFixed(1)}" stroke="#8C9A94" stroke-width="1.4" stroke-dasharray="4 3"/>
        <text x="${sx(0.57).toFixed(1)}" y="${(sy(0.57) + 16).toFixed(1)}" font-size="11" fill="#677671">Calibração ideal (y = x)</text>
        <polyline points="${ptsAtivos}" fill="none" stroke="#1F5B4D" stroke-width="2.2"/>
        ${pontos}
      </svg>
    `;
  }

  const tbodyMet = document.querySelector("#tabela-metricas tbody");
  const metricasExibir = DADOS.metricas_modelos.filter(m => m.janela === "consolidado" || m.modelo === "lgbm_ponto");
  tbodyMet.innerHTML = metricasExibir.map(m => {
    const destaque = m.janela === "consolidado" && m.modelo === "lgbm_ponto" ? ' style="background:var(--destaque-suave);font-weight:600;"' : "";
    return `<tr${destaque}>
      <td>${NOMES_MODELOS[m.modelo] || m.modelo}</td>
      <td>${m.janela}</td>
      <td class="num">${fmtPct(m.wape, 1)}</td>
      <td class="num">${fmtDec3.format(m.rmsle)}</td>
      <td class="num">${fmtDec1.format(m.mae)}</td>
      <td class="num">${fmtSinalPct(m.vies_percentual * 100, 1)}</td>
    </tr>`;
  }).join("");

  // 5. Grafico SHAP interativo (Global / por perfil)
  let perfilShapAtivo = "global";

  function desenharShap() {
    const cont = document.getElementById("grafico-shap");
    const largura = Math.max(320, Math.floor(cont.clientWidth));
    const lista = perfilShapAtivo === "global"
      ? DADOS.shap.global_top12
      : (DADOS.shap.por_perfil_top6[perfilShapAtivo] || DADOS.shap.global_top12);

    const estreito = largura < 520;
    const maxVal = Math.max(0.001, ...lista.map(d => d.shap_medio_abs));
    let altura = 0;
    let conteudoSvg = "";

    if (estreito) {
      const alturaItem = 40;
      const pad = { top: 8, right: 54, bottom: 10, left: 4 };
      altura = pad.top + pad.bottom + lista.length * alturaItem;
      const w = Math.max(100, largura - pad.left - pad.right);
      conteudoSvg = lista.map((item, i) => {
        const y = pad.top + i * alturaItem;
        const bw = (item.shap_medio_abs / maxVal) * w;
        const rotulo = item.rotulo.length > 36 ? item.rotulo.slice(0, 35) + "…" : item.rotulo;
        return `
          <text x="${pad.left}" y="${y + 13}" text-anchor="start" font-size="11.5" fill="#19211F">${rotulo}</text>
          <rect x="${pad.left}" y="${y + 19}" width="${Math.max(2, bw).toFixed(1)}" height="12" rx="1.5" fill="${i < 3 ? "#1F5B4D" : "#5D877C"}"/>
          <text x="${(pad.left + bw + 6).toFixed(1)}" y="${y + 29}" text-anchor="start" font-size="11" font-weight="600" fill="#19211F">${fmtDec1.format(item.participacao_pct)}%</text>
        `;
      }).join("");
    } else {
      const alturaBarra = 28;
      const pad = { top: 12, right: 64, bottom: 16, left: Math.min(235, Math.floor(largura * 0.42)) };
      altura = pad.top + pad.bottom + lista.length * alturaBarra;
      const w = Math.max(80, largura - pad.left - pad.right);
      const barras = lista.map((item, i) => {
        const y = pad.top + i * alturaBarra;
        const bw = (item.shap_medio_abs / maxVal) * w;
        const rotulo = item.rotulo.length > 30 ? item.rotulo.slice(0, 29) + "…" : item.rotulo;
        return `
          <text x="${pad.left - 10}" y="${y + 17}" text-anchor="end" font-size="12" fill="#19211F">${rotulo}</text>
          <rect x="${pad.left}" y="${y + 5}" width="${Math.max(2, bw).toFixed(1)}" height="16" rx="1.5" fill="${i < 3 ? "#1F5B4D" : "#5D877C"}"/>
          <text x="${(pad.left + bw + 7).toFixed(1)}" y="${y + 17}" text-anchor="start" font-size="11.5" font-weight="600" fill="#19211F">${fmtDec1.format(item.participacao_pct)}%</text>
        `;
      }).join("");
      conteudoSvg = `<line x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${altura - pad.bottom}" stroke="#B5C3BD" stroke-width="1"/>${barras}`;
    }

    cont.innerHTML = `
      <svg viewBox="0 0 ${largura} ${altura}" width="${largura}" height="${altura}" role="img" aria-label="Importância SHAP dos atributos">
        ${conteudoSvg}
      </svg>
    `;
    document.getElementById("rodape-shap").textContent =
      `Amostra aleatória estratificada de ${fmtInt.format(DADOS.shap.amostra_observacoes)} previsões reais na janela 3 · escala ${DADOS.shap.escala}`;
  }

  document.querySelectorAll("#filtros-shap button").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#filtros-shap button").forEach(b => b.classList.remove("btn-ativo"));
      btn.classList.add("btn-ativo");
      perfilShapAtivo = btn.dataset.perfil;
      desenharShap();
    });
  });

  // 6. Tabela de Drift (PSI + KS)
  const drift = DADOS.drift;
  document.getElementById("legenda-drift").textContent =
    `Referência: ${drift.periodo_referencia} (${fmtInt.format(drift.observacoes_referencia)} obs.) × recente: ${drift.periodo_atual} (${fmtInt.format(drift.observacoes_atual)} obs.)`;

  const seloDriftClasse = { estavel: "selo-estavel", atencao: "selo-atencao", critico: "selo-critico" };
  const seloDriftTxt = { estavel: "Estável (< 0,10)", atencao: "Atenção (0,10–0,25)", critico: "Crítico (≥ 0,25)" };

  document.querySelector("#tabela-drift tbody").innerHTML = drift.variaveis.map(v => `
    <tr>
      <td><strong>${v.rotulo}</strong></td>
      <td class="num">${fmtDec2.format(v.media_referencia)}</td>
      <td class="num">${fmtDec2.format(v.media_atual)}</td>
      <td class="num">${fmtSinalPct(v.variacao_media_pct, 1)}</td>
      <td class="num">${fmtDec3.format(v.psi)}</td>
      <td><span class="selo ${seloDriftClasse[v.status_psi] || "selo-perfil"}">${seloDriftTxt[v.status_psi] || v.status_psi}</span></td>
      <td class="num">${fmtDec3.format(v.ks_estatistica)}</td>
    </tr>
  `).join("");

  // 7. Tabela ordenavel e filtravel das 33 familias
  let ordemCol = "economia_vs_baseline";
  let ordemAsc = false;

  function renderizarTabelaFamilias() {
    const perfilFiltro = document.getElementById("filtro-perfil-familia").value;
    const termo = document.getElementById("busca-familia").value.trim().toLowerCase();

    const filtradas = DADOS.por_familia.filter(item => {
      if (perfilFiltro !== "todos" && item.perfil !== perfilFiltro) return false;
      if (termo && !item.familia.toLowerCase().includes(termo)) return false;
      return true;
    });

    filtradas.sort((a, b) => {
      const va = a[ordemCol];
      const vb = b[ordemCol];
      if (typeof va === "string") {
        return ordemAsc ? va.localeCompare(vb, "pt-BR") : vb.localeCompare(va, "pt-BR");
      }
      return ordemAsc ? va - vb : vb - va;
    });

    const maxEcon = Math.max(1, ...DADOS.por_familia.map(x => Math.abs(x.economia_vs_baseline)));
    const tbody = document.querySelector("#tabela-familias tbody");
    if (filtradas.length === 0) {
      tbody.innerHTML = `<tr><td colspan="10" style="text-align:center;color:var(--texto-sec);padding:20px;">Nenhuma família corresponde ao filtro aplicado.</td></tr>`;
    } else {
      tbody.innerHTML = filtradas.map(f => {
        const larguraBarra = Math.min(100, (Math.max(0, f.economia_vs_baseline) / maxEcon) * 100);
        const classeEcon = f.economia_vs_baseline >= 0 ? "val-positivo" : "val-ruptura";
        return `<tr>
          <td><strong>${f.familia}</strong></td>
          <td><span class="selo selo-perfil">${NOMES_PERFIS[f.perfil] || f.perfil}</span></td>
          <td class="num">${fmtPct(f.quantil_otimo, 1)}</td>
          <td class="num">${fmtInt.format(f.demanda_real)}</td>
          <td class="num">${fmtPct(f.wape_baseline, 1)}</td>
          <td class="num">${fmtPct(f.wape_lgbm, 1)}</td>
          <td class="num">${fmtMoeda.format(f.custo_baseline)}</td>
          <td class="num">${fmtMoeda.format(f.custo_newsvendor)}</td>
          <td class="num">
            <div class="barra-celula">
              <span class="barra-trilho"><span class="barra-preenchimento" style="width:${larguraBarra.toFixed(1)}%"></span></span>
              <span class="${classeEcon}" style="font-weight:600;">${fmtMoeda.format(f.economia_vs_baseline)}</span>
            </div>
          </td>
          <td class="num ${classeEcon}">${fmtSinalPct(f.economia_vs_baseline_pct, 1)}</td>
        </tr>`;
      }).join("");
    }

    const n = filtradas.length;
    document.getElementById("contagem-familias").textContent =
      n === 1 ? "1 família exibida" : `${n} famílias exibidas`;
  }

  document.querySelectorAll("#tabela-familias th.ordenavel").forEach(th => {
    th.addEventListener("click", () => {
      const col = th.dataset.col;
      if (ordemCol === col) {
        ordemAsc = !ordemAsc;
      } else {
        ordemCol = col;
        ordemAsc = col === "familia" || col === "perfil";
      }
      document.querySelectorAll("#tabela-familias th.ordenavel").forEach(h => h.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", ordemAsc ? "ascending" : "descending");
      renderizarTabelaFamilias();
    });
  });

  document.getElementById("filtro-perfil-familia").addEventListener("change", renderizarTabelaFamilias);
  document.getElementById("busca-familia").addEventListener("input", renderizarTabelaFamilias);

  renderizarTabelaFamilias();

  // Desenho inicial e redesenho responsivo dos SVGs
  function redesenharGraficos() {
    desenharSerieTemporal();
    desenharCalibracao();
    desenharShap();
  }

  redesenharGraficos();
  if (typeof ResizeObserver !== "undefined") {
    let timerResize = null;
    const ro = new ResizeObserver(() => {
      clearTimeout(timerResize);
      timerResize = setTimeout(redesenharGraficos, 80);
    });
    ro.observe(document.querySelector(".pagina"));
  }
})();
</script>
</body>
</html>
"""


def gerar_painel_html(caminho_json: Path, caminho_saida: Path) -> Path:
    """Lê `resultado_completo.json` e gera um HTML autônomo em `relatorio/painel.html`."""
    dados = json.loads(caminho_json.read_text(encoding="utf-8"))
    # Escapa `</script>` por seguranca ao embutir JSON em tag <script>
    json_embutido = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
    html_final = HTML_TEMPLATE.replace("__JSON_DADOS__", json_embutido)
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_text(html_final, encoding="utf-8", newline="\n")
    return caminho_saida
