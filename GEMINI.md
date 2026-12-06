# GEMINI.md — Monitor Macro, Abertura Teórica & Regime Estatístico do Mini-Índice B3 (`WIN`)

## 1. Objetivo e Escopo do Projeto
* **Objetivo:** Construir e manter um painel web estático, público e 100% gratuito hospedado no **GitHub Pages** (`docs/index.html`) e atualizado automaticamente pelo **GitHub Actions** nos dias úteis (janela crítica `08h00–10h30 BRT` a cada 5 min e pregão corrente `10h30–17h30 BRT` a cada 15 min). O sistema consolida:
  1. **WIN Abertura Teórica:** Paridade cambial de ADRs no pré-mercado EUA (`preMarketPrice`), `EWZ`, `ES=F` com beta ajustado e carrego real calculado via Selic/BCB até o vencimento vigente do `WIN`.
  2. **Regime de Mercado Intraday:** Classificação cruzada de tendência limpa, divergência/cabo de guerra e alerta de volatilidade (`^VIX`).
  3. **Níveis Críticos de Liquidez:** Máximas e mínimas da **sessão atual (overnight 24h)** e do **dia anterior** para futuros e ativos, além de **ATR (5 e 14 dias)** para `^BVSP` e `EWZ`.
  4. **Força Relativa Setorial:** Desempenho ponderado por bloco (`Commodities`, `Bancos`, `Externo`).
  5. **Direcionalidade dos Últimos 5 Pregões:** Razão de Eficiência de Kaufman ($\text{ER}_5$), placar de dias e posição no range de 5 dias.
  6. **Estudo Estatístico Adaptativo de Sequências ($D+1$):** Contagem dinâmica da perna atual (*run-length* de 2, 3, 4 ou 5 dias consecutivos) e cálculo de probabilidade condicional histórica em 10 anos de `^BVSP` com *backoff* automático de amostra mínima.
  7. **Relógio Operacional & Calendário Econômico:** Contagem regressiva para horários críticos (`09h00`, `09h30 EUA`, `10h00 B3`, abertura dinâmica da NYSE) e eventos de alto impacto do dia (tolerante a falhas).
  8. **Auditoria de Acurácia:** Comparação automática entre a projeção registrada às `08h50–08h59 BRT` e a abertura real do índice nos últimos 5 pregões.
* **Papel do Agente (Antigravity):** Construir, testar e evoluir o repositório localmente, sem que o código em Python dependa de nenhuma chamada externa à API do Gemini ou chave secreta.
* **Fora de Escopo:** Chamadas à API do Gemini (`google-genai`), chaves de API privadas (`.env` com segredos), RTD/Profit local, execução de ordens ou sinais de compra/venda.
* **Critério de Sucesso:** Executar `python src/main.py --force` sem erros (localmente no Windows PowerShell e no Ubuntu do GitHub Actions), validar que a soma dos pesos de `config/ativos_pesos.json` é rigorosamente `1.00`, gerar `docs/index.html` responsivo e atualizar `data/snapshots.csv` e `data/estatistica_sequencias.json`.

---

## 2. Ambiente e Stack Técnica
* **Ambientes de Execução:**
  * Desenvolvimento local: Windows com PowerShell e Python 3.14.
  * Produção automatizada: GitHub Actions (`ubuntu-latest`) com Python 3.12+ e publicação automática no **GitHub Pages** a partir da pasta `docs/`.
* **Bibliotecas Permitidas (`requirements.txt`):** `yfinance`, `pandas`, `numpy`, `requests`, `beautifulsoup4`, `jinja2`, `pytest`.
* **Proibições de Stack:**
  * **PROIBIDO** incluir `google-genai`, `google-generativeai`, `openai`, `langchain` ou qualquer chamada a APIs de IA no código Python.
  * **PROIBIDO** exigir chaves de API privadas ou secrets no repositório público.
  * **PROIBIDO** usar frameworks pesados de frontend (React, Next, Vue, Streamlit) — `docs/index.html` deve ser HTML5 + CSS3 + JavaScript vanilla puro, responsivo (mobile/desktop) e com `<meta http-equiv="refresh" content="300">`.

---

## 3. Arquitetura de Pastas e Módulos

