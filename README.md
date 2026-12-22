# Previsão Probabilística de Demanda e Política de Reposição (Newsvendor)

**[Abrir painel interativo (GitHub Pages)](https://luca-neves.github.io/previsao-reposicao/)** — simulador econômico em tempo real, curva de calibração, drivers SHAP, drift temporal e detalhamento das 33 famílias.

Pipeline ponta a ponta de Ciência de Dados aplicada ao varejo alimentar sobre a base pública real da rede de supermercados **Corporación Favorita** (54 lojas, 33 famílias de produto, 3,0 milhões de registros diários). Em vez de encerrar a avaliação em métricas de erro pontual, o projeto acopla **previsão quantílica em LightGBM** à **razão crítica de Newsvendor** para decidir quanto comprar por loja e família, medindo o ganho financeiro real sobre ruptura e descarte em *rolling-origin backtesting*.

## Problema de negócio e mecanismo

No varejo alimentar, errar para menos (ruptura, venda perdida) e errar para mais (sobra, descarte ou capital parado) têm custos assimétricos que mudam radicalmente entre famílias:

- **Perecível curto** (`PRODUCE`, `BREAD/BAKERY`, `POULTRY`, `MEATS`, `SEAFOOD`, `PREPARED FOODS`): superestocar vira descarte rápido.
- **Semiperecível** (`DAIRY`, `DELI`, `EGGS`, `FROZEN FOODS`, `BEVERAGES`, `LIQUOR,WINE,BEER`): tolera carregamento entre ciclos com risco moderado de perda.
- **Mercearia / seco** (`GROCERY I`, `CLEANING`, `PERSONAL CARE`, `HOME CARE` e demais secos): excesso custa capital/espaço, enquanto ruptura perde margem direta.

Pela solução clássica de *Newsvendor*, o pedido ótimo corresponde ao quantil:

$$q^* = \frac{c_u}{c_u + c_o}$$

onde $c_u$ é o custo unitário de ruptura (margem perdida) e $c_o$ é o custo unitário de excesso (descarte ou carregamento).

> **Premissa econômica explícita:** a base pública Corporación Favorita informa demanda diária em unidades (`sales`), sem preço ou custo unitário. Os custos abaixo (em USD simbólico) são premissas explícitas de simulação calibradas por perecibilidade e totalmente ajustáveis no simulador interativo em [`relatorio/painel.html`](relatorio/painel.html).

| Perfil econômico | Famílias | $c_u$ (ruptura) | $c_o$ (excesso) | Quantil ótimo ($q^*$) |
|---|---:|---:|---:|---:|
| Perecível curto | 6 | $ 3,20 | $ 2,60 | **55,2%** |
| Semiperecível | 6 | $ 3,00 | $ 1,20 | **71,4%** |
| Mercearia / seco | 21 | $ 2,80 | $ 0,45 | **86,2%** |

## Resultados medidos (3 janelas fechadas de backtest)

Validação temporal estrita em três janelas de 14 dias (`2017-06-21..07-04`, `2017-07-12..07-25`, `2017-08-02..08-15`), totalizando **74.844 previsões** com treino sempre estritamente anterior à janela (`data < inicio_janela`) e defasagem mínima de 14 dias em toda feature derivada de vendas, transações ou petróleo.

### 1. Acurácia de previsão (consolidado)

| Modelo | WAPE | RMSLE | MAE (un.) | Viés |
|---|---:|---:|---:|---:|
| Baseline sazonal (média 4 sem. mesmo dia) | 15,34% | 0,472 | 71,7 | +3,51% |
| LightGBM ponto (`log1p`) | 12,58% | **0,388** | 58,8 | +1,74% |
| LightGBM quantílico (`P50`) | **11,97%** | 0,396 | **56,0** | **+0,60%** |

Calibração empírica dos quantis treinados (observações com demanda ativa): `P50 = 50,4%`, `P70 = 70,1%`, `P80 = 79,8%`, `P90 = 89,3%`, `P95 = 94,6%` (desvio inferior a 0,7 p.p. em todos os níveis; *pinball loss* médio de `20,79`).

### 2. Impacto financeiro por política de reposição

Todos os totais foram recalculados por um segundo caminho independente em SQL no DuckDB (divergência `< $ 0,05`).

| Política | Atendimento | Custo ruptura ($) | Custo excesso ($) | Custo total ($) | Vs. baseline |
|---|---:|---:|---:|---:|---:|
| Baseline sazonal (4 sem.) | 94,1% | 6.076.893 | 3.614.114 | 9.691.007 | referência |
| LightGBM P80 fixo (mesmo buffer para tudo) | 97,6% | 2.478.672 | 6.103.414 | 8.582.086 | -11,4% |
| LightGBM ponto (`log1p`) | 94,6% | 5.589.278 | 2.869.948 | 8.459.226 | -12,7% |
| **LightGBM Quantílico + Newsvendor** | **97,1%** | **3.072.855** | **4.345.618** | **7.418.473** | **-23,45%** |

Quebra por perfil (custo total em $):
- **Mercearia / seco:** `$ 3.528.060` (baseline) → `$ 2.880.116` (LightGBM ponto) → **`$ 2.000.995`** (Newsvendor, **-43,3%**).
- **Perecível curto:** `$ 2.645.909` (baseline) → `$ 3.206.046` (P80 fixo, **+21,2% pior** por descarte excessivo) → `$ 2.389.397` (LightGBM ponto) → **`$ 2.313.516`** (Newsvendor, **-12,6%**).
- **Semiperecível:** `$ 3.517.038` (baseline) → `$ 3.189.714` (LightGBM ponto) → **`$ 3.103.961`** (Newsvendor, **-11,7%**).

O ganho financeiro vem de dois efeitos somados: o modelo LightGBM reduz o erro de previsão (12,7% de economia) e a decisão probabilística calibrada por perfil quase dobra o ganho (para 23,45%, economizando `$ 1.040.753` sobre o próprio LightGBM ponto e evitando a explosão de descarte que ocorre ao aplicar um buffer fixo como P80 em perecíveis).

## Diagnóstico do modelo: qualidade, SHAP, drift e limitações

- **Qualidade de ingestão (`saidas/qualidade_ingestao.json`):** 3.000.888 linhas brutas; removidas 222.057 linhas pré-inauguração (lojas ainda fechadas antes da primeira venda real), restando 2.778.831 registros ativos; 4 datas sem expediente em toda a rede (Natais de 2013 a 2016); 525 nulos de petróleo WTI preenchidos por *forward-fill* estritamente causal (mantendo apenas `2013-01-01` nulo, sem *backfill* do futuro).
- **SHAP (`TreeExplainer`, 3.500 observações da janela 3):** principais drivers globais na escala `log1p(vendas)`: média do mesmo dia da semana em 4 semanas (`45,0%`), média móvel de 7 dias defasada 14d (`14,6%`), família do produto (`6,5%`), vendas `t-14d` (`5,6%`) e itens em promoção (`5,4%`).
- **Drift temporal (`2017-03..05` vs `2017-06..08`):** demanda (`PSI 0,0005`), promoções (`PSI 0,0152`), média móvel 28d (`PSI 0,0052`) e fluxo de clientes (`PSI 0,0353`) estáveis; petróleo WTI em alerta crítico (`PSI 8,01`, queda média de `-8,9%`), sinalizando mudança estrutural na exógena macro.
- **Limitação observada:** o Newsvendor superou o baseline em **32 de 33 famílias**. A única exceção foi `BOOKS` (55 unidades vendidas em 54 lojas ao longo de 42 dias, demanda intermitente extrema com WAPE > 220%), onde política sob encomenda ou métodos intermitentes (Croston/SBA) são mais adequados do que quantil contínuo.

## Arquitetura e organização

```text
previsao-reposicao/
├── src/previsao_reposicao/
│   ├── configuracao.py   # URLs publicas (sem login Kaggle), janelas e perfis economicos
│   ├── contratos.py      # Contratos Pydantic v2 (qualidade, metricas e soma de custos)
│   ├── ingestao.py       # Download direto + limpeza/Parquet em DuckDB + conferencia dupla
│   ├── features.py       # Engenharia causal em SQL DuckDB (defasagem minima >= 14 dias)
│   ├── modelos.py        # Baseline sazonal, LightGBM ponto e quantilico em rolling backtest
│   ├── reposicao.py      # Razao critica Newsvendor, interpolacao monotona e conferencia SQL
│   ├── diagnostico.py    # SHAP TreeExplainer + monitor de drift (PSI e teste KS)
│   ├── painel.py         # Gerador de relatorio/painel.html autonomo com simulador interativo
│   ├── pipeline.py       # Orquestracao completa
│   └── cli.py            # CLI `python -m previsao_reposicao`
├── testes/
│   ├── test_vazamento.py           # Perturba vendas/petroleo/transacoes >= T e prova 0 bit de vazamento
│   ├── test_reposicao.py           # Invariantes Newsvendor, monotonicidade e conferencia DuckDB
│   ├── test_diagnostico.py         # Metricas, PSI e seguranca HTML
│   └── conferir_interacao_painel.py # Teste E2E de interacao do painel no Chrome (Playwright)
├── saidas/               # Metricas CSV/JSON e resumo por familia
└── relatorio/painel.html # Painel interativo autonomo (abre sem servidor ou via GitHub Pages)
```

## Como reproduzir do zero

Não exige conta no Kaggle nem chave de API: os 5 arquivos originais do Corporación Favorita são baixados automaticamente de espelho público no HuggingFace (`t4tiana/store-sales-time-series-forecasting`).

```bash
python -m venv .venv
.venv\Scripts\activate  # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

# Rodar suite de testes (inclui prova de ausencia de vazamento temporal)
pytest -v

# Baixar dados (~123 MB), preparar Parquet em DuckDB, treinar 3 janelas e gerar o painel (~2,5 min)
python -m previsao_reposicao executar
```

Depois de executar, abra `relatorio/painel.html` diretamente no navegador para explorar o simulador econômico, a calibração dos quantis, os drivers SHAP, o monitor de drift e a tabela ordenável das 33 famílias.
