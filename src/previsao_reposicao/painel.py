"""Gerador do painel HTML interativo multi-cenario (regime bancada, zero dependencia de CDN).

Inclui:
  - Seletor de cenarios pre-computados pelo motor LightGBM + Newsvendor;
  - Simulador economico com presets e otimizacao Lagrangiana de teto de estoque (Constrained Newsvendor);
  - Modo 'Testar seu CSV' 100% client-side no navegador com exemplos de outros setores e exportacao de `cenario.json`.
"""

from __future__ import annotations

import json
from pathlib import Path


HTML_TEMPLATE = r"""<!doctype html>
<!--
DIREÇÃO
Assunto e leitor: motor replicável de previsão probabilística de demanda e política de reposição Newsvendor; recrutador técnico, cientista de dados ou gestor de abastecimento comparando cenários reais (Corporación Favorita, Walmart M5) ou testando um CSV próprio localmente no navegador.
Regime: bancada.
Referência: folha de pedido de abastecimento de centro de distribuição e quadro de controle de ruptura, quebra e teto de estoque por categoria.
Paleta: papel frio #F6F7F5 (fundo da página) · superfície #FFFFFF (blocos e tabelas) · grafite #19211F (texto principal) · ardósia #4E5D58 (texto secundário) · pinho #1F5B4D (destaque único: política Newsvendor e aba ativa) · carmim #A62B2B (ruptura e alerta crítico) · âmbar #9A5B13 (atenção de drift e restrição de capacidade).
Tipografia: IBM Plex Sans (interface, títulos e números tabulares) · IBM Plex Mono (apenas fórmulas de razão crítica, Lagrange e comandos CLI).
Composição: malha de bancada ocupando até 1760 px; barra de cenários no topo alternando entre bases reais pré-treinadas e o modo de teste de CSV no navegador; quatro indicadores principais em faixa com fios; simulador econômico com presets e restrição Lagrangiana de estoque ao lado da série temporal; calibração dos quantis e explicabilidade SHAP lado a lado; monitor de drift e tabela ordenável por categoria.
Ordem de leitura: 1) cenário ativo no seletor do topo; 2) economia financeira líquida da política Newsvendor contra baseline e LightGBM ponto; 3) sensibilidade de custos e restrição de estoque no simulador; 4) aderência diária da faixa probabilística; 5) calibração, drivers SHAP, drift e tabela auditável por categoria.
Motion: apenas transição curta (140 ms) em hover/foco; nada se move em repouso.
Recusado: servidor externo para upload de CSV, tema escuro com neon, cartões iguais com ícones, animações de entrada por rolagem e bibliotecas via CDN.
-->
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Previsão Probabilística e Reposição Newsvendor — Motor Multi-Cenário</title>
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

  body { margin: 0; padding: 0; background: var(--papel); color: var(--texto); }
  ::selection { background: var(--destaque); color: #FFFFFF; }
  :focus-visible { outline: 2px solid var(--destaque); outline-offset: 2px; }

  .pagina {
    max-width: 1760px;
    margin: 0 auto;
    padding: 18px 28px 40px;
  }

  /* Barra superior de selecao de cenario */
  .barra-cenarios {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 12px;
    background: var(--superficie);
    border: 1px solid var(--fio);
    border-radius: 3px;
    margin-bottom: 16px;
  }

  .barra-cenarios-grupo {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }

  .barra-rotulo {
    font-size: 12px;
    font-weight: 700;
    color: var(--texto-sec);
    margin-right: 4px;
  }

  .aba-cenario {
    font-family: var(--fonte-sans);
    font-size: 13px;
    font-weight: 600;
    color: var(--texto);
    background: var(--papel);
    border: 1px solid var(--fio-forte);
    border-radius: 3px;
    padding: 6px 12px;
    min-height: 34px;
    cursor: pointer;
    transition: background-color 140ms ease, border-color 140ms ease;
  }

  .aba-cenario:hover {
    background: var(--destaque-suave);
    border-color: var(--destaque);
  }

  .aba-cenario.ativa {
    background: var(--destaque);
    border-color: var(--destaque);
    color: #FFFFFF;
  }

  .aba-cenario.aba-csv {
    border-style: dashed;
  }

  .aba-cenario.aba-csv.ativa {
    border-style: solid;
  }

  .selo-modo {
    font-size: 12px;
    color: var(--texto-sec);
    font-variant-numeric: tabular-nums;
  }

  /* Cabecalho */
  .cabecalho {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    padding-bottom: 14px;
    border-bottom: 2px solid var(--texto);
    margin-bottom: 16px;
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
    max-width: 86ch;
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

  .meta-fonte span:first-child { padding-left: 0; border-left: none; }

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

  .aviso-premissa strong { color: var(--texto); }

  /* Faixa principal de indicadores */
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
    font-size: 29px;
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

  /* Grades e paineis */
  .grade-duas {
    display: grid;
    grid-template-columns: var(--colunas, 1fr 1fr);
    gap: 20px;
    margin-bottom: 20px;
    align-items: start;
  }

  .grade-duas > * { --colunas: initial; min-width: 0; }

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

  .painel h2 { margin: 0; font-size: 16px; font-weight: 700; color: var(--texto); }
  .painel-legenda { font-size: 12px; color: var(--texto-sec); }

  .controles-linha {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }

  select, input[type="search"], input[type="number"], input[type="text"] {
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
    padding: 5px 11px;
    min-height: 32px;
    cursor: pointer;
    transition: background-color 140ms ease, border-color 140ms ease;
  }

  button.btn:hover { background: var(--destaque-suave); border-color: var(--destaque); }
  button.btn-ativo { background: var(--destaque); border-color: var(--destaque); color: #FFFFFF; }
  button.btn-ativo:hover { background: #17473B; }

  /* Presets e restricao de capacidade no simulador */
  .sim-presets {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 12px;
  }

  .sim-perfis {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 12px;
    margin-bottom: 12px;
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

  .sim-perfil-nome { font-weight: 700; font-size: 13px; }

  .sim-q-badge {
    font-family: var(--fonte-mono);
    font-size: 11.5px;
    font-weight: 600;
    color: var(--destaque);
    background: var(--destaque-suave);
    padding: 2px 6px;
    border-radius: 2px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  .sim-q-badge.restrito {
    color: var(--atencao);
    background: var(--atencao-suave);
  }

  .controle-slider { margin-bottom: 8px; }
  .controle-slider:last-child { margin-bottom: 0; }
  .controle-slider label {
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    color: var(--texto-sec);
    margin-bottom: 2px;
    font-variant-numeric: tabular-nums;
  }
  .controle-slider strong { color: var(--texto); font-variant-numeric: tabular-nums; }
  .controle-slider input[type="range"] { width: 100%; accent-color: var(--destaque); margin: 0; cursor: pointer; }

  .sim-teto-caixa {
    background: var(--papel);
    border: 1px solid var(--fio);
    border-radius: 3px;
    padding: 10px 12px;
    margin-bottom: 12px;
  }

  .sim-teto-linha {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--texto-sec);
    margin-bottom: 4px;
    font-variant-numeric: tabular-nums;
  }

  .sim-teto-linha strong { color: var(--texto); }

  .sim-resumo {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--fio);
  }

  .sim-metrica { font-variant-numeric: tabular-nums; }
  .sim-metrica .rot { font-size: 11.5px; color: var(--texto-sec); }
  .sim-metrica .val { font-size: 18px; font-weight: 700; margin-top: 2px; font-variant-numeric: tabular-nums; }
  .sim-metrica .sub { font-size: 11.5px; color: var(--texto-sec); margin-top: 2px; font-variant-numeric: tabular-nums; }

  .val-positivo { color: var(--ok); }
  .val-ruptura { color: var(--ruptura); }

  /* Area SVG */
  .grafico-caixa { width: 100%; min-height: 270px; position: relative; }
  .grafico-caixa svg { display: block; width: 100%; height: auto; }

  .legenda-inline {
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    font-size: 12px;
    color: var(--texto-sec);
    margin-top: 8px;
  }

  .legenda-item { display: inline-flex; align-items: center; gap: 6px; }
  .amostra-cor { display: inline-block; width: 14px; height: 3px; border-radius: 1px; }
  .amostra-faixa { display: inline-block; width: 14px; height: 10px; border-radius: 1px; }

  /* Tabelas */
  .tabela-wrap {
    width: 100%;
    overflow-x: auto;
    max-height: 460px;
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
  th.num, td.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  tbody tr:hover { background: #F3F6F4; }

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

  .barra-preenchimento { height: 100%; background: var(--destaque); }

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

  /* Modo testar CSV proprio */
  .zona-upload {
    border: 2px dashed var(--fio-forte);
    background: var(--papel);
    border-radius: 3px;
    padding: 20px;
    margin-bottom: 16px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 14px;
  }

  .zona-upload.arrastando {
    border-color: var(--destaque);
    background: var(--destaque-suave);
  }

  .mapa-colunas-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 12px;
    margin-bottom: 14px;
  }

  .campo-form label {
    display: block;
    font-size: 12px;
    font-weight: 600;
    color: var(--texto-sec);
    margin-bottom: 4px;
  }

  .campo-form select, .campo-form input { width: 100%; }

  .bloco-cli {
    background: #1B2421;
    color: #E7EFEA;
    font-family: var(--fonte-mono);
    font-size: 12px;
    padding: 12px 14px;
    border-radius: 3px;
    overflow-x: auto;
    margin-top: 10px;
    white-space: pre-wrap;
    word-break: break-word;
  }

  .erro-inline {
    background: var(--ruptura-suave);
    color: var(--ruptura);
    border: 1px solid #E5B4B4;
    padding: 8px 12px;
    border-radius: 3px;
    font-size: 12.5px;
    margin-bottom: 12px;
  }

  @media (max-width: 1120px) {
    .faixa-kpi { grid-template-columns: 1fr 1fr; }
    .kpi-bloco { border-bottom: 1px solid var(--fio); }
    .grade-duas { grid-template-columns: 1fr; }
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
  <nav class="barra-cenarios" aria-label="Seleção de cenário">
    <div class="barra-cenarios-grupo" id="botoes-cenarios">
      <span class="barra-rotulo">Cenário:</span>
    </div>
    <span class="selo-modo" id="selo-modo-topo">Motor replicável · dados reais + teste local de CSV</span>
  </nav>

  <!-- VISAO 1: CENARIO PRE-TREINADO (LIGHTGBM + NEWSVENDOR + SHAP + DRIFT) -->
  <div id="visao-cenario">
    <header class="cabecalho">
      <div>
        <h1 id="titulo-cenario"></h1>
        <p class="subtitulo" id="subtitulo-cenario"></p>
      </div>
      <div class="meta-fonte" id="meta-fonte"></div>
    </header>

    <div class="aviso-premissa" id="aviso-premissa"></div>

    <section class="faixa-kpi" id="faixa-kpi" aria-label="Indicadores principais do backtest"></section>

    <div class="grade-duas" style="--colunas: 1.12fr 1fr;">
      <section class="painel" aria-label="Simulador econômico Newsvendor">
        <div class="painel-topo">
          <div>
            <h2>Simulador de política Newsvendor</h2>
            <div class="painel-legenda">Grade real do backtest (<span class="formula">q* = c_u / (c_u + c_o)</span>) com restrição Lagrangiana de estoque.</div>
          </div>
          <button type="button" class="btn" id="btn-reset-sim">Restaurar padrão</button>
        </div>

        <div class="sim-presets" id="sim-presets" aria-label="Presets econômicos">
          <button type="button" class="btn btn-ativo" data-preset="padrao">Padrão do cenário</button>
          <button type="button" class="btn" data-preset="ruptura_cara">E-commerce (ruptura cara)</button>
          <button type="button" class="btn" data-preset="descarte_caro">Descarte caro (+60% excesso)</button>
          <button type="button" class="btn" data-preset="capital_restrito">Capital restrito (teto 92%)</button>
        </div>

        <div class="sim-perfis" id="sim-perfis"></div>

        <div class="sim-teto-caixa">
          <div class="sim-teto-linha">
            <span>Teto de estoque / capital (<span class="formula">Constrained Newsvendor</span>)</span>
            <strong id="val-teto-estoque">100% (sem restrição · λ = 0,00)</strong>
          </div>
          <input type="range" id="slider-teto-estoque" min="80" max="100" step="1" value="100" style="width:100%;accent-color:var(--destaque);cursor:pointer;">
        </div>

        <div class="sim-resumo" id="sim-resumo"></div>

        <div class="tabela-wrap" style="margin-top: 12px; max-height: 225px;">
          <table id="tabela-politicas">
            <thead>
              <tr>
                <th>Política avaliada</th>
                <th class="num">Atendimento</th>
                <th class="num" id="th-rup">Custo ruptura</th>
                <th class="num" id="th-exc">Custo excesso</th>
                <th class="num" id="th-tot">Custo total</th>
                <th class="num">Vs. baseline</th>
              </tr>
            </thead>
            <tbody></tbody>
          </table>
        </div>
        <div class="rodape-bloco">
          <span>Conferência DuckDB × pandas: <strong id="status-conferencia">verificado</strong></span>
          <span id="rodape-obs-backtest"></span>
        </div>
      </section>

      <section class="painel" aria-label="Série temporal real versus previsão probabilística">
        <div class="painel-topo">
          <div>
            <h2>Demanda diária real × faixa probabilística</h2>
            <div class="painel-legenda" id="legenda-serie"></div>
          </div>
          <div class="controles-linha">
            <label for="seletor-serie" style="font-size:12px;color:var(--texto-sec);">Série:</label>
            <select id="seletor-serie"></select>
          </div>
        </div>
        <div class="grafico-caixa" id="grafico-serie"></div>
        <div class="legenda-inline">
          <span class="legenda-item"><span class="amostra-cor" style="background:#19211F;height:2.5px;"></span>Real (demanda)</span>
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
            <div class="painel-legenda">Cobertura empírica medida nas janelas fechadas contra o quantil nominal.</div>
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
                <th class="num">MAE</th>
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
            <div class="painel-legenda">Contribuição média absoluta na escala log1p(vendas).</div>
          </div>
          <div class="controles-linha" id="filtros-shap"></div>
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

    <section class="painel" aria-label="Desempenho detalhado por categoria">
      <div class="painel-topo">
        <div>
          <h2 id="titulo-tabela-familias">Desempenho por categoria</h2>
          <div class="painel-legenda">Clique no cabeçalho para ordenar; premissas padrão do cenário.</div>
        </div>
        <div class="controles-linha">
          <select id="filtro-perfil-familia" aria-label="Filtrar por perfil econômico"></select>
          <input type="search" id="busca-familia" placeholder="Filtrar categoria..." aria-label="Buscar categoria">
        </div>
      </div>
      <div class="tabela-wrap">
        <table id="tabela-familias">
          <thead>
            <tr>
              <th class="ordenavel" data-col="familia">Categoria</th>
              <th class="ordenavel" data-col="perfil">Perfil</th>
              <th class="num ordenavel" data-col="quantil_otimo">q* ótimo</th>
              <th class="num ordenavel" data-col="demanda_real">Demanda real</th>
              <th class="num ordenavel" data-col="wape_baseline">WAPE baseline</th>
              <th class="num ordenavel" data-col="wape_lgbm">WAPE LightGBM</th>
              <th class="num ordenavel" data-col="custo_baseline">Custo baseline</th>
              <th class="num ordenavel" data-col="custo_newsvendor">Custo Newsvendor</th>
              <th class="num ordenavel" data-col="economia_vs_baseline" aria-sort="descending">Economia</th>
              <th class="num ordenavel" data-col="economia_vs_baseline_pct">Economia (%)</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
      <div class="rodape-bloco">
        <span id="rodape-fonte-familias"></span>
        <span id="contagem-familias"></span>
      </div>
    </section>
  </div>

  <!-- VISAO 2: REPLICAR COM CSV PROPRIO (100% LOCAL NO NAVEGADOR) -->
  <div id="visao-csv" hidden>
    <header class="cabecalho">
      <div>
        <h1>Replicar o modelo para outro cenário (CSV local)</h1>
        <p class="subtitulo">Avalie qualquer série diária de vendas diretamente no navegador sem enviar dados para servidor externo. O navegador estima baseline sazonal e quantis empíricos dos resíduos para simular a política Newsvendor; baixe o <code>cenario.json</code> para rodar o LightGBM completo com SHAP e drift na CLI.</p>
      </div>
      <div class="meta-fonte">
        <span>Processamento: <strong>100% local no navegador</strong></span>
        <span>Privacidade: <strong>nenhum dado enviado à rede</strong></span>
      </div>
    </header>

    <section class="painel" style="margin-bottom: 20px;">
      <div class="painel-topo">
        <div>
          <h2>1. Carregar base CSV ou testar um cenário de exemplo</h2>
          <div class="painel-legenda">Formato mínimo: colunas de data (<code>AAAA-MM-DD</code>), categoria e demanda diária (unidade/loja é opcional).</div>
        </div>
        <div class="controles-linha">
          <button type="button" class="btn" id="btn-exemplo-farmacia">Carregar exemplo: Farmácia (dados de exemplo)</button>
          <button type="button" class="btn" id="btn-exemplo-moda">Carregar exemplo: E-commerce Moda (dados de exemplo)</button>
        </div>
      </div>

      <div class="zona-upload" id="zona-upload">
        <div>
          <strong id="status-arquivo-csv">Arraste um arquivo .csv aqui ou selecione no computador</strong>
          <div style="font-size:12px;color:var(--texto-sec);margin-top:3px;" id="detalhe-arquivo-csv">Separador vírgula (,) ou ponto e vírgula (;). Mínimo recomendado: 60 dias de histórico por categoria.</div>
        </div>
        <div class="controles-linha">
          <input type="file" id="input-arquivo-csv" accept=".csv,text/csv" hidden>
          <button type="button" class="btn btn-ativo" id="btn-escolher-csv">Escolher arquivo CSV</button>
        </div>
      </div>

      <div id="erro-csv" class="erro-inline" hidden></div>

      <div id="config-csv-bloco" hidden>
        <div class="mapa-colunas-grid">
          <div class="campo-form">
            <label for="map-col-data">Coluna de data</label>
            <select id="map-col-data"></select>
          </div>
          <div class="campo-form">
            <label for="map-col-unidade">Coluna de unidade/loja</label>
            <select id="map-col-unidade"></select>
          </div>
          <div class="campo-form">
            <label for="map-col-categoria">Coluna de categoria/SKU</label>
            <select id="map-col-categoria"></select>
          </div>
          <div class="campo-form">
            <label for="map-col-demanda">Coluna de demanda (vendas)</label>
            <select id="map-col-demanda"></select>
          </div>
          <div class="campo-form">
            <label for="csv-moeda">Moeda</label>
            <input type="text" id="csv-moeda" value="R$" maxlength="4">
          </div>
          <div class="campo-form">
            <label for="csv-cu-padrao">Custo ruptura padrão (c_u)</label>
            <input type="number" id="csv-cu-padrao" value="4.00" step="0.1" min="0.1">
          </div>
          <div class="campo-form">
            <label for="csv-co-padrao">Custo excesso padrão (c_o)</label>
            <input type="number" id="csv-co-padrao" value="1.00" step="0.1" min="0.05">
          </div>
        </div>

        <div class="controles-linha" style="justify-content:space-between;">
          <span class="selo selo-atencao" id="selo-origem-csv" hidden>Dados de exemplo (semente fixa)</span>
          <div class="controles-linha">
            <button type="button" class="btn btn-ativo" id="btn-calcular-csv">Executar backtest Newsvendor no navegador</button>
            <button type="button" class="btn" id="btn-baixar-config-csv">Baixar cenario.json para CLI LightGBM</button>
          </div>
        </div>
      </div>
    </section>

    <div id="resultado-csv-bloco" hidden>
      <section class="faixa-kpi" id="csv-kpis"></section>

      <div class="grade-duas" style="--colunas: 1.2fr 1fr;">
        <section class="painel">
          <div class="painel-topo">
            <div>
              <h2>Resultado por categoria (últimos 21 dias fora da amostra)</h2>
              <div class="painel-legenda">Ajuste custos individuais por categoria e clique em recalcular.</div>
            </div>
          </div>
          <div class="tabela-wrap">
            <table id="tabela-csv-categorias">
              <thead>
                <tr>
                  <th>Categoria</th>
                  <th class="num">c_u</th>
                  <th class="num">c_o</th>
                  <th class="num">q* ótimo</th>
                  <th class="num">Demanda</th>
                  <th class="num">Custo baseline</th>
                  <th class="num">Custo Newsvendor</th>
                  <th class="num">Economia (%)</th>
                </tr>
              </thead>
              <tbody></tbody>
            </table>
          </div>
        </section>

        <section class="painel">
          <div class="painel-topo">
            <div>
              <h2>Replicar com LightGBM + SHAP + Drift na CLI</h2>
              <div class="painel-legenda">Use o <code>cenario.json</code> baixado para treinar os modelos quantílicos completos.</div>
            </div>
          </div>
          <p style="margin:0 0 8px;font-size:13px;color:var(--texto-sec);">O cálculo acima roda 100% no navegador com baseline sazonal + quantis empíricos dos resíduos históricos (sem precisar de Python). Para rodar o pipeline completo com <strong>DuckDB, LightGBM quantílico, SHAP e monitor de drift</strong> e incorporar o cenário ao painel:</p>
          <div class="bloco-cli" id="comando-cli-csv"></div>
        </section>
      </div>
    </div>
  </div>
</main>

<script type="application/json" id="dados-painel">__JSON_DADOS__</script>
<script>
(function () {
  "use strict";

  const PACOTE = JSON.parse(document.getElementById("dados-painel").textContent);
  const CENARIOS = Array.isArray(PACOTE.cenarios) ? PACOTE.cenarios : [PACOTE];

  const fmtInt = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
  const fmtDec1 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const fmtDec2 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const fmtDec3 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
  const fmtMoedaNum = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 0 });

  const NOMES_MODELOS = {
    baseline_sazonal: "Baseline sazonal (4 sem.)",
    lgbm_ponto: "LightGBM ponto (log1p)",
    lgbm_quantilico_p50: "LightGBM quantílico (P50)",
    lgbm_q80_fixo: "LightGBM P80 fixo",
    lgbm_quantilico_newsvendor: "LightGBM Quantílico + Newsvendor",
  };

  let idxCenarioAtivo = 0;
  let modoVisao = "cenario"; // "cenario" | "csv"
  let estadoSim = {};
  let tetoEstoquePct = 100;
  let presetAtivo = "padrao";
  let perfilShapAtivo = "global";
  let ordemCol = "economia_vs_baseline";
  let ordemAsc = false;

  function cenarioAtual() { return CENARIOS[idxCenarioAtivo]; }
  function moedaAtual() { return (cenarioAtual().metadados_cenario && cenarioAtual().metadados_cenario.moeda) || "$"; }
  function unidadeAtual() { return (cenarioAtual().metadados_cenario && cenarioAtual().metadados_cenario.unidade_demanda) || "un."; }

  function fmtDinheiro(v) { return `${moedaAtual()} ${fmtMoedaNum.format(v)}`; }
  function fmtPct(fracao, casas = 1) {
    return (fracao * 100).toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas }) + "%";
  }
  function fmtSinalPct(pct, casas = 1) {
    return (pct > 0 ? "+" : "") + pct.toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas }) + "%";
  }
  function rotuloPerfil(cenario, chave) {
    const p = cenario.perfis_economicos[chave];
    return (p && p.rotulo) || chave;
  }

  // Barra de cenarios
  function montarBarraCenarios() {
    const grupo = document.getElementById("botoes-cenarios");
    grupo.innerHTML = `<span class="barra-rotulo">Cenário:</span>`;
    CENARIOS.forEach((cen, idx) => {
      const meta = cen.metadados_cenario || {};
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "aba-cenario" + (modoVisao === "cenario" && idx === idxCenarioAtivo ? " ativa" : "");
      btn.dataset.cenarioIdx = String(idx);
      btn.textContent = meta.titulo || `Cenário ${idx + 1}`;
      btn.addEventListener("click", () => {
        modoVisao = "cenario";
        idxCenarioAtivo = idx;
        alternarVisao();
        carregarCenarioAtivo();
      });
      grupo.appendChild(btn);
    });

    const btnCsv = document.createElement("button");
    btnCsv.type = "button";
    btnCsv.id = "aba-testar-csv";
    btnCsv.className = "aba-cenario aba-csv" + (modoVisao === "csv" ? " ativa" : "");
    btnCsv.textContent = "Testar seu CSV (no navegador)";
    btnCsv.addEventListener("click", () => {
      modoVisao = "csv";
      alternarVisao();
    });
    grupo.appendChild(btnCsv);
  }

  function alternarVisao() {
    document.getElementById("visao-cenario").hidden = modoVisao !== "cenario";
    document.getElementById("visao-csv").hidden = modoVisao !== "csv";
    montarBarraCenarios();
    if (modoVisao === "cenario") {
      redesenharGraficos();
    }
  }

  // ---------- VISAO CENARIO PRE-TREINADO ----------
  function restaurarEstadoSim(cenario) {
    estadoSim = {};
    for (const [k, p] of Object.entries(cenario.perfis_economicos)) {
      estadoSim[k] = { cu: p.custo_ruptura, co: p.custo_excesso };
    }
    tetoEstoquePct = 100;
    presetAtivo = "padrao";
    document.getElementById("slider-teto-estoque").value = "100";
    marcarPresetAtivo("padrao");
  }

  function marcarPresetAtivo(nome) {
    presetAtivo = nome;
    document.querySelectorAll("#sim-presets button").forEach(b => {
      b.classList.toggle("btn-ativo", b.dataset.preset === nome);
    });
  }

  function buscarCurvaQuantil(curva, q) {
    const qLim = Math.min(0.95, Math.max(0.50, q));
    const idxBaixo = Math.floor(qLim * 100) / 100;
    const idxAlto = Math.min(0.95, Math.ceil(qLim * 100) / 100);
    const p0 = curva[idxBaixo.toFixed(2)] || curva["0.50"];
    const p1 = curva[idxAlto.toFixed(2)] || p0;
    const ped0 = p0.length >= 3 ? p0[2] : 0;
    const ped1 = p1.length >= 3 ? p1[2] : ped0;
    if (idxAlto === idxBaixo) return [p0[0], p0[1], ped0];
    const peso = (qLim - idxBaixo) / (idxAlto - idxBaixo);
    return [
      p0[0] + (p1[0] - p0[0]) * peso,
      p0[1] + (p1[1] - p0[1]) * peso,
      ped0 + (ped1 - ped0) * peso,
    ];
  }

  function estaNoPadraoSim(cenario) {
    if (tetoEstoquePct < 100) return false;
    for (const [k, p] of Object.entries(cenario.perfis_economicos)) {
      if (Math.abs(estadoSim[k].cu - p.custo_ruptura) > 1e-6) return false;
      if (Math.abs(estadoSim[k].co - p.custo_excesso) > 1e-6) return false;
    }
    return true;
  }

  function resolverLagrangeEstoque(cenario, chavesPerfis) {
    // Pedido total sem restricao
    let pedidoIrrestrito = 0;
    let pedidoMinimo = 0;
    for (const k of chavesPerfis) {
      const st = estadoSim[k];
      const q0 = st.cu / (st.cu + st.co);
      const grade = cenario.simulador_grade[k];
      const [, , ped] = buscarCurvaQuantil(grade.curva_quantil_rup_exc, q0);
      const [, , pedMin] = buscarCurvaQuantil(grade.curva_quantil_rup_exc, 0.50);
      pedidoIrrestrito += ped;
      pedidoMinimo += pedMin;
    }
    if (tetoEstoquePct >= 100 || pedidoIrrestrito <= 0) {
      return { lambda: 0, pedidoAlvo: pedidoIrrestrito, pedidoIrrestrito };
    }
    const alvo = Math.max(pedidoMinimo, pedidoIrrestrito * (tetoEstoquePct / 100));
    let lo = 0;
    let hi = Math.max(...chavesPerfis.map(k => estadoSim[k].cu)) * 1.5;
    for (let it = 0; it < 28; it++) {
      const mid = (lo + hi) / 2;
      let somaPed = 0;
      for (const k of chavesPerfis) {
        const st = estadoSim[k];
        const qAdj = Math.max(0.50, (st.cu - mid) / (st.cu + st.co));
        const [, , ped] = buscarCurvaQuantil(cenario.simulador_grade[k].curva_quantil_rup_exc, qAdj);
        somaPed += ped;
      }
      if (somaPed > alvo) lo = mid;
      else hi = mid;
    }
    return { lambda: (lo + hi) / 2, pedidoAlvo: alvo, pedidoIrrestrito };
  }

  function montarControlesSimulador(cenario) {
    const cont = document.getElementById("sim-perfis");
    cont.innerHTML = "";
    const chaves = Object.keys(cenario.perfis_economicos);
    for (const chave of chaves) {
      const st = estadoSim[chave];
      const qOtimo = st.cu / (st.cu + st.co);
      const bloco = document.createElement("div");
      bloco.className = "sim-perfil";
      bloco.innerHTML = `
        <div class="sim-perfil-cab">
          <span class="sim-perfil-nome">${rotuloPerfil(cenario, chave)}</span>
          <span class="sim-q-badge" id="badge-q-${chave}">q* = ${(qOtimo * 100).toFixed(1)}%</span>
        </div>
        <div class="controle-slider">
          <label for="cu-${chave}">
            <span>Custo ruptura (c<sub>u</sub>)</span>
            <strong id="val-cu-${chave}">${moedaAtual()} ${fmtDec2.format(st.cu)}</strong>
          </label>
          <input type="range" id="cu-${chave}" min="0.5" max="8.0" step="0.1" value="${st.cu}">
        </div>
        <div class="controle-slider">
          <label for="co-${chave}">
            <span>Custo excesso (c<sub>o</sub>)</span>
            <strong id="val-co-${chave}">${moedaAtual()} ${fmtDec2.format(st.co)}</strong>
          </label>
          <input type="range" id="co-${chave}" min="0.1" max="5.0" step="0.05" value="${st.co}">
        </div>
      `;
      cont.appendChild(bloco);

      bloco.querySelector(`#cu-${chave}`).addEventListener("input", (e) => {
        estadoSim[chave].cu = parseFloat(e.target.value);
        marcarPresetAtivo("custom");
        atualizarSimulador();
      });
      bloco.querySelector(`#co-${chave}`).addEventListener("input", (e) => {
        estadoSim[chave].co = parseFloat(e.target.value);
        marcarPresetAtivo("custom");
        atualizarSimulador();
      });
    }
  }

  function atualizarSimulador() {
    const cenario = cenarioAtual();
    const chaves = Object.keys(cenario.perfis_economicos);
    const finMapa = {};
    for (const r of cenario.financeiro_politicas) finMapa[`${r.politica}__${r.perfil}`] = r;

    const lag = resolverLagrangeEstoque(cenario, chaves);
    const tetoEl = document.getElementById("val-teto-estoque");
    if (tetoEstoquePct >= 100) {
      tetoEl.textContent = "100% (sem restrição · λ = 0,00)";
    } else {
      tetoEl.textContent = `${tetoEstoquePct}% do pedido ótimo (${fmtInt.format(lag.pedidoAlvo)} ${unidadeAtual()} · λ = ${fmtDec2.format(lag.lambda)})`;
    }

    let demTotal = 0;
    const acum = {
      baseline: { rupUn: 0, excUn: 0, rup$: 0, exc$: 0 },
      ponto: { rupUn: 0, excUn: 0, rup$: 0, exc$: 0 },
      q80: { rupUn: 0, excUn: 0, rup$: 0, exc$: 0 },
      newsvendor: { rupUn: 0, excUn: 0, rup$: 0, exc$: 0 },
    };

    const ehPadrao = estaNoPadraoSim(cenario);
    for (const chave of chaves) {
      const st = estadoSim[chave];
      const qIrrestrito = st.cu / (st.cu + st.co);
      const qEfetivo = tetoEstoquePct < 100
        ? Math.max(0.50, (st.cu - lag.lambda) / (st.cu + st.co))
        : qIrrestrito;

      document.getElementById(`val-cu-${chave}`).textContent = `${moedaAtual()} ${fmtDec2.format(st.cu)}`;
      document.getElementById(`val-co-${chave}`).textContent = `${moedaAtual()} ${fmtDec2.format(st.co)}`;
      const badge = document.getElementById(`badge-q-${chave}`);
      badge.textContent = `q* = ${(qEfetivo * 100).toFixed(1)}%`;
      badge.classList.toggle("restrito", tetoEstoquePct < 100 && Math.abs(qEfetivo - qIrrestrito) > 0.005);

      const grade = cenario.simulador_grade[chave];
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

      if (ehPadrao && finMapa[`lgbm_quantilico_newsvendor__${chave}`]) {
        const reg = finMapa[`lgbm_quantilico_newsvendor__${chave}`];
        acum.newsvendor.rupUn += reg.unidades_ruptura;
        acum.newsvendor.excUn += reg.unidades_excesso;
        acum.newsvendor.rup$ += reg.custo_ruptura_total;
        acum.newsvendor.exc$ += reg.custo_excesso_total;
      } else {
        const [rNv, eNv] = buscarCurvaQuantil(grade.curva_quantil_rup_exc, qEfetivo);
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
        <div class="val">${fmtDinheiro(totalNv)}</div>
        <div class="sub">Ruptura ${fmtDinheiro(acum.newsvendor.rup$)} · Excesso ${fmtDinheiro(acum.newsvendor.exc$)}</div>
      </div>
      <div class="sim-metrica">
        <div class="rot">Economia vs. baseline sazonal</div>
        <div class="val ${econBase$ >= 0 ? "val-positivo" : "val-ruptura"}">${fmtDinheiro(econBase$)} (${fmtSinalPct(econBaseP, 1)})</div>
        <div class="sub">Baseline: ${fmtDinheiro(totalBase)}</div>
      </div>
      <div class="sim-metrica">
        <div class="rot">Economia vs. LightGBM ponto</div>
        <div class="val ${econPonto$ >= 0 ? "val-positivo" : "val-ruptura"}">${fmtDinheiro(econPonto$)} (${fmtSinalPct(econPontoP, 1)})</div>
        <div class="sub">Ponto (média log1p): ${fmtDinheiro(totalPonto)}</div>
      </div>
    `;

    const m = moedaAtual();
    document.getElementById("th-rup").textContent = `Custo ruptura (${m})`;
    document.getElementById("th-exc").textContent = `Custo excesso (${m})`;
    document.getElementById("th-tot").textContent = `Custo total (${m})`;

    const linhasPol = [
      ["Baseline sazonal (4 sem.)", acum.baseline],
      ["LightGBM ponto (log1p)", acum.ponto],
      ["LightGBM P80 fixo", acum.q80],
      [tetoEstoquePct < 100 ? `Newsvendor restrito (${tetoEstoquePct}%)` : "LightGBM Quantílico + Newsvendor", acum.newsvendor],
    ];

    document.querySelector("#tabela-politicas tbody").innerHTML = linhasPol.map(([nome, obj], idx) => {
      const tot = obj.rup$ + obj.exc$;
      const atend = demTotal > 0 ? Math.max(0, 1 - obj.rupUn / demTotal) : 1;
      const diffPct = totalBase > 0 ? ((tot - totalBase) / totalBase) * 100 : 0;
      const destaque = idx === 3 ? ' style="background:var(--destaque-suave);font-weight:600;"' : "";
      return `<tr${destaque}>
        <td>${nome}</td>
        <td class="num">${fmtPct(atend, 1)}</td>
        <td class="num">${fmtMoedaNum.format(obj.rup$)}</td>
        <td class="num">${fmtMoedaNum.format(obj.exc$)}</td>
        <td class="num">${fmtMoedaNum.format(tot)}</td>
        <td class="num">${idx === 0 ? "referência" : fmtSinalPct(diffPct, 1)}</td>
      </tr>`;
    }).join("");
  }

  function aplicarPreset(nome) {
    const cenario = cenarioAtual();
    restaurarEstadoSim(cenario);
    const chaves = Object.keys(cenario.perfis_economicos);
    if (nome === "ruptura_cara") {
      for (const k of chaves) {
        estadoSim[k].cu = Math.min(8.0, Number((estadoSim[k].cu * 1.5).toFixed(1)));
        estadoSim[k].co = Math.max(0.1, Number((estadoSim[k].co * 0.8).toFixed(2)));
      }
    } else if (nome === "descarte_caro") {
      for (const k of chaves) {
        estadoSim[k].co = Math.min(5.0, Number((estadoSim[k].co * 1.6).toFixed(2)));
      }
    } else if (nome === "capital_restrito") {
      tetoEstoquePct = 92;
      document.getElementById("slider-teto-estoque").value = "92";
    }
    marcarPresetAtivo(nome);
    montarControlesSimulador(cenario);
    atualizarSimulador();
  }

  document.querySelectorAll("#sim-presets button").forEach(btn => {
    btn.addEventListener("click", () => aplicarPreset(btn.dataset.preset));
  });

  document.getElementById("slider-teto-estoque").addEventListener("input", (e) => {
    tetoEstoquePct = parseInt(e.target.value, 10);
    marcarPresetAtivo(tetoEstoquePct === 92 ? "capital_restrito" : "custom");
    atualizarSimulador();
  });

  document.getElementById("btn-reset-sim").addEventListener("click", () => {
    restaurarEstadoSim(cenarioAtual());
    montarControlesSimulador(cenarioAtual());
    atualizarSimulador();
  });

  // Graficos SVG
  function desenharSerieTemporal() {
    const cenario = cenarioAtual();
    const cont = document.getElementById("grafico-serie");
    const seletor = document.getElementById("seletor-serie");
    const largura = Math.max(320, Math.floor(cont.clientWidth));
    const altura = 280;
    const serie = cenario.series_exemplo.find(s => s.id === seletor.value) || cenario.series_exemplo[0];
    if (!serie) return;
    const pts = serie.pontos;

    const pad = { top: 20, right: 20, bottom: 38, left: 56 };
    const w = largura - pad.left - pad.right;
    const h = altura - pad.top - pad.bottom;

    const maxY = Math.max(1, ...pts.flatMap(p => [p.real, p.baseline, p.p95, p.pedido_nv])) * 1.12;
    const sx = (i) => pad.left + (pts.length > 1 ? (i / (pts.length - 1)) * w : w / 2);
    const sy = (v) => pad.top + h - (v / maxY) * h;

    const linha = (fn) => pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(fn(p)).toFixed(1)}`).join(" ");
    const areaSup = pts.map((p, i) => `${sx(i).toFixed(1)},${sy(p.p95).toFixed(1)}`).join(" ");
    const areaInf = [...pts].reverse().map((p, idx) => `${sx(pts.length - 1 - idx).toFixed(1)},${sy(p.p50).toFixed(1)}`).join(" ");

    const gradeY = [0, 0.25, 0.5, 0.75, 1.0].map(f => {
      const v = maxY * f;
      return `<line x1="${pad.left}" y1="${sy(v).toFixed(1)}" x2="${pad.left + w}" y2="${sy(v).toFixed(1)}" stroke="#E6ECE9" stroke-width="1"/>
              <text x="${pad.left - 8}" y="${(sy(v) + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#51605B">${fmtInt.format(v)}</text>`;
    }).join("");

    const passoX = largura < 480 ? 3 : 2;
    const rotulosX = pts.map((p, i) => {
      const ehUltimo = i === pts.length - 1;
      const muitoPerto = !ehUltimo && (pts.length - 1 - i) < passoX;
      if (muitoPerto || (i % passoX !== 0 && !ehUltimo)) return "";
      const [, mm, dd] = p.data.split("-");
      return `<text x="${sx(i).toFixed(1)}" y="${altura - 12}" text-anchor="middle" font-size="11" fill="#51605B">${dd}/${mm}</text>`;
    }).join("");

    let idxPico = 0;
    for (let i = 1; i < pts.length; i++) if (pts[i].real > pts[idxPico].real) idxPico = i;
    const pico = pts[idxPico];
    const px = sx(idxPico), py = sy(pico.real);
    const ancora = px > pad.left + w * 0.72 ? "end" : "start";
    const dx = ancora === "end" ? -8 : 8;

    cont.innerHTML = `
      <svg viewBox="0 0 ${largura} ${altura}" width="${largura}" height="${altura}" role="img" aria-label="Demanda diária e previsão probabilística">
        ${gradeY}
        <polygon points="${areaSup} ${areaInf}" fill="rgba(31, 91, 77, 0.14)" stroke="none"/>
        <path d="${linha(p => p.baseline)}" fill="none" stroke="#7A8A84" stroke-width="1.6" stroke-dasharray="4 3"/>
        <path d="${linha(p => p.pedido_nv)}" fill="none" stroke="#1F5B4D" stroke-width="2.2"/>
        <path d="${linha(p => p.real)}" fill="none" stroke="#19211F" stroke-width="2.2"/>
        <circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="3.5" fill="#19211F"/>
        <text x="${(px + dx).toFixed(1)}" y="${Math.max(14, py - 6).toFixed(1)}" text-anchor="${ancora}" font-size="11" font-weight="600" fill="#19211F" stroke="#FFFFFF" stroke-width="3" paint-order="stroke">Pico: ${fmtInt.format(pico.real)} ${unidadeAtual()}</text>
        ${rotulosX}
      </svg>
    `;

    const somaReal = pts.reduce((a, p) => a + p.real, 0);
    const somaNv = pts.reduce((a, p) => a + p.pedido_nv, 0);
    const diasCob = pts.filter(p => p.real <= p.pedido_nv).length;
    document.getElementById("resumo-serie-ativa").innerHTML = `
      <span>Perfil: <strong>${rotuloPerfil(cenario, serie.perfil)}</strong> · quantil ótimo <span class="formula">q* = ${(serie.quantil_otimo * 100).toFixed(1)}%</span></span>
      <span>${pts.length} dias: demanda ${fmtInt.format(somaReal)} ${unidadeAtual()} · pedido Newsvendor ${fmtInt.format(somaNv)} ${unidadeAtual()} · ${diasCob} de ${pts.length} dias sem ruptura</span>
    `;
  }

  function desenharCalibracao() {
    const cenario = cenarioAtual();
    const cont = document.getElementById("grafico-calibracao");
    const largura = Math.max(300, Math.floor(cont.clientWidth));
    const altura = 235;
    const cal = cenario.calibracao_quantis;

    const pad = { top: 20, right: 24, bottom: 38, left: 52 };
    const w = largura - pad.left - pad.right;
    const h = altura - pad.top - pad.bottom;

    const sx = (v) => pad.left + ((v - 0.45) / 0.55) * w;
    const sy = (v) => pad.top + h - ((v - 0.45) / 0.55) * h;

    const grades = [0.50, 0.65, 0.80, 0.95].map(m => `
      <line x1="${pad.left}" y1="${sy(m).toFixed(1)}" x2="${pad.left + w}" y2="${sy(m).toFixed(1)}" stroke="#E6ECE9" stroke-width="1"/>
      <text x="${pad.left - 8}" y="${(sy(m) + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#51605B">${Math.round(m * 100)}%</text>
      <text x="${sx(m).toFixed(1)}" y="${altura - 12}" text-anchor="middle" font-size="11" fill="#51605B">P${Math.round(m * 100)}</text>
    `).join("");

    const ptsAtivos = cal.map(c => `${sx(c.quantil_nominal).toFixed(1)},${sy(c.cobertura_empirica_ativos).toFixed(1)}`).join(" ");
    const pontos = cal.map((c, idx) => {
      const cx = sx(c.quantil_nominal), cy = sy(c.cobertura_empirica_ativos);
      const dy = idx % 2 === 0 ? -10 : 16;
      return `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="4.5" fill="#1F5B4D" stroke="#FFFFFF" stroke-width="1.5"/>
              <text x="${cx.toFixed(1)}" y="${(cy + dy).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="600" fill="#19211F" stroke="#FFFFFF" stroke-width="3" paint-order="stroke">${(c.cobertura_empirica_ativos * 100).toFixed(1)}%</text>`;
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

  function desenharShap() {
    const cenario = cenarioAtual();
    const cont = document.getElementById("grafico-shap");
    const largura = Math.max(320, Math.floor(cont.clientWidth));
    const lista = perfilShapAtivo === "global"
      ? cenario.shap.global_top12
      : (cenario.shap.por_perfil_top6[perfilShapAtivo] || cenario.shap.global_top12);

    const estreito = largura < 520;
    const maxVal = Math.max(0.001, ...lista.map(d => d.shap_medio_abs));
    let altura = 0, conteudo = "";

    if (estreito) {
      const altItem = 40;
      const pad = { top: 8, right: 54, bottom: 10, left: 4 };
      altura = pad.top + pad.bottom + lista.length * altItem;
      const w = Math.max(100, largura - pad.left - pad.right);
      conteudo = lista.map((item, i) => {
        const y = pad.top + i * altItem;
        const bw = (item.shap_medio_abs / maxVal) * w;
        const rot = item.rotulo.length > 36 ? item.rotulo.slice(0, 35) + "…" : item.rotulo;
        return `<text x="${pad.left}" y="${y + 13}" text-anchor="start" font-size="11.5" fill="#19211F">${rot}</text>
                <rect x="${pad.left}" y="${y + 19}" width="${Math.max(2, bw).toFixed(1)}" height="12" rx="1.5" fill="${i < 3 ? "#1F5B4D" : "#5D877C"}"/>
                <text x="${(pad.left + bw + 6).toFixed(1)}" y="${y + 29}" text-anchor="start" font-size="11" font-weight="600" fill="#19211F">${fmtDec1.format(item.participacao_pct)}%</text>`;
      }).join("");
    } else {
      const altBar = 28;
      const pad = { top: 12, right: 64, bottom: 16, left: Math.min(235, Math.floor(largura * 0.42)) };
      altura = pad.top + pad.bottom + lista.length * altBar;
      const w = Math.max(80, largura - pad.left - pad.right);
      const barras = lista.map((item, i) => {
        const y = pad.top + i * altBar;
        const bw = (item.shap_medio_abs / maxVal) * w;
        const rot = item.rotulo.length > 30 ? item.rotulo.slice(0, 29) + "…" : item.rotulo;
        return `<text x="${pad.left - 10}" y="${y + 17}" text-anchor="end" font-size="12" fill="#19211F">${rot}</text>
                <rect x="${pad.left}" y="${y + 5}" width="${Math.max(2, bw).toFixed(1)}" height="16" rx="1.5" fill="${i < 3 ? "#1F5B4D" : "#5D877C"}"/>
                <text x="${(pad.left + bw + 7).toFixed(1)}" y="${y + 17}" text-anchor="start" font-size="11.5" font-weight="600" fill="#19211F">${fmtDec1.format(item.participacao_pct)}%</text>`;
      }).join("");
      conteudo = `<line x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${altura - pad.bottom}" stroke="#B5C3BD" stroke-width="1"/>${barras}`;
    }

    cont.innerHTML = `<svg viewBox="0 0 ${largura} ${altura}" width="${largura}" height="${altura}" role="img" aria-label="Importância SHAP">${conteudo}</svg>`;
    document.getElementById("rodape-shap").textContent =
      `Amostra estratificada de ${fmtInt.format(cenario.shap.amostra_observacoes)} previsões reais na última janela · escala ${cenario.shap.escala}`;
  }

  function renderizarTabelaFamilias() {
    const cenario = cenarioAtual();
    const perfilFiltro = document.getElementById("filtro-perfil-familia").value;
    const termo = document.getElementById("busca-familia").value.trim().toLowerCase();

    const filtradas = cenario.por_familia.filter(item => {
      if (perfilFiltro !== "todos" && item.perfil !== perfilFiltro) return false;
      if (termo && !item.familia.toLowerCase().includes(termo)) return false;
      return true;
    });

    filtradas.sort((a, b) => {
      const va = a[ordemCol], vb = b[ordemCol];
      if (typeof va === "string") return ordemAsc ? va.localeCompare(vb, "pt-BR") : vb.localeCompare(va, "pt-BR");
      return ordemAsc ? va - vb : vb - va;
    });

    const maxEcon = Math.max(1, ...cenario.por_familia.map(x => Math.abs(x.economia_vs_baseline)));
    const tbody = document.querySelector("#tabela-familias tbody");
    if (filtradas.length === 0) {
      tbody.innerHTML = `<tr><td colspan="10" style="text-align:center;color:var(--texto-sec);padding:20px;">Nenhuma categoria corresponde ao filtro aplicado.</td></tr>`;
    } else {
      tbody.innerHTML = filtradas.map(f => {
        const larguraBarra = Math.min(100, (Math.max(0, f.economia_vs_baseline) / maxEcon) * 100);
        const cls = f.economia_vs_baseline >= 0 ? "val-positivo" : "val-ruptura";
        return `<tr>
          <td><strong>${f.familia}</strong></td>
          <td><span class="selo selo-perfil">${rotuloPerfil(cenario, f.perfil)}</span></td>
          <td class="num">${fmtPct(f.quantil_otimo, 1)}</td>
          <td class="num">${fmtInt.format(f.demanda_real)}</td>
          <td class="num">${fmtPct(f.wape_baseline, 1)}</td>
          <td class="num">${fmtPct(f.wape_lgbm, 1)}</td>
          <td class="num">${fmtMoedaNum.format(f.custo_baseline)}</td>
          <td class="num">${fmtMoedaNum.format(f.custo_newsvendor)}</td>
          <td class="num"><div class="barra-celula"><span class="barra-trilho"><span class="barra-preenchimento" style="width:${larguraBarra.toFixed(1)}%"></span></span><span class="${cls}" style="font-weight:600;">${fmtMoedaNum.format(f.economia_vs_baseline)}</span></div></td>
          <td class="num ${cls}">${fmtSinalPct(f.economia_vs_baseline_pct, 1)}</td>
        </tr>`;
      }).join("");
    }
    const n = filtradas.length;
    document.getElementById("contagem-familias").textContent = n === 1 ? "1 categoria exibida" : `${n} categorias exibidas`;
  }

  function carregarCenarioAtivo() {
    const cenario = cenarioAtual();
    const meta = cenario.metadados_cenario || {};
    const qIng = cenario.qualidade_ingestao;
    const cfgBt = cenario.configuracao_backtest;

    document.getElementById("titulo-cenario").textContent = meta.titulo || "Previsão probabilística e reposição";
    document.getElementById("subtitulo-cenario").textContent = meta.subtitulo || "";
    document.getElementById("aviso-premissa").innerHTML = `<strong>Premissa econômica explícita:</strong> ${meta.nota_premissa || ""}`;
    document.getElementById("meta-fonte").innerHTML = [
      `<span>Base ativa: <strong>${fmtInt.format(qIng.total_linhas_ativas)}</strong> linhas</span>`,
      `<span>Período: <strong>${qIng.data_minima}</strong> a <strong>${qIng.data_maxima}</strong></span>`,
      `<span>Backtest: <strong>${cfgBt.janelas.length}</strong> janelas (${fmtInt.format(cfgBt.observacoes_backtest)} obs.)</span>`,
    ].join("");

    const finMapa = {};
    for (const r of cenario.financeiro_politicas) finMapa[`${r.politica}__${r.perfil}`] = r;
    const metMapa = {};
    for (const m of cenario.metricas_modelos) metMapa[`${m.modelo}__${m.janela}`] = m;

    const cBase = finMapa["baseline_sazonal__consolidado"];
    const cPonto = finMapa["lgbm_ponto__consolidado"];
    const cNv = finMapa["lgbm_quantilico_newsvendor__consolidado"];
    const econBase = cBase.custo_total - cNv.custo_total;
    const econBasePct = (econBase / cBase.custo_total) * 100;
    const econPontoPct = ((cPonto.custo_total - cNv.custo_total) / cPonto.custo_total) * 100;
    const mBase = metMapa["baseline_sazonal__consolidado"];
    const mPonto = metMapa["lgbm_ponto__consolidado"];
    const mQ50 = metMapa["lgbm_quantilico_p50__consolidado"];

    document.getElementById("faixa-kpi").innerHTML = `
      <div class="kpi-bloco kpi-destaque">
        <div class="kpi-rotulo">Economia líquida Newsvendor vs. baseline (${cfgBt.janelas.length} janelas)</div>
        <div class="kpi-valor">${fmtDinheiro(econBase)} (${fmtDec1.format(econBasePct)}%)</div>
        <div class="kpi-detalhe">Custo ${fmtDinheiro(cNv.custo_total)} vs. ${fmtDinheiro(cBase.custo_total)} no baseline · ${fmtDec1.format(econPontoPct)}% abaixo do LightGBM ponto</div>
      </div>
      <div class="kpi-bloco">
        <div class="kpi-rotulo">Acurácia de previsão (WAPE consolidado)</div>
        <div class="kpi-valor">${fmtPct(mPonto.wape, 1)}</div>
        <div class="kpi-detalhe">Baseline sazonal: ${fmtPct(mBase.wape, 1)} · ganho de ${fmtDec1.format((mBase.wape - mPonto.wape) * 100)} p.p.</div>
      </div>
      <div class="kpi-bloco">
        <div class="kpi-rotulo">Erro logarítmico (RMSLE)</div>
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
      cenario.conferencia_financeira_duckdb_ok ? "conferido (divergência < 0,05)" : "divergência";
    document.getElementById("rodape-obs-backtest").textContent =
      `Treino completo: ${fmtDec1.format(cfgBt.tempo_treino_segundos)} s · ${fmtInt.format(cfgBt.observacoes_backtest)} previsões`;

    restaurarEstadoSim(cenario);
    montarControlesSimulador(cenario);
    atualizarSimulador();

    // Seletor de series
    const ultJ = cfgBt.janelas[cfgBt.janelas.length - 1];
    document.getElementById("legenda-serie").textContent = `Última janela fechada (${ultJ.inicio} a ${ultJ.fim})`;
    const selSerie = document.getElementById("seletor-serie");
    selSerie.innerHTML = "";
    for (const s of cenario.series_exemplo) {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = `Unidade ${s.loja_id} — ${s.familia} (${rotuloPerfil(cenario, s.perfil)})`;
      selSerie.appendChild(opt);
    }

    // Tabela de metricas
    const metExibir = cenario.metricas_modelos.filter(m => m.janela === "consolidado" || m.modelo === "lgbm_ponto");
    document.querySelector("#tabela-metricas tbody").innerHTML = metExibir.map(m => {
      const dest = m.janela === "consolidado" && m.modelo === "lgbm_ponto" ? ' style="background:var(--destaque-suave);font-weight:600;"' : "";
      return `<tr${dest}>
        <td>${NOMES_MODELOS[m.modelo] || m.modelo}</td>
        <td>${m.janela}</td>
        <td class="num">${fmtPct(m.wape, 1)}</td>
        <td class="num">${fmtDec3.format(m.rmsle)}</td>
        <td class="num">${fmtDec1.format(m.mae)}</td>
        <td class="num">${fmtSinalPct(m.vies_percentual * 100, 1)}</td>
      </tr>`;
    }).join("");

    // Filtros SHAP
    perfilShapAtivo = "global";
    const fShap = document.getElementById("filtros-shap");
    fShap.innerHTML = `<button type="button" class="btn btn-ativo" data-perfil="global">Global (top 12)</button>`;
    for (const k of Object.keys(cenario.perfis_economicos)) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn";
      b.dataset.perfil = k;
      b.textContent = rotuloPerfil(cenario, k);
      fShap.appendChild(b);
    }
    fShap.querySelectorAll("button").forEach(btn => {
      btn.addEventListener("click", () => {
        fShap.querySelectorAll("button").forEach(b => b.classList.remove("btn-ativo"));
        btn.classList.add("btn-ativo");
        perfilShapAtivo = btn.dataset.perfil;
        desenharShap();
      });
    });

    // Drift
    const dr = cenario.drift;
    document.getElementById("legenda-drift").textContent =
      `Referência: ${dr.periodo_referencia} (${fmtInt.format(dr.observacoes_referencia)} obs.) × recente: ${dr.periodo_atual} (${fmtInt.format(dr.observacoes_atual)} obs.)`;
    const clsDr = { estavel: "selo-estavel", atencao: "selo-atencao", critico: "selo-critico" };
    const txtDr = { estavel: "Estável (< 0,10)", atencao: "Atenção (0,10–0,25)", critico: "Crítico (≥ 0,25)" };
    document.querySelector("#tabela-drift tbody").innerHTML = dr.variaveis.map(v => `
      <tr>
        <td><strong>${v.rotulo}</strong></td>
        <td class="num">${fmtDec2.format(v.media_referencia)}</td>
        <td class="num">${fmtDec2.format(v.media_atual)}</td>
        <td class="num">${fmtSinalPct(v.variacao_media_pct, 1)}</td>
        <td class="num">${fmtDec3.format(v.psi)}</td>
        <td><span class="selo ${clsDr[v.status_psi] || "selo-perfil"}">${txtDr[v.status_psi] || v.status_psi}</span></td>
        <td class="num">${fmtDec3.format(v.ks_estatistica)}</td>
      </tr>
    `).join("");

    // Filtros e tabela de categorias
    const nFams = cenario.por_familia.length;
    document.getElementById("titulo-tabela-familias").textContent =
      nFams === 1 ? "Desempenho por categoria (1 categoria)" : `Desempenho por categoria (${nFams} categorias)`;
    const selPerf = document.getElementById("filtro-perfil-familia");
    selPerf.innerHTML = `<option value="todos">Todos os perfis</option>` +
      Object.keys(cenario.perfis_economicos).map(k => `<option value="${k}">${rotuloPerfil(cenario, k)}</option>`).join("");
    document.getElementById("busca-familia").value = "";
    document.getElementById("rodape-fonte-familias").textContent =
      `Fonte: ${meta.fonte || "Base pública"} · Pipeline causal em DuckDB`;

    renderizarTabelaFamilias();
    redesenharGraficos();
  }

  document.getElementById("seletor-serie").addEventListener("change", desenharSerieTemporal);
  document.getElementById("filtro-perfil-familia").addEventListener("change", renderizarTabelaFamilias);
  document.getElementById("busca-familia").addEventListener("input", renderizarTabelaFamilias);
  document.querySelectorAll("#tabela-familias th.ordenavel").forEach(th => {
    th.addEventListener("click", () => {
      const col = th.dataset.col;
      if (ordemCol === col) ordemAsc = !ordemAsc;
      else { ordemCol = col; ordemAsc = col === "familia" || col === "perfil"; }
      document.querySelectorAll("#tabela-familias th.ordenavel").forEach(h => h.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", ordemAsc ? "ascending" : "descending");
      renderizarTabelaFamilias();
    });
  });

  function redesenharGraficos() {
    if (modoVisao !== "cenario") return;
    desenharSerieTemporal();
    desenharCalibracao();
    desenharShap();
  }

  // ---------- VISAO 2: MODO CSV CLIENT-SIDE (100% LOCAL NO NAVEGADOR) ----------
  let csvCabecalho = [];
  let csvLinhas = [];
  let csvNomeArquivo = "meu_cenario.csv";
  let csvEhExemplo = false;
  let csvCustosCat = {};

  function gerarExemploCsv(tipo) {
    // Gerador deterministico (LCG com semente fixa) para demonstracao local
    let semente = tipo === "farmacia" ? 4219 : 7731;
    const rand = () => { semente = (semente * 1664525 + 1013904223) % 4294967296; return semente / 4294967296; };
    const configs = tipo === "farmacia"
      ? [
          { cat: "TERMOLABEIS", base: 42, vol: 0.28, cu: 8.5, co: 5.5 },
          { cat: "MIP_OTC", base: 135, vol: 0.24, cu: 4.2, co: 0.7 },
          { cat: "HIGIENE_DERMO", base: 95, vol: 0.22, cu: 5.0, co: 0.6 },
          { cat: "USO_CONTINUO", base: 180, vol: 0.16, cu: 6.0, co: 0.8 },
        ]
      : [
          { cat: "SAZONAL_VERAO", base: 70, vol: 0.38, cu: 18.0, co: 9.0 },
          { cat: "BASICOS_ALGODAO", base: 210, vol: 0.20, cu: 12.0, co: 1.8 },
          { cat: "CALCADOS", base: 85, vol: 0.30, cu: 25.0, co: 4.5 },
          { cat: "ACESSORIOS", base: 110, vol: 0.25, cu: 10.0, co: 1.5 },
        ];
    const cab = ["data", "loja", "categoria", "vendas"];
    const linhas = [];
    const inicio = new Date(Date.UTC(2025, 0, 1));
    csvCustosCat = {};
    for (const c of configs) csvCustosCat[c.cat] = { cu: c.cu, co: c.co };

    for (let d = 0; d < 120; d++) {
      const dt = new Date(inicio.getTime() + d * 86400000);
      const iso = dt.toISOString().slice(0, 10);
      const dow = dt.getUTCDay();
      const fatorDow = dow === 6 ? 1.28 : (dow === 0 ? 0.78 : (dow === 5 ? 1.15 : 0.96));
      for (const loja of ["L01", "L02"]) {
        const multLoja = loja === "L01" ? 1.15 : 0.85;
        for (const c of configs) {
          const z = (rand() + rand() + rand() - 1.5) * 1.15;
          const val = Math.max(0, Math.round(c.base * multLoja * fatorDow * (1 + z * c.vol)));
          linhas.push([iso, loja, c.cat, String(val)]);
        }
      }
    }
    csvCabecalho = cab;
    csvLinhas = linhas;
    csvNomeArquivo = tipo === "farmacia" ? "exemplo_farmacia.csv" : "exemplo_ecommerce_moda.csv";
    csvEhExemplo = true;
    document.getElementById("csv-moeda").value = "R$";
    document.getElementById("csv-cu-padrao").value = tipo === "farmacia" ? "5.00" : "15.00";
    document.getElementById("csv-co-padrao").value = tipo === "farmacia" ? "1.00" : "2.50";
    inicializarMapeamentoCsv();
    executarBacktestCsvNavegador();
  }

  function parsearTextoCsv(texto) {
    const linhasRaw = texto.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n").filter(l => l.trim().length > 0);
    if (linhasRaw.length < 15) throw new Error("Arquivo CSV muito curto: informe pelo menos 15 linhas com cabeçalho.");
    const sep = (linhasRaw[0].split(";").length > linhasRaw[0].split(",").length) ? ";" : ",";
    const splitLinha = (l) => l.split(sep).map(c => c.trim().replace(/^"|"$/g, ""));
    const cab = splitLinha(linhasRaw[0]);
    const dados = linhasRaw.slice(1).map(splitLinha).filter(r => r.length >= cab.length);
    return { cab, dados };
  }

  function detectarColuna(cab, candidatos) {
    const lower = cab.map(c => c.toLowerCase());
    for (const cand of candidatos) {
      const i = lower.findIndex(c => c === cand || c.includes(cand));
      if (i >= 0) return cab[i];
    }
    return cab[0] || "";
  }

  function inicializarMapeamentoCsv() {
    document.getElementById("erro-csv").hidden = true;
    document.getElementById("config-csv-bloco").hidden = false;
    document.getElementById("selo-origem-csv").hidden = !csvEhExemplo;
    document.getElementById("status-arquivo-csv").textContent = `Arquivo carregado: ${csvNomeArquivo}`;
    document.getElementById("detalhe-arquivo-csv").textContent = `${fmtInt.format(csvLinhas.length)} linhas · ${csvCabecalho.length} colunas detectadas`;

    const opcoes = csvCabecalho.map(c => `<option value="${c}">${c}</option>`).join("");
    document.getElementById("map-col-data").innerHTML = opcoes;
    document.getElementById("map-col-unidade").innerHTML = `<option value="__unica__">(sem coluna de unidade)</option>` + opcoes;
    document.getElementById("map-col-categoria").innerHTML = opcoes;
    document.getElementById("map-col-demanda").innerHTML = opcoes;

    document.getElementById("map-col-data").value = detectarColuna(csvCabecalho, ["data", "date", "ds", "dia"]);
    const unDet = detectarColuna(csvCabecalho, ["loja", "store", "unidade", "filial", "cd"]);
    document.getElementById("map-col-unidade").value = unDet && unDet !== document.getElementById("map-col-data").value ? unDet : "__unica__";
    document.getElementById("map-col-categoria").value = detectarColuna(csvCabecalho, ["categoria", "family", "familia", "sku", "produto", "grupo"]);
    document.getElementById("map-col-demanda").value = detectarColuna(csvCabecalho, ["vendas", "sales", "demanda", "qtd", "quantidade", "y"]);
  }

  function quantilEmpirico(arr, q) {
    if (!arr.length) return 0;
    const ord = [...arr].sort((a, b) => a - b);
    const pos = Math.min(ord.length - 1, Math.max(0, q * (ord.length - 1)));
    const i = Math.floor(pos), f = pos - i;
    return i + 1 < ord.length ? ord[i] * (1 - f) + ord[i + 1] * f : ord[i];
  }

  function executarBacktestCsvNavegador() {
    const errEl = document.getElementById("erro-csv");
    errEl.hidden = true;
    try {
      const iData = csvCabecalho.indexOf(document.getElementById("map-col-data").value);
      const colUn = document.getElementById("map-col-unidade").value;
      const iUn = colUn === "__unica__" ? -1 : csvCabecalho.indexOf(colUn);
      const iCat = csvCabecalho.indexOf(document.getElementById("map-col-categoria").value);
      const iDem = csvCabecalho.indexOf(document.getElementById("map-col-demanda").value);
      const cuPadrao = Math.max(0.05, parseFloat(document.getElementById("csv-cu-padrao").value) || 4.0);
      const coPadrao = Math.max(0.05, parseFloat(document.getElementById("csv-co-padrao").value) || 1.0);
      const moeda = (document.getElementById("csv-moeda").value || "R$").trim();

      // Agrega por (unidade, categoria, data)
      const mapaSeries = new Map();
      const todasDatas = new Set();
      for (const row of csvLinhas) {
        const dtStr = (row[iData] || "").slice(0, 10);
        if (!/^\d{4}-\d{2}-\d{2}$/.test(dtStr)) continue;
        const un = iUn >= 0 ? (row[iUn] || "U1") : "U1";
        const cat = row[iCat] || "GERAL";
        const val = parseFloat(String(row[iDem] || "0").replace(",", "."));
        if (!Number.isFinite(val)) continue;
        const chave = `${un}|||${cat}`;
        if (!mapaSeries.has(chave)) mapaSeries.set(chave, new Map());
        const m = mapaSeries.get(chave);
        m.set(dtStr, (m.get(dtStr) || 0) + Math.max(0, val));
        todasDatas.add(dtStr);
      }

      const datasOrd = [...todasDatas].sort();
      if (datasOrd.length < 35) {
        throw new Error(`Foram encontradas apenas ${datasOrd.length} datas válidas (AAAA-MM-DD). Use pelo menos 35 dias de histórico.`);
      }
      const diasTeste = Math.min(21, Math.max(7, Math.floor(datasOrd.length * 0.2)));
      const dataCorte = datasOrd[datasOrd.length - diasTeste];

      const porCat = new Map();
      let totDem = 0, totRupBase = 0, totExcBase = 0, totCustoBase = 0;
      let totRupNv = 0, totExcNv = 0, totCustoNv = 0, absErrBase = 0;

      for (const [chave, serieMap] of mapaSeries.entries()) {
        const [, cat] = chave.split("|||");
        if (!csvCustosCat[cat]) csvCustosCat[cat] = { cu: cuPadrao, co: coPadrao };
        const { cu, co } = csvCustosCat[cat];
        const qOtimo = cu / (cu + co);

        const porDow = [[], [], [], [], [], [], []];
        const treinoPts = [];
        const testePts = [];
        for (const dt of datasOrd) {
          if (!serieMap.has(dt)) continue;
          const v = serieMap.get(dt);
          const dow = new Date(dt + "T00:00:00Z").getUTCDay();
          if (dt < dataCorte) {
            porDow[dow].push(v);
            treinoPts.push({ dt, dow, v });
          } else {
            testePts.push({ dt, dow, v });
          }
        }
        if (treinoPts.length < 14 || testePts.length === 0) continue;

        const mediaGeral = treinoPts.reduce((a, p) => a + p.v, 0) / treinoPts.length;
        const mediaDow = porDow.map(arr => arr.length ? arr.reduce((a, x) => a + x, 0) / arr.length : mediaGeral);
        // Residuos multiplicativos/aditivos no treino para quantil empirico sem vazamento
        const residuos = treinoPts.map(p => p.v - mediaDow[p.dow]);
        const ajusteQ = quantilEmpirico(residuos, qOtimo);

        if (!porCat.has(cat)) {
          porCat.set(cat, { cat, cu, co, qOtimo, dem: 0, custoBase: 0, custoNv: 0, rupNv: 0 });
        }
        const acc = porCat.get(cat);

        for (const p of testePts) {
          const prevBase = Math.max(0, mediaDow[p.dow]);
          const pedNv = Math.max(0, prevBase + ajusteQ);
          const rB = Math.max(0, p.v - prevBase), eB = Math.max(0, prevBase - p.v);
          const rN = Math.max(0, p.v - pedNv), eN = Math.max(0, pedNv - p.v);

          totDem += p.v;
          absErrBase += Math.abs(p.v - prevBase);
          totRupBase += rB; totExcBase += eB; totCustoBase += rB * cu + eB * co;
          totRupNv += rN; totExcNv += eN; totCustoNv += rN * cu + eN * co;

          acc.dem += p.v;
          acc.custoBase += rB * cu + eB * co;
          acc.custoNv += rN * cu + eN * co;
          acc.rupNv += rN;
        }
      }

      if (totDem <= 0) throw new Error("Nenhuma demanda positiva encontrada na janela de teste.");

      const econ = totCustoBase - totCustoNv;
      const econPct = totCustoBase > 0 ? (econ / totCustoBase) * 100 : 0;
      const atendBase = 1 - totRupBase / totDem;
      const atendNv = 1 - totRupNv / totDem;
      const wapeBase = absErrBase / totDem;

      document.getElementById("resultado-csv-bloco").hidden = false;
      document.getElementById("csv-kpis").innerHTML = `
        <div class="kpi-bloco kpi-destaque">
          <div class="kpi-rotulo">Economia estimada Newsvendor vs. baseline (${diasTeste} dias)</div>
          <div class="kpi-valor">${moeda} ${fmtMoedaNum.format(econ)} (${fmtSinalPct(econPct, 1)})</div>
          <div class="kpi-detalhe">Custo ${moeda} ${fmtMoedaNum.format(totCustoNv)} vs. ${moeda} ${fmtMoedaNum.format(totCustoBase)} no baseline</div>
        </div>
        <div class="kpi-bloco">
          <div class="kpi-rotulo">Taxa de atendimento (Newsvendor)</div>
          <div class="kpi-valor">${fmtPct(atendNv, 1)}</div>
          <div class="kpi-detalhe">Baseline sazonal: ${fmtPct(atendBase, 1)}</div>
        </div>
        <div class="kpi-bloco">
          <div class="kpi-rotulo">WAPE do baseline sazonal</div>
          <div class="kpi-valor">${fmtPct(wapeBase, 1)}</div>
          <div class="kpi-detalhe">Janela de teste a partir de ${dataCorte}</div>
        </div>
        <div class="kpi-bloco">
          <div class="kpi-rotulo">Categorias avaliadas</div>
          <div class="kpi-valor">${porCat.size}</div>
          <div class="kpi-detalhe">Demanda no período: ${fmtInt.format(totDem)} un.</div>
        </div>
      `;

      const listaCats = [...porCat.values()].sort((a, b) => (b.custoBase - b.custoNv) - (a.custoBase - a.custoNv));
      const tbody = document.querySelector("#tabela-csv-categorias tbody");
      tbody.innerHTML = listaCats.map(c => {
        const ep = c.custoBase > 0 ? ((c.custoBase - c.custoNv) / c.custoBase) * 100 : 0;
        const cls = ep >= 0 ? "val-positivo" : "val-ruptura";
        return `<tr>
          <td><strong>${c.cat}</strong></td>
          <td class="num"><input type="number" step="0.1" min="0.1" value="${c.cu}" data-cat="${c.cat}" data-tipo="cu" style="width:74px;height:28px;text-align:right;"></td>
          <td class="num"><input type="number" step="0.1" min="0.05" value="${c.co}" data-cat="${c.cat}" data-tipo="co" style="width:74px;height:28px;text-align:right;"></td>
          <td class="num">${fmtPct(c.qOtimo, 1)}</td>
          <td class="num">${fmtInt.format(c.dem)}</td>
          <td class="num">${fmtMoedaNum.format(c.custoBase)}</td>
          <td class="num">${fmtMoedaNum.format(c.custoNv)}</td>
          <td class="num ${cls}" style="font-weight:600;">${fmtSinalPct(ep, 1)}</td>
        </tr>`;
      }).join("");

      tbody.querySelectorAll("input[data-cat]").forEach(inp => {
        inp.addEventListener("change", () => {
          const cat = inp.dataset.cat;
          const val = Math.max(0.05, parseFloat(inp.value) || 0.1);
          csvCustosCat[cat][inp.dataset.tipo] = val;
          executarBacktestCsvNavegador();
        });
      });

      const slug = csvNomeArquivo.replace(/\.[^.]+$/, "").toLowerCase().replace(/[^a-z0-9]+/g, "_");
      document.getElementById("comando-cli-csv").textContent =
        `python -m previsao_reposicao rodar --entrada "${csvNomeArquivo}" --config "cenario_${slug}.json" --gerar-painel`;
    } catch (e) {
      errEl.textContent = e.message || String(e);
      errEl.hidden = false;
    }
  }

  function baixarConfigJsonCsv() {
    const slug = csvNomeArquivo.replace(/\.[^.]+$/, "").toLowerCase().replace(/[^a-z0-9]+/g, "_") || "meu_cenario";
    const moeda = (document.getElementById("csv-moeda").value || "R$").trim();
    const perfis = {};
    const mapa = {};
    for (const [cat, vals] of Object.entries(csvCustosCat)) {
      const k = "perfil_" + cat.toLowerCase().replace(/[^a-z0-9]+/g, "_");
      perfis[k] = {
        rotulo: cat,
        custo_ruptura: vals.cu,
        custo_excesso: vals.co,
        descricao: `Custos configurados no simulador web para ${cat}.`,
      };
      mapa[cat] = k;
    }
    const primeiroPerfil = Object.keys(perfis)[0] || "padrao";
    if (!Object.keys(perfis).length) {
      perfis.padrao = {
        rotulo: "Padrão",
        custo_ruptura: parseFloat(document.getElementById("csv-cu-padrao").value) || 4.0,
        custo_excesso: parseFloat(document.getElementById("csv-co-padrao").value) || 1.0,
        descricao: "Perfil padrão.",
      };
    }
    const colUn = document.getElementById("map-col-unidade").value;
    const cfg = {
      id: slug,
      titulo: `Cenário customizado — ${csvNomeArquivo}`,
      subtitulo: "Configuração exportada do simulador web para execução completa em LightGBM + SHAP + Drift.",
      moeda,
      unidade_demanda: "un.",
      fonte: csvNomeArquivo,
      nota_premissa: "Custos unitários de ruptura e excesso definidos na configuração do cenário.",
      colunas: {
        data: document.getElementById("map-col-data").value,
        unidade: colUn === "__unica__" ? document.getElementById("map-col-categoria").value : colUn,
        categoria: document.getElementById("map-col-categoria").value,
        demanda: document.getElementById("map-col-demanda").value,
      },
      perfis,
      mapa_categoria_perfil: mapa,
      perfil_padrao: primeiroPerfil,
      dias_historico_treino: 730,
    };
    const blob = new Blob([JSON.stringify(cfg, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `cenario_${slug}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function carregarArquivoCsvObjeto(file) {
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const { cab, dados } = parsearTextoCsv(String(reader.result || ""));
        csvCabecalho = cab;
        csvLinhas = dados;
        csvNomeArquivo = file.name;
        csvEhExemplo = false;
        csvCustosCat = {};
        inicializarMapeamentoCsv();
        executarBacktestCsvNavegador();
      } catch (e) {
        const err = document.getElementById("erro-csv");
        err.textContent = e.message || String(e);
        err.hidden = false;
      }
    };
    reader.readAsText(file, "utf-8");
  }

  const inputCsv = document.getElementById("input-arquivo-csv");
  const zonaUpload = document.getElementById("zona-upload");
  document.getElementById("btn-escolher-csv").addEventListener("click", () => inputCsv.click());
  inputCsv.addEventListener("change", () => { if (inputCsv.files && inputCsv.files[0]) carregarArquivoCsvObjeto(inputCsv.files[0]); });
  zonaUpload.addEventListener("dragover", (e) => { e.preventDefault(); zonaUpload.classList.add("arrastando"); });
  zonaUpload.addEventListener("dragleave", () => zonaUpload.classList.remove("arrastando"));
  zonaUpload.addEventListener("drop", (e) => {
    e.preventDefault();
    zonaUpload.classList.remove("arrastando");
    if (e.dataTransfer && e.dataTransfer.files[0]) carregarArquivoCsvObjeto(e.dataTransfer.files[0]);
  });
  document.getElementById("btn-exemplo-farmacia").addEventListener("click", () => gerarExemploCsv("farmacia"));
  document.getElementById("btn-exemplo-moda").addEventListener("click", () => gerarExemploCsv("moda"));
  document.getElementById("btn-calcular-csv").addEventListener("click", executarBacktestCsvNavegador);
  document.getElementById("btn-baixar-config-csv").addEventListener("click", baixarConfigJsonCsv);

  // Inicializacao
  montarBarraCenarios();
  carregarCenarioAtivo();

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


def gerar_painel_multi_cenario(caminhos_json: list[Path], caminho_saida: Path) -> Path:
    """Combina um ou mais arquivos JSON de cenario em um unico HTML autonomo multi-cenario."""
    cenarios = [json.loads(p.read_text(encoding="utf-8")) for p in caminhos_json]
    pacote = {"cenarios": cenarios}
    json_embutido = json.dumps(pacote, ensure_ascii=False).replace("</", "<\\/")
    html_final = HTML_TEMPLATE.replace("__JSON_DADOS__", json_embutido)
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_text(html_final, encoding="utf-8", newline="\n")
    return caminho_saida


def gerar_painel_html(caminho_json: Path, caminho_saida: Path) -> Path:
    """Compatibilidade de cenario unico: delega para `gerar_painel_multi_cenario`."""
    return gerar_painel_multi_cenario([caminho_json], caminho_saida)