```text
monitor-macro-win/
├── .github/
│   └── workflows/
│       └── update_dashboard.yml       # Pipeline GitHub Actions (cron dias úteis + commit em docs/ e data/)
├── GEMINI.md                          # Este arquivo de arquitetura, contratos e guardrails
├── requirements.txt                   # Dependências exatas do projeto
├── config/
│   └── ativos_pesos.json              # Lista fechada de tickers, setores, beta e parâmetros estatísticos
├── data/
│   ├── snapshots.csv                  # Histórico contínuo das execuções (append-only)
│   └── estatistica_sequencias.json    # Cache diário do estudo estatístico de 10 anos do ^BVSP
├── docs/
│   └── index.html                     # Página pública servida pelo GitHub Pages
├── src/
│   ├── __init__.py
│   ├── config_loader.py               # Carrega e valida config/ativos_pesos.json (soma pesos == 1.0)
│   ├── collector.py                   # Coleta yfinance (preMarketPrice, extremos 24h, histórico 10a), BCB e calendário
│   ├── calculator.py                  # Calcula WIN teórico, carrego, ATR, ER_5, estudo Markov adaptativo e acurácia
│   ├── renderer.py                    # Renderiza docs/index.html via Jinja2 e grava CSV/JSON
│   └── main.py                        # Orquestrador principal (respeita janela BRT e flags --force)
└── tests/
    └── test_calculator.py             # Testes unitários da matemática, DU, ER_5, Markov adaptativo e regime
Regra de Responsabilidade Única: calculator.py é 100% puro e determinístico (zero requisições HTTP); collector.py isola toda comunicação externa com try/except e fallbacks; renderer.py cuida apenas da saída HTML, JSON e CSV.4. Contratos de Entrada e Saída (Schemas)4.1. Entrada: config/ativos_pesos.json (Encoding UTF-8)JSON{
  "referencia_b3": {
    "ticker_ibov": "^BVSP",
    "ticker_dolar": "USDBRL=X",
    "beta_sp500": 0.80,
    "refresh_html_segundos": 300,
    "dias_uteis_vencimento_fallback": 22
  },
  "parametros_estatisticos": {
    "anos_historico_ibov": 10,
    "amostra_minima_ocorrencias": 20,
    "max_dias_sequencia": 5,
    "limiar_atr_forte": 0.80,
    "limiar_atr_moderado": 0.25
  },
  "componentes_ibov": [
    { "id": "vale", "nome": "Vale ADR", "ticker": "VALE", "tipo": "adr", "setor": "Commodities", "peso": 0.12 },
    { "id": "petr", "nome": "Petrobras ADR", "ticker": "PBR", "tipo": "adr", "setor": "Commodities", "peso": 0.10 },
    { "id": "itub", "nome": "Itaú Unibanco ADR", "ticker": "ITUB", "tipo": "adr", "setor": "Bancos", "peso": 0.12 },
    { "id": "bbd", "nome": "Bradesco ADR", "ticker": "BBD", "tipo": "adr", "setor": "Bancos", "peso": 0.06 },
    { "id": "abev", "nome": "Ambev ADR", "ticker": "ABEV", "tipo": "adr", "setor": "Consumo", "peso": 0.03 },
    { "id": "ewz", "nome": "ETF MSCI Brazil", "ticker": "EWZ", "tipo": "etf_brl", "setor": "Externo", "peso": 0.22 },
    { "id": "sp500", "nome": "S&P 500 Futuro", "ticker": "ES=F", "tipo": "indice_global", "setor": "Externo", "peso": 0.25 },
    { "id": "stoxx50", "nome": "Euro Stoxx 50 (Europa)", "ticker": "^STOXX50E", "tipo": "indice_global", "setor": "Externo", "peso": 0.06 },
    { "id": "hsi", "nome": "Hang Seng (Ásia)", "ticker": "^HSI", "tipo": "indice_global", "setor": "Externo", "peso": 0.04 }
  ],
  "indicadores_contexto": [
    { "id": "nasdaq", "nome": "Nasdaq 100 Futuro", "ticker": "NQ=F", "setor": "Externo", "futuro_24h": true },
    { "id": "dxy", "nome": "Índice Dólar (DXY)", "ticker": "DX-Y.NYB", "setor": "Moedas", "futuro_24h": true },
    { "id": "vix", "nome": "Volatilidade VIX", "ticker": "^VIX", "setor": "Risco", "futuro_24h": false },
    { "id": "brent", "nome": "Petróleo Brent", "ticker": "BZ=F", "setor": "Commodities", "futuro_24h": true },
    { "id": "cobre", "nome": "Cobre Futuro (Metais / China)", "ticker": "HG=F", "setor": "Commodities", "futuro_24h": true },
    { "id": "minerio_proxy", "nome": "Rio Tinto (Proxy Minério)", "ticker": "RIO", "setor": "Commodities", "futuro_24h": false },
    { "id": "ouro", "nome": "Ouro Futuro (Refúgio)", "ticker": "GC=F", "setor": "Metais", "futuro_24h": true },
    { "id": "btc", "nome": "Bitcoin (Risco 24/7)", "ticker": "BTC-USD", "setor": "Cripto", "futuro_24h": true }
  ]
}
4.2. Saída Histórica: data/snapshots.csv (Encoding UTF-8, separador ,)Colunas obrigatórias na ordem exata:timestamp_brt,data_pregao,hora_brt,ibov_fechamento,ibov_abertura_real,selic_anual_pct,dias_uteis_venc,basis_pontos,usd_brl_var_pct,ibov_teorico_var_pct,win_teorico_pontos,gap_teorico_pontos,regime_mercado,er_5dias,sequencia_atualtimestamp_brt: YYYY-MM-DD HH:MM:SS (America/Sao_Paulo).ibov_abertura_real: Preenchido após 10h15 BRT quando a abertura real do ^BVSP do dia estiver disponível no yfinance (caso contrário, ""), permitindo auditar o snapshot das 08h50–08h59.4.3. Saída Visual Pública: docs/index.html (Encoding UTF-8)Página pública auto-contida (CSS embutido, tema escuro legível, aviso legal educacional no rodapé) contendo 3 zonas visuais:Zona 1 — Topo (Decisão Rápida):WIN Abertura Teórica (Pontos), Gap Teórico (Pontos e %), Carrego Calculado (Basis em pontos + Selic % + DU até vencimento) e Variação USD/BRL (%).Badge de Regime de Mercado + status de alerta VIX.Relógio Operacional & Calendário: Timestamp da última atualização (America/Sao_Paulo), contagem regressiva/status dos horários críticos (09h00 Abertura WIN/WDO, 09h30 Dados EUA, 10h00 Abertura À Vista B3, abertura dinâmica da NYSE via America/New_York) e lista dos eventos econômicos de alto impacto do dia (ou fallback elegante se indisponível).Zona 2 — Contexto Estatístico, Força Setorial & Níveis de Liquidez:Card de Direcionalidade 5D & Estudo Estatístico ($D+1$):Regime dos últimos 5 pregões (MUITO DIRECIONAL, MODERADO ou LATERAL), $\text{ER}_5$, placar de dias (ex.: 4 altas / 1 baixa), range 5D e posição do fechamento no range (%).Perna vigente detectada automaticamente (ex.: 4 dias seguidos de Alta) + probabilidades históricas em 10 anos para o pregão seguinte ($D+1$: % Queda/Correção, % Lateral, % Continuação, retorno médio e tamanho da amostra histórica usada).Cards de Força Relativa Setorial: Performance média ponderada de Commodities, Bancos e Externo.Tabela Completa de Ativos e Futuros: Preço Atual (badge PRE quando vier de preMarketPrice), Variação %, Variação BRL %, Máxima/Mínima Sessão Atual (Overnight 24h), Máxima/Mínima Dia Anterior e Impacto em Pontos no WIN.Referências B3 (^BVSP e EWZ): Máxima, Mínima, Fechamento Anterior e ATR de 5 e 14 dias (pontos e %).Zona 3 — Auditoria de Acurácia do Modelo:Tabela com os últimos 5 pregões comparando a projeção registrada na janela 08h50–08h59 BRT contra a abertura real do índice, exibindo o erro médio recente em pontos.5. Regras de Negócio e Fórmulas MatemáticasPrioridade de Preço no Pré-Mercado e Extremos 24h (collector.py):Para ADRs e ETFs (VALE, PBR, ITUB, BBD, ABEV, EWZ), se marketState == "PRE" e preMarketPrice > 0, usar preMarketPrice como preco_atual; caso contrário, usar regularMarketPrice.Capturar para todos os ativos (incluindo futuros ES=F, NQ=F, DX-Y.NYB, BZ=F, USDBRL=X): regularMarketDayHigh, regularMarketDayLow (extremos da sessão atual/overnight) e High, Low, Close do pregão diário anterior.Vencimento Dinâmico do WIN e Dias Úteis (DU):Contratos de WIN vencem na quarta-feira mais próxima do dia 15 dos meses pares (Fev, Abr, Jun, Ago, Out, Dez). Se cair em feriado nacional brasileiro, recuar para o dia útil anterior.Calcular DU (dias úteis segunda a sexta descontando feriados nacionais brasileiros) entre a data atual BRT e a data de vencimento vigente.Taxa Selic / CDI Anual (API BCB):Consultar https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json (timeout 5s). Fallback seguro: 14.75 (% a.a.).Variações, Paridade Cambial e WIN Abertura Teórica:$\Delta\%_{\text{ativo}} = \frac{\text{preco\_atual} - \text{fechamento\_anterior}}{\text{fechamento\_anterior}}$Para tipo in ["adr", "etf_brl"]: $\Delta\%_{\text{ajustada}} = (1 + \Delta\%_{\text{ativo}}) \times (1 + \Delta\%_{\text{USDBRL}}) - 1$Para tipo == "indice_global" (ES=F): $\Delta\%_{\text{ajustada}} = \Delta\%_{\text{ativo}} \times \text{beta\_sp500}$$\Delta\%_{\text{IBOV\_teorico}} = \sum_{i=1}^{n} \left( \text{peso}_i \times \Delta\%_{\text{ajustada}, i} \right)$$\text{IBOV}_{\text{teorico}} = \text{IBOV}_{\text{fechamento}} \times (1 + \Delta\%_{\text{IBOV\_teorico}})$$\text{Fator\_Carrego} = \left(1 + \frac{\text{Selic}_{\text{anual}}}{100}\right)^{\frac{\text{DU}}{252}}$$\text{WIN}_{\text{teorico}} = \text{IBOV}_{\text{teorico}} \times \text{Fator\_Carrego}$$\text{Basis\_Pontos} = \text{IBOV}_{\text{fechamento}} \times (\text{Fator\_Carrego} - 1)$$\text{Gap\_Teorico\_Pontos} = \text{WIN}_{\text{teorico}} - (\text{IBOV}_{\text{fechamento}} + \text{Basis\_Pontos})$ATR (5 e 14 dias) e Eficiência Direcional de Kaufman ($\text{ER}_5$):$\text{TR}_t = \max(\text{High}_t - \text{Low}_t,\ |\text{High}_t - \text{Close}_{t-1}|,\ |\text{Low}_t - \text{Close}_{t-1}|)$; $\text{ATR}_N = \text{média simples dos últimos } N \text{ pregões fechados}$.$\text{ER}_5 = \frac{|\text{Close}_t - \text{Close}_{t-5}|}{\sum_{k=0}^{4} |\text{Close}_{t-k} - \text{Close}_{t-k-1}|}$ (se denominador == 0, $\text{ER}_5 = 0.0$).Classificação 5D: MUITO DIRECIONAL ($\text{ER}_5 \ge 0.65$), MODERADO ($0.35 \le \text{ER}_5 < 0.65$), LATERAL ($\text{ER}_5 < 0.35$).Estudo Estatístico Adaptativo de Sequências ($D+1$) em 10 anos de ^BVSP:Classificar cada pregão fechado histórico com base na variação diária $\Delta\text{Close}_t = \text{Close}_t - \text{Close}_{t-1}$ relativa ao $\text{ATR}_{14, t-1}$ vigente naquele dia:ALTA_FORTE: $\Delta\text{Close}_t > +0.80 \times \text{ATR}_{14, t-1}$ALTA_MODERADA: $+0.25 \times \text{ATR}_{14, t-1} < \Delta\text{Close}_t \le +0.80 \times \text{ATR}_{14, t-1}$LATERAL: $|\Delta\text{Close}_t| \le 0.25 \times \text{ATR}_{14, t-1}$QUEDA_MODERADA: $-0.80 \times \text{ATR}_{14, t-1} \le \Delta\text{Close}_t < -0.25 \times \text{ATR}_{14, t-1}$QUEDA_FORTE: $\Delta\text{Close}_t < -0.80 \times \text{ATR}_{14, t-1}$Detecção Dinâmica da Perna Atual (Run-Length): Agrupar os estados em 3 macro-direções (ALTA, QUEDA, LATERAL) e contar quantos pregões consecutivos ($N$, limitado a max_dias_sequencia = 5) o índice permanece na mesma macro-direção atual.Backoff Estatístico de Amostra Mínima (amostra_minima_ocorrencias = 20):Buscar no histórico de 10 anos todas as ocorrências de $N$ dias consecutivos na macro-direção atual (e também tentar o match exato de intensidade se houver $\ge 20$ amostras).Se o número de ocorrências for < 20 e $N > 1$, recuar $N \leftarrow N - 1$ até atingir $\ge 20$ amostras, registrando explicitamente na interface qual tamanho de janela foi usado (ex.: "Perna atual: 5 dias de Alta — exibindo base estatística de 4+ dias por amostra mínima").Calcular para o dia seguinte ($D+1$) de todas as ocorrências encontradas: % Alta, % Lateral, % Queda e o retorno percentual médio de $D+1$.Cache Diário: Salvar o resultado em data/estatistica_sequencias.json vinculado à data do último pregão fechado do ^BVSP, recalculando o histórico de 10 anos apenas quando surgir um novo fechamento diário.Lista Fechada de Regime de Mercado Intraday (regime_mercado):ALERTA VOLATILIDADE (VIX): $\Delta\%_{\text{VIX}} \ge 0.08$ (+8%)TENDÊNCIA ALTA LIMPA: gap_teorico_pontos > 250, $\Delta\%_{\text{ES=F}} > 0.002$ e $\Delta\%_{\text{DXY}} < 0$TENDÊNCIA BAIXA LIMPA: gap_teorico_pontos < -250, $\Delta\%_{\text{ES=F}} < -0.002$ e $\Delta\%_{\text{DXY}} > 0$CABO DE GUERRA / DIVERGÊNCIA: $|\text{gap\_teorico\_pontos}| > 200$, mas Commodities e Bancos têm sinais opostos com diferença $> 1.0\%$NEUTRO / LATERAL: todos os demais casos.6. Validações Obrigatórias, Tolerância a Falhas e GitHub ActionsValidação de Pesos (config_loader.py): Abortar com ValueError se abs(sum(item["peso"] for item in componentes_ibov) - 1.0) >= 1e-6.Resiliência na Coleta (collector.py):Retry de 3 tentativas (backoff de 2s) por ticker no yfinance.Nunca inventar preços: se um ativo obrigatório (^BVSP, USDBRL=X ou componentes_ibov) falhar após 3 tentativas, abortar a gravação do HTML/CSV com código de saída 1 (preservando o último docs/index.html válido no GitHub Pages).O Calendário Econômico deve ser totalmente isolado em bloco try/except: se falhar ou sofrer bloqueio HTTP, retornar lista vazia [] e status "Calendário indisponível no momento" sem jamais interromper o pipeline.Validação Matemática (calculator.py): Confirmar abs(sum(item["impacto_pontos"] for item in resultados_ativos) - gap_teorico_pontos) <= 0.10.Automação GitHub Actions (.github/workflows/update_dashboard.yml):Configurar permissions: contents: write para permitir commit automático em docs/index.html, data/snapshots.csv e data/estatistica_sequencias.json.Agendar via cron em UTC (dias úteis segunda a sexta):*/5 11-13 * * 1-5 (08h00–10h55 BRT a cada 5 minutos)*/15 14-20 * * 1-5 (11h00–17h45 BRT a cada 15 minutos)Incluir workflow_dispatch: para disparo manual na aba Actions.No passo de git commit/push, verificar alterações (git diff --quiet || git commit ...) para não falhar em feriados.7. Guardrails e Proibições para o AgentePágina Pública Segura: Como o repositório e o GitHub Pages serão públicos para qualquer pessoa, é terminantemente proibido incluir dados pessoais, nomes de corretoras privadas, caminhos locais de usuário (C:\Users\...) ou qualquer credencial no código, nos commits ou no HTML.Rodapé Legal Obrigatório no HTML: Exibir discreta e claramente no rodapé de docs/index.html: "Ferramenta quantitativa de caráter exclusivamente educacional e informativo. Não constitui recomendação de compra ou venda de ativos."Testes Obrigatórios: Rodar pytest tests/test_calculator.py após criar calculator.py e validar a geração completa executando python src/main.py --force antes de finalizar.