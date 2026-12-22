# Previsão Probabilística de Demanda e Política de Reposição (Newsvendor)

**[Abrir painel interativo multi-cenário (GitHub Pages)](https://luca-neves.github.io/previsao-reposicao/)** — alterna entre dois datasets públicos reais (**Corporación Favorita** e **Walmart M5**), inclui simulador econômico com otimização Lagrangiana de teto de estoque (*Constrained Newsvendor*) e modo **"Testar seu CSV"** rodando 100% no navegador (sem enviar dados para servidor).

![Painel: pedido, venda real, falta e sobra de cada dia, com os custos ajustáveis ao lado](docs/painel.png)

Motor replicável de Ciência de Dados aplicada a estoque e abastecimento. Em vez de encerrar o pipeline em métricas de erro pontual, acopla **previsão quantílica em LightGBM** à **razão crítica de Newsvendor** para decidir quanto comprar por unidade e categoria, medindo o ganho financeiro real sobre ruptura e descarte em *rolling-origin backtesting*.

## Problema de negócio e mecanismo

Errar para menos (ruptura, venda perdida) e errar para mais (sobra, descarte ou capital parado) têm custos assimétricos que mudam radicalmente entre categorias. Pela solução clássica de *Newsvendor*, o pedido ótimo sem restrição corresponde ao quantil:

$$q^* = \frac{c_u}{c_u + c_o}$$

Quando há teto de capital ou capacidade de estoque ($\sum \text{pedido} \le K$), o simulador resolve o multiplicador de Lagrange $\lambda \ge 0$ por busca binária, deslocando o quantil ótimo para:

$$q^*(\lambda) = \frac{c_u - \lambda}{c_u + c_o}$$

cortando primeiro o estoque das categorias com menor custo marginal de ruptura e preservando as de maior impacto.

> **Premissa econômica explícita:** os datasets públicos Corporación Favorita e Walmart M5 registram demanda diária em unidades, sem preço ou margem unitária. Os custos unitários de ruptura ($c_u$) e excesso ($c_o$) em USD simbólico são parâmetros transparentes de simulação, calibrados por perfil de produto e ajustáveis em tempo real no painel e no JSON de cenário.

## Resultados medidos em dois cenários reais (3 janelas fechadas cada)

Todos os modelos usam validação temporal estrita (`data < inicio_janela`), defasagem mínima de 14 dias em toda feature derivada de demanda e conferência financeira independente em dois caminhos (DuckDB SQL × pandas, divergência `< 0,05`).

### Cenário 1 — Supermercado: Corporación Favorita (54 lojas · 33 famílias · 3,0M linhas)

- **Janelas fechadas:** `2017-06-21..07-04`, `2017-07-12..07-25`, `2017-08-02..08-15` (`74.844` previsões).
- **Acurácia consolidada:** WAPE cai de `15,34%` (baseline sazonal) para `12,58%` (LightGBM ponto) e **`11,97%`** (LightGBM quantílico P50); RMSLE cai de `0,472` para **`0,388`**.
- **Calibração empírica (demanda ativa):** `P50 = 50,4%`, `P70 = 70,1%`, `P80 = 79,8%`, `P90 = 89,3%`, `P95 = 94,6%`.

| Política | Atendimento | Custo ruptura ($) | Custo excesso ($) | Custo total ($) | Vs. baseline |
|---|---:|---:|---:|---:|---:|
| Baseline sazonal (4 sem.) | 94,1% | 6.076.893 | 3.614.114 | 9.691.007 | referência |
| LightGBM P80 fixo | 97,6% | 2.478.672 | 6.103.414 | 8.582.086 | -11,4% |
| LightGBM ponto (`log1p`) | 94,6% | 5.589.278 | 2.869.948 | 8.459.226 | -12,7% |
| **LightGBM Quantílico + Newsvendor** | **97,1%** | **3.072.855** | **4.345.618** | **7.418.473** | **-23,45%** |

Em perecíveis curtos ($q^* = 55,2\%$), aplicar P80 fixo explode o descarte (`$ 3.206.046`, 21,2% pior que o baseline), enquanto o Newsvendor reduz o custo em todos os três perfis simultaneamente (`-43,3%` em mercearia, `-12,6%` em perecíveis curtos, `-11,7%` em semiperecíveis), vencendo o baseline em 32 de 33 famílias (a exceção é `BOOKS`, demanda intermitente extrema com 55 unidades no período inteiro).

### Cenário 2 — Hipermercado e Bazar: Walmart M5 (10 lojas · 7 subcategorias · 46,8M linhas SKU agregadas em DuckDB)

Rodado pelo **mesmo motor agnóstico** (`previsao-reposicao rodar --entrada ... --config cenarios/walmart_m5.json`) sem uma linha de código específica para o dataset:

- **Agregação DuckDB:** `46.796.220` linhas de SKU/dia → `135.869` registros diários em `13,6 s`.
- **Janelas fechadas (geradas automaticamente):** `2016-03-28..04-10`, `2016-04-18..05-01`, `2016-05-09..05-22` (`2.940` previsões, treino completo em `17,9 s`).
- **Acurácia consolidada:** WAPE cai de `11,03%` (baseline) para `9,80%` (LightGBM ponto) e **`9,68%`** (P50); RMSLE cai de `0,190` para **`0,173`**.

| Política | Atendimento | Custo ruptura ($) | Custo excesso ($) | Custo total ($) | Vs. baseline |
|---|---:|---:|---:|---:|---:|
| Baseline sazonal (4 sem.) | 93,4% | 369.952 | 113.592 | 483.544 | referência |
| LightGBM ponto (`log1p`) | 93,0% | 391.540 | 66.368 | 457.908 | -5,3% |
| LightGBM P80 fixo | 97,5% | 140.784 | 199.623 | 340.407 | -29,6% |
| **LightGBM Quantílico + Newsvendor** | **96,3%** | **204.759** | **132.490** | **337.249** | **-30,25%** |

## Como replicar para outro negócio ou cenário

### Opção 1 — Direto no navegador (zero instalação, 100% local)
1. Abra o painel em [luca-neves.github.io/previsao-reposicao](https://luca-neves.github.io/previsao-reposicao/) e clique na aba **"Testar seu CSV"**.
2. Arraste seu arquivo CSV (`data`, `unidade`, `categoria`, `demanda`) ou clique em um dos exemplos prontos (*Farmácia* ou *E-commerce de Moda*).
3. Ajuste os custos $c_u$ e $c_o$ por categoria para ver a estimativa Newsvendor na hora e clique em **"Baixar `cenario.json`"** para levar a configuração pronta para a CLI.

### Opção 2 — Pipeline completo via CLI (DuckDB + LightGBM + SHAP + Drift)

Adapte [`cenarios/modelo_cenario.json`](cenarios/modelo_cenario.json) com os nomes das colunas do seu CSV/Parquet e os perfis de custo, e rode:

```bash
python -m venv .venv
.venv\Scripts\activate  # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

# Rodar a suite completa (12 testes, incluindo prova de ausencia de vazamento temporal)
pytest -v

# Reproduzir o cenario principal Corporacion Favorita do zero (download sem login Kaggle)
python -m previsao_reposicao executar

# Replicar o motor em qualquer CSV/Parquet proprio e atualizar o painel multi-cenario
python -m previsao_reposicao rodar --entrada seu_arquivo.csv --config cenarios/modelo_cenario.json --gerar-painel
```

## Arquitetura do projeto

```text
previsao-reposicao/
├── cenarios/
│   ├── walmart_m5.json          # Configuracao do cenario real Walmart M5
│   └── modelo_cenario.json      # Modelo pronto para adaptar a qualquer CSV/Parquet
├── src/previsao_reposicao/
│   ├── configuracao.py          # Fontes publicas, janelas e perfis Favorita
│   ├── contratos.py             # Contratos Pydantic v2 (qualidade, metricas e custos)
│   ├── ingestao.py              # Download direto + limpeza/Parquet em DuckDB
│   ├── features.py              # Engenharia causal Favorita (lag >= 14 dias)
│   ├── modelos.py               # Baseline sazonal, LightGBM ponto e quantilico
│   ├── reposicao.py             # Razao critica Newsvendor, interpolacao e conferencia SQL
│   ├── diagnostico.py           # SHAP TreeExplainer + monitor de drift (PSI e KS)
│   ├── cenario.py               # Motor agnostico de dominio (qualquer CSV/Parquet + JSON)
│   ├── painel.py                # Junta o modelo e os JSON num HTML de arquivo unico
│   ├── painel.html              # Modelo do painel: decisao dia a dia, custos, categorias, CSV local
│   ├── pipeline.py              # Orquestracao do cenario principal
│   └── cli.py                   # CLI (`baixar`, `preparar`, `executar`, `rodar`, `painel`)
├── testes/
│   ├── test_vazamento.py        # Perturba futuro >= T e prova 0 bit de vazamento
│   ├── test_reposicao.py        # Invariantes Newsvendor, monotonicidade e conferencia DuckDB
│   ├── test_cenario.py          # Causalidade e execucao ponta a ponta em CSV de outro dominio
│   ├── test_diagnostico.py      # Metricas, PSI e seguranca HTML
│   └── conferir_interacao_painel.py # Teste E2E de interacao (Playwright)
├── saidas/                      # Metricas, resumos e JSONs dos cenarios
└── docs/index.html              # Painel publicado no GitHub Pages
```
