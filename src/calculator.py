"""Motor matemático 100% puro e determinístico do Monitor Macro WIN."""

from __future__ import annotations

from datetime import date, datetime, time as dt_time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np
import pandas as pd

WIN_MONTH_CODES = {
    2: "G",
    4: "J",
    6: "M",
    8: "Q",
    10: "V",
    12: "Z",
}

MACRO_LABELS = {
    "ALTA_FORTE": "ALTA",
    "ALTA_MODERADA": "ALTA",
    "LATERAL": "LATERAL",
    "QUEDA_MODERADA": "QUEDA",
    "QUEDA_FORTE": "QUEDA",
}

MACRO_DISPLAY_PT = {
    "ALTA": "Alta",
    "QUEDA": "Queda",
    "LATERAL": "Lateral",
}


def _get_tz(name: str, fallback_offset_hours: int) -> timezone | ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=fallback_offset_hours))


def _easter_sunday(year: int) -> date:
    """Calcula a data da Páscoa (algoritmo gregoriano anônimo)."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def brazilian_national_holidays(year: int) -> set[date]:
    """Retorna o conjunto de feriados nacionais brasileiros (calendário B3)."""
    easter = _easter_sunday(year)
    fixed = {
        date(year, 1, 1),   # Confraternização Universal
        date(year, 4, 21),  # Tiradentes
        date(year, 5, 1),   # Dia do Trabalho
        date(year, 9, 7),   # Independência do Brasil
        date(year, 10, 12), # Nossa Senhora Aparecida
        date(year, 11, 2),  # Finados
        date(year, 11, 15), # Proclamação da República
        date(year, 11, 20), # Dia da Consciência Negra
        date(year, 12, 25), # Natal
    }
    movable = {
        easter - timedelta(days=48),  # Segunda de Carnaval
        easter - timedelta(days=47),  # Terça de Carnaval
        easter - timedelta(days=2),   # Sexta-Feira Santa
        easter + timedelta(days=60),  # Corpus Christi
    }
    return fixed | movable


def is_brazilian_business_day(d: date) -> bool:
    """Retorna True se a data for dia útil nacional no Brasil (seg-sex sem feriado)."""
    if d.weekday() >= 5:
        return False
    return d not in brazilian_national_holidays(d.year)


def _win_expiry_for_month(year: int, month: int) -> date:
    """Calcula a quarta-feira mais próxima do dia 15 do mês par, recuando se feriado."""
    ref15 = date(year, month, 15)
    diff = (2 - ref15.weekday()) % 7
    if diff > 3:
        diff -= 7
    candidate = ref15 + timedelta(days=diff)
    while not is_brazilian_business_day(candidate):
        candidate -= timedelta(days=1)
    return candidate


def calculate_win_expiry_and_du(
    ref_date: date,
    fallback_du: int = 22,
) -> dict[str, Any]:
    """Determina o contrato WIN vigente, data de vencimento e dias úteis (DU)."""
    even_months = (2, 4, 6, 8, 10, 12)
    expiry_date: date | None = None
    contract_month: int | None = None
    contract_year: int | None = None

    for yr in (ref_date.year, ref_date.year + 1):
        for mo in even_months:
            cand = _win_expiry_for_month(yr, mo)
            if cand >= ref_date:
                expiry_date = cand
                contract_month = mo
                contract_year = yr
                break
        if expiry_date is not None:
            break

    if expiry_date is None or contract_month is None or contract_year is None:
        return {
            "contrato": "WIN",
            "data_vencimento": None,
            "dias_uteis": fallback_du,
        }

    du = 0
    cursor = ref_date + timedelta(days=1)
    while cursor <= expiry_date:
        if is_brazilian_business_day(cursor):
            du += 1
        cursor += timedelta(days=1)

    contrato = f"WIN{WIN_MONTH_CODES[contract_month]}{str(contract_year)[-2:]}"
    return {
        "contrato": contrato,
        "data_vencimento": expiry_date.isoformat(),
        "dias_uteis": du,
    }


def calculate_pct_change(current_price: float, prev_close: float) -> float:
    """Retorna variação decimal: (preco_atual - fechamento_anterior) / fechamento_anterior."""
    if prev_close <= 0:
        raise ValueError(f"Fechamento anterior deve ser > 0, recebido {prev_close}.")
    return (current_price - prev_close) / prev_close


def calculate_theoretical_win(
    config: dict[str, Any],
    ibov_fechamento: float,
    usd_brl_atual: float,
    usd_brl_fechamento: float,
    componentes_quotes: dict[str, dict[str, Any]],
    selic_anual_pct: float,
    dias_uteis_venc: int,
) -> dict[str, Any]:
    """Calcula paridade cambial, IBOV teórico, carrego, WIN teórico e impacto por ativo."""
    if ibov_fechamento <= 0:
        raise ValueError("ibov_fechamento deve ser positivo.")

    beta_sp500 = float(config["referencia_b3"]["beta_sp500"])
    usd_var = calculate_pct_change(usd_brl_atual, usd_brl_fechamento)

    fator_carrego = (1.0 + selic_anual_pct / 100.0) ** (dias_uteis_venc / 252.0)
    basis_pontos = ibov_fechamento * (fator_carrego - 1.0)

    resultados_ativos: list[dict[str, Any]] = []
    ibov_teorico_var = 0.0

    for comp in config["componentes_ibov"]:
        cid = comp["id"]
        if cid not in componentes_quotes:
            raise KeyError(f"Cotação ausente para componente obrigatório '{cid}'.")

        quote = componentes_quotes[cid]
        preco_atual = float(quote["preco_atual"])
        fech_ant = float(quote["fechamento_anterior"])
        peso = float(comp["peso"])
        tipo = comp["tipo"]

        var_ativo = calculate_pct_change(preco_atual, fech_ant)

        if tipo in ("adr", "etf_brl"):
            var_ajustada = (1.0 + var_ativo) * (1.0 + usd_var) - 1.0
        elif tipo == "indice_global":
            var_ajustada = var_ativo * beta_sp500
        else:
            raise ValueError(f"Tipo de componente não suportado: '{tipo}'.")

        contribuicao_var = peso * var_ajustada
        ibov_teorico_var += contribuicao_var
        impacto_pontos = ibov_fechamento * fator_carrego * contribuicao_var

        resultados_ativos.append(
            {
                "id": cid,
                "nome": comp["nome"],
                "ticker": comp["ticker"],
                "tipo": tipo,
                "setor": comp["setor"],
                "peso": peso,
                "fonte_preco": quote.get("fonte_preco", "REGULAR"),
                "preco_atual": preco_atual,
                "fechamento_anterior": fech_ant,
                "var_pct": var_ativo * 100.0,
                "var_ajustada_pct": var_ajustada * 100.0,
                "var_decimal": var_ativo,
                "var_ajustada_decimal": var_ajustada,
                "impacto_pontos": impacto_pontos,
                "sessao_atual_max": quote.get("sessao_atual_max"),
                "sessao_atual_min": quote.get("sessao_atual_min"),
                "dia_anterior_max": quote.get("dia_anterior_max"),
                "dia_anterior_min": quote.get("dia_anterior_min"),
                "dia_anterior_close": quote.get("dia_anterior_close"),
            }
        )

    ibov_teorico = ibov_fechamento * (1.0 + ibov_teorico_var)
    win_teorico = ibov_teorico * fator_carrego
    gap_teorico_pontos = win_teorico - (ibov_fechamento + basis_pontos)
    win_referencia = ibov_fechamento + basis_pontos
    gap_teorico_pct = (
        (gap_teorico_pontos / win_referencia) * 100.0 if win_referencia > 0 else 0.0
    )

    # Validação matemática obrigatória (GEMINI.md Seção 6)
    soma_impactos = sum(item["impacto_pontos"] for item in resultados_ativos)
    if abs(soma_impactos - gap_teorico_pontos) > 0.10:
        raise ValueError(
            f"Inconsistência matemática na soma de impactos: "
            f"soma={soma_impactos:.4f} vs gap={gap_teorico_pontos:.4f}"
        )

    return {
        "usd_brl_atual": usd_brl_atual,
        "usd_brl_fechamento": usd_brl_fechamento,
        "usd_brl_var_decimal": usd_var,
        "usd_brl_var_pct": usd_var * 100.0,
        "ibov_fechamento": ibov_fechamento,
        "ibov_teorico_var_decimal": ibov_teorico_var,
        "ibov_teorico_var_pct": ibov_teorico_var * 100.0,
        "ibov_teorico_pontos": ibov_teorico,
        "fator_carrego": fator_carrego,
        "basis_pontos": basis_pontos,
        "win_referencia_pontos": win_referencia,
        "win_teorico_pontos": win_teorico,
        "gap_teorico_pontos": gap_teorico_pontos,
        "gap_teorico_pct": gap_teorico_pct,
        "resultados_ativos": resultados_ativos,
    }


def calculate_sector_strength(
    resultados_ativos: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Calcula a performance média ponderada por bloco setorial."""
    setores_alvo = ("Commodities", "Bancos", "Externo")
    resumo: dict[str, dict[str, Any]] = {}

    for setor in setores_alvo:
        itens = [a for a in resultados_ativos if a["setor"] == setor]
        peso_total = sum(a["peso"] for a in itens)
        if peso_total > 0:
            var_pond_dec = (
                sum(a["peso"] * a["var_ajustada_decimal"] for a in itens) / peso_total
            )
            impacto_pts = sum(a["impacto_pontos"] for a in itens)
        else:
            var_pond_dec = 0.0
            impacto_pts = 0.0

        resumo[setor] = {
            "setor": setor,
            "peso_total_pct": peso_total * 100.0,
            "var_ponderada_decimal": var_pond_dec,
            "var_ponderada_pct": var_pond_dec * 100.0,
            "impacto_pontos": impacto_pts,
            "ativos": [a["ticker"] for a in itens],
        }

    return resumo


def classify_market_regime(
    gap_teorico_pontos: float,
    es_var_decimal: float | None,
    dxy_var_decimal: float | None,
    vix_var_decimal: float | None,
    commodities_var_decimal: float,
    bancos_var_decimal: float,
) -> dict[str, Any]:
    """Classifica o regime intraday conforme lista fechada da Seção 5."""
    alerta_vix = vix_var_decimal is not None and vix_var_decimal >= 0.08

    if alerta_vix:
        regime = "ALERTA VOLATILIDADE (VIX)"
        cor = "danger"
        motivo = f"VIX em alta de {vix_var_decimal * 100:+.2f}% (>= +8.00%)."
    elif (
        gap_teorico_pontos > 250
        and es_var_decimal is not None
        and es_var_decimal > 0.002
        and dxy_var_decimal is not None
        and dxy_var_decimal < 0
    ):
        regime = "TENDÊNCIA ALTA LIMPA"
        cor = "bull"
        motivo = "Gap > +250 pts alinhado com S&P 500 > +0.20% e DXY negativo."
    elif (
        gap_teorico_pontos < -250
        and es_var_decimal is not None
        and es_var_decimal < -0.002
        and dxy_var_decimal is not None
        and dxy_var_decimal > 0
    ):
        regime = "TENDÊNCIA BAIXA LIMPA"
        cor = "bear"
        motivo = "Gap < -250 pts alinhado com S&P 500 < -0.20% e DXY positivo."
    elif (
        abs(gap_teorico_pontos) > 200
        and (commodities_var_decimal * bancos_var_decimal < 0)
        and abs(commodities_var_decimal - bancos_var_decimal) > 0.01
    ):
        regime = "CABO DE GUERRA / DIVERGÊNCIA"
        cor = "warn"
        motivo = (
            "Gap > 200 pts com divergência > 1.0% entre Commodities e Bancos."
        )
    else:
        regime = "NEUTRO / LATERAL"
        cor = "neutral"
        motivo = "Sem alinhamento direcional extremo ou divergência setorial aguda."

    return {
        "regime_mercado": regime,
        "cor": cor,
        "alerta_vix": alerta_vix,
        "motivo": motivo,
    }


def calculate_true_range_series(df: pd.DataFrame) -> pd.Series:
    """Calcula a série de True Range (TR) sobre pregões fechados OHLC."""
    if df.empty or len(df) < 2:
        return pd.Series(dtype=float)

    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    prev_close = df["Close"].astype(float).shift(1)

    tr = pd.concat(
        [
            (high - low),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.iloc[1:]


def classify_opening_expectation(
    gap_teorico_pontos: float,
    gap_teorico_pct: float,
    atr_14_ibov: float | None = None,
    backtest_estatico: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Sintetiza direção, intensidade e convicção histórica da abertura teórica."""
    abs_pct = abs(gap_teorico_pct)

    if abs_pct < 0.05:
        direcao = "ESTÁVEL"
    elif gap_teorico_pct > 0:
        direcao = "ALTA"
    else:
        direcao = "QUEDA"

    if abs_pct < 0.25:
        intensidade = "FRACA (RUÍDO)"
        nivel = 1
        faixa_idx = 0
        faixa_texto = "< 0,25%"
        cor = "neutral"
        if direcao == "ESTÁVEL":
            rotulo = "ABERTURA ESTÁVEL / SEM VIÉS"
        elif direcao == "ALTA":
            rotulo = "LEVE VIÉS DE ALTA"
        else:
            rotulo = "LEVE VIÉS DE QUEDA"
        interpretacao = "Movimento dentro da faixa de ruído; baixa convicção direcional isolada."
    elif abs_pct < 0.50:
        intensidade = "MODERADA"
        nivel = 2
        faixa_idx = 1
        faixa_texto = "0,25% – 0,50%"
        cor = "bull" if direcao == "ALTA" else "bear"
        rotulo = "VIÉS DE ALTA MODERADA" if direcao == "ALTA" else "VIÉS DE QUEDA MODERADA"
        interpretacao = "Deslocamento moderado; acompanhar confirmação de DXY e setores."
    elif abs_pct < 1.00:
        intensidade = "FORTE"
        nivel = 3
        faixa_idx = 2
        faixa_texto = "0,50% – 1,00%"
        cor = "bull" if direcao == "ALTA" else "bear"
        rotulo = "VIÉS DE ALTA FORTE" if direcao == "ALTA" else "VIÉS DE QUEDA FORTE"
        interpretacao = "Sinal externo relevante acima de 0,50%."
    else:
        intensidade = "EXTREMA"
        nivel = 4
        faixa_idx = 3
        faixa_texto = "≥ 1,00%"
        cor = "bull" if direcao == "ALTA" else "bear"
        rotulo = "VIÉS DE ALTA MUITO FORTE" if direcao == "ALTA" else "VIÉS DE QUEDA MUITO FORTE"
        interpretacao = "Choque externo expressivo (≥ 1,00%); maior taxa histórica de acerto direcional."

    gap_pct_atr14 = (
        round(abs(gap_teorico_pontos) / atr_14_ibov * 100.0, 1)
        if (atr_14_ibov is not None and atr_14_ibov > 0)
        else None
    )

    acerto_faixa_pct: float | None = None
    amostra_faixa: int | None = None
    if backtest_estatico and isinstance(backtest_estatico.get("por_faixa_gap"), list):
        faixas = backtest_estatico["por_faixa_gap"]
        if 0 <= faixa_idx < len(faixas):
            acerto_faixa_pct = faixas[faixa_idx].get("acerto_direcional_pct")
            amostra_faixa = faixas[faixa_idx].get("amostra")

    return {
        "direcao": direcao,
        "intensidade": intensidade,
        "nivel": nivel,
        "rotulo": rotulo,
        "cor": cor,
        "faixa_texto": faixa_texto,
        "interpretacao": interpretacao,
        "gap_pct_atr14": gap_pct_atr14,
        "acerto_historico_faixa_pct": acerto_faixa_pct,
        "amostra_faixa": amostra_faixa,
    }


def classify_flow_confluence(
    gap_teorico_pct: float,
    b3_oficial: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Cruza Gap Teórico + Fluxo Players B3 + Δ Contratos em Aberto + Curva DI1."""
    if not b3_oficial:
        return None

    participantes = b3_oficial.get("participantes") or []
    estrangeiro_mi = 0.0
    institucional_mi = 0.0
    pf_mi = 0.0
    for p in participantes:
        nome = str(p.get("participante") or "").lower()
        saldo = float(p.get("saldo_mi") or 0.0)
        if "estrangeiro" in nome:
            estrangeiro_mi = saldo
        elif "institucionais" in nome:
            institucional_mi = saldo
        elif "individuais" in nome:
            pf_mi = saldo

    # Curva DI1 (usa vértice Médio se existir, senão média dos vértices)
    di_list = b3_oficial.get("di_futuros") or []
    di_medio = next((d for d in di_list if d.get("prazo") == "Médio"), None)
    if di_medio is not None and di_medio.get("oscilacao_pct") is not None:
        di_osc_pct = float(di_medio["oscilacao_pct"])
        di_label = f"{di_medio['contrato']} {di_osc_pct:+.2f}%"
    elif di_list:
        valid_oscs = [
            float(d["oscilacao_pct"])
            for d in di_list
            if d.get("oscilacao_pct") is not None
        ]
        di_osc_pct = float(np.mean(valid_oscs)) if valid_oscs else 0.0
        di_label = f"DI1 média {di_osc_pct:+.2f}%"
    else:
        di_osc_pct = 0.0
        di_label = "DI1 n/d"

    # Leitura Preço × Open Interest em Índice Futuro (IND+WIN)
    triade = b3_oficial.get("triade_aberto") or []
    idx_oi = next((t for t in triade if t.get("id") == "indice"), None)
    if idx_oi is None and triade:
        idx_oi = triade[0]

    oi_delta_pct: float | None = (
        float(idx_oi["delta_pct"])
        if (idx_oi and idx_oi.get("delta_pct") is not None)
        else None
    )
    win_of = b3_oficial.get("win_oficial") or {}
    win_osc_d1 = (
        float(win_of["oscilacao_pct"])
        if win_of.get("oscilacao_pct") is not None
        else None
    )

    leitura_oi = "Variação de contratos em aberto indisponível"
    oi_subiu = oi_delta_pct is not None and oi_delta_pct > 0.0
    if oi_delta_pct is not None and win_osc_d1 is not None:
        if win_osc_d1 >= 0 and oi_delta_pct > 0:
            leitura_oi = f"Alta + OI {oi_delta_pct:+.2f}%: entrada de novas compras"
        elif win_osc_d1 >= 0 and oi_delta_pct <= 0:
            leitura_oi = f"Alta + OI {oi_delta_pct:+.2f}%: cobertura de vendidos (fôlego curto)"
        elif win_osc_d1 < 0 and oi_delta_pct > 0:
            leitura_oi = f"Queda + OI {oi_delta_pct:+.2f}%: entrada de novas vendas"
        else:
            leitura_oi = f"Queda + OI {oi_delta_pct:+.2f}%: realização / desmonte de comprados"

    # Classificação nos 6 cenários de microestrutura (em ordem de prioridade)
    if (
        (estrangeiro_mi <= -500.0 or (estrangeiro_mi + institucional_mi) <= -800.0)
        and oi_subiu
        and gap_teorico_pct >= 0.50
    ):
        cenario = "RISCO DE SHORT SQUEEZE"
        cor = "warn"
        nota = (
            "Fluxo institucional/estrangeiro vendeu forte em D-1 com aumento de contratos em aberto, "
            "mas o externo aponta gap de alta forte hoje — vendidos no contrapé podem acelerar recompras na abertura."
        )
    elif estrangeiro_mi >= 500.0 and oi_subiu and gap_teorico_pct <= -0.50:
        cenario = "RISCO DE LONG SQUEEZE"
        cor = "warn"
        nota = (
            "Estrangeiros montaram compras relevantes em D-1 com aumento de contratos em aberto, "
            "mas o externo abre em queda forte hoje — risco de desmonte rápido de comprados ou defesa agressiva na mínima anterior."
        )
    elif estrangeiro_mi >= 500.0 and di_osc_pct <= 0.15 and gap_teorico_pct >= 0.25:
        cenario = "CONFLUÊNCIA COMPRADORA"
        cor = "bull"
        nota = (
            "Entrada de capital estrangeiro em D-1, curva de juros (DI1) controlada e externo positivo hoje — "
            "alinhamento favorável à sustentação compradora após a abertura."
        )
    elif estrangeiro_mi <= -500.0 and di_osc_pct >= 0.10 and gap_teorico_pct <= -0.25:
        cenario = "CONFLUÊNCIA VENDEDORA"
        cor = "bear"
        nota = (
            "Saída estrangeira em D-1 combinada com abertura na curva de juros (DI1) e externo negativo hoje — "
            "ambiente de pressão vendedora persistente e risco de perda de mínimas."
        )
    elif estrangeiro_mi <= -1000.0 and pf_mi >= 500.0 and di_osc_pct > 0.0:
        cenario = "DISTRIBUIÇÃO INSTITUCIONAL / PESO EM REPIQUES"
        cor = "bear"
        nota = (
            "Forte saída estrangeira absorvida por Pessoa Física em D-1 com juros (DI1) pressionados — "
            "tende a gerar resistência em repiques enquanto a curva de juros ou o externo não virarem."
        )
    else:
        cenario = "FLUXO NEUTRO / SEM CONFLUÊNCIA DOMINANTE"
        cor = "neutral"
        nota = (
            "Fluxo de participantes e juros de D-1 sem alinhamento extremo com o gap de hoje — "
            "prevalece a leitura direta do Gap Teórico e do Regime Intraday."
        )

    def _fmt_brl_mi(val_mi: float) -> str:
        if abs(val_mi) >= 1000.0:
            return f"{val_mi / 1000.0:+.2f} bi".replace(".", ",")
        return f"{val_mi:+.0f} mi"

    fatores = [
        f"Estrangeiro: R$ {_fmt_brl_mi(estrangeiro_mi)}",
        f"PF: R$ {_fmt_brl_mi(pf_mi)}",
        di_label.replace(".", ","),
    ]
    if oi_delta_pct is not None:
        fatores.append(f"Δ OI Índice: {oi_delta_pct:+.2f}%".replace(".", ","))

    return {
        "cenario": cenario,
        "cor": cor,
        "nota_explicativa": nota,
        "leitura_oi": leitura_oi,
        "fatores": fatores,
        "data_referencia": b3_oficial.get("data_referencia"),
    }


def calculate_atr_metrics(df_closed: pd.DataFrame) -> dict[str, float | None]:
    """Calcula ATR(5) e ATR(14) em pontos e % sobre os últimos pregões fechados."""
    if df_closed.empty or len(df_closed) < 2:
        return {
            "ultimo_fechamento": None,
            "ultima_maxima": None,
            "ultima_minima": None,
            "atr_5": None,
            "atr_5_pct": None,
            "atr_14": None,
            "atr_14_pct": None,
        }

    tr = calculate_true_range_series(df_closed)
    last_close = float(df_closed["Close"].iloc[-1])
    last_high = float(df_closed["High"].iloc[-1])
    last_low = float(df_closed["Low"].iloc[-1])

    atr_5 = float(tr.tail(5).mean()) if len(tr) >= 5 else None
    atr_14 = float(tr.tail(14).mean()) if len(tr) >= 14 else None

    return {
        "ultimo_fechamento": last_close,
        "ultima_maxima": last_high,
        "ultima_minima": last_low,
        "atr_5": atr_5,
        "atr_5_pct": (atr_5 / last_close * 100.0) if (atr_5 is not None and last_close > 0) else None,
        "atr_14": atr_14,
        "atr_14_pct": (atr_14 / last_close * 100.0) if (atr_14 is not None and last_close > 0) else None,
    }


def calculate_kaufman_er5(df_closed: pd.DataFrame) -> dict[str, Any]:
    """Calcula ER_5 de Kaufman, placar de dias e posição no range dos últimos 5 pregões."""
    if df_closed.empty or len(df_closed) < 6:
        raise ValueError("São necessários ao menos 6 pregões fechados para ER_5.")

    closes_6 = df_closed["Close"].astype(float).tail(6).to_numpy()
    last_5 = df_closed.tail(5)

    net_move = abs(closes_6[-1] - closes_6[0])
    daily_diffs = np.diff(closes_6)
    sum_abs_moves = float(np.sum(np.abs(daily_diffs)))

    er_5 = 0.0 if sum_abs_moves == 0.0 else float(net_move / sum_abs_moves)

    if er_5 >= 0.65:
        regime_5d = "MUITO DIRECIONAL"
    elif er_5 >= 0.35:
        regime_5d = "MODERADO"
    else:
        regime_5d = "LATERAL"

    dias_alta = int(np.sum(daily_diffs > 0))
    dias_baixa = int(np.sum(daily_diffs < 0))
    dias_estaveis = int(np.sum(daily_diffs == 0))

    max_5d = float(last_5["High"].astype(float).max())
    min_5d = float(last_5["Low"].astype(float).min())
    range_5d = max_5d - min_5d
    fechamento_atual = float(closes_6[-1])
    pos_range_pct = (
        ((fechamento_atual - min_5d) / range_5d) * 100.0 if range_5d > 0 else 50.0
    )
    retorno_5d_pct = (
        ((closes_6[-1] - closes_6[0]) / closes_6[0]) * 100.0 if closes_6[0] > 0 else 0.0
    )

    return {
        "er_5": er_5,
        "regime_5d": regime_5d,
        "dias_alta": dias_alta,
        "dias_baixa": dias_baixa,
        "dias_estaveis": dias_estaveis,
        "placar_texto": f"{dias_alta} altas / {dias_baixa} baixas"
        + (f" / {dias_estaveis} estáveis" if dias_estaveis > 0 else ""),
        "max_5d": max_5d,
        "min_5d": min_5d,
        "range_5d_pontos": range_5d,
        "posicao_no_range_pct": pos_range_pct,
        "retorno_5d_pct": retorno_5d_pct,
    }


def _classify_day_state(
    delta_close: float,
    atr_14_prev: float,
    limiar_forte: float,
    limiar_moderado: float,
) -> str:
    """Classifica um pregão fechado em 5 estados relativos ao ATR_14 anterior."""
    if atr_14_prev <= 0:
        return "LATERAL"
    ratio = delta_close / atr_14_prev
    if ratio > limiar_forte:
        return "ALTA_FORTE"
    if ratio > limiar_moderado:
        return "ALTA_MODERADA"
    if abs(ratio) <= limiar_moderado:
        return "LATERAL"
    if ratio >= -limiar_forte:
        return "QUEDA_MODERADA"
    return "QUEDA_FORTE"


def _aggregate_d1_stats(
    indices: list[int],
    macros: list[str],
    retornos_pct: list[float],
) -> dict[str, Any]:
    """Agrega probabilidades de D+1 e retorno médio para índices casados."""
    n_obs = len(indices)
    if n_obs == 0:
        return {
            "amostra_ocorrencias": 0,
            "prob_alta_pct": 0.0,
            "prob_lateral_pct": 0.0,
            "prob_queda_pct": 0.0,
            "retorno_medio_d1_pct": 0.0,
        }

    d1_macros = [macros[idx + 1] for idx in indices]
    d1_rets = [retornos_pct[idx + 1] for idx in indices]

    return {
        "amostra_ocorrencias": n_obs,
        "prob_alta_pct": round(d1_macros.count("ALTA") / n_obs * 100.0, 2),
        "prob_lateral_pct": round(d1_macros.count("LATERAL") / n_obs * 100.0, 2),
        "prob_queda_pct": round(d1_macros.count("QUEDA") / n_obs * 100.0, 2),
        "retorno_medio_d1_pct": round(float(np.mean(d1_rets)), 4),
    }


def calculate_adaptive_sequence_study(
    df_closed_long: pd.DataFrame,
    parametros_estatisticos: dict[str, Any],
) -> dict[str, Any]:
    """Executa o estudo estatístico adaptativo de sequências (D+1) com backoff."""
    if df_closed_long.empty or len(df_closed_long) < 20:
        raise ValueError("Histórico insuficiente para estudo estatístico de sequências.")

    amostra_minima = int(parametros_estatisticos["amostra_minima_ocorrencias"])
    max_dias = int(parametros_estatisticos["max_dias_sequencia"])
    limiar_forte = float(parametros_estatisticos["limiar_atr_forte"])
    limiar_moderado = float(parametros_estatisticos["limiar_atr_moderado"])

    df = df_closed_long.copy()
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    close = df["Close"].astype(float)
    prev_close = close.shift(1)

    tr = pd.concat(
        [
            (high - low),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    # ATR_14 vigente antes da barra t (sem look-ahead)
    atr_14_prev = tr.rolling(window=14, min_periods=14).mean().shift(1)
    delta_close = close - prev_close
    ret_pct = ((close / prev_close) - 1.0) * 100.0

    states: list[str] = []
    macros: list[str] = []
    retornos_pct: list[float] = []
    datas_validas: list[str] = []

    for idx in range(len(df)):
        atr_val = atr_14_prev.iloc[idx]
        d_close = delta_close.iloc[idx]
        r_pct = ret_pct.iloc[idx]
        if pd.isna(atr_val) or pd.isna(d_close) or pd.isna(r_pct):
            continue
        state = _classify_day_state(
            float(d_close), float(atr_val), limiar_forte, limiar_moderado
        )
        states.append(state)
        macros.append(MACRO_LABELS[state])
        retornos_pct.append(float(r_pct))
        datas_validas.append(df.index[idx].date().isoformat())

    if len(states) < 2:
        raise ValueError("Poucos pregões classificados após aquecimento do ATR_14.")

    # Contagem dinâmica da perna atual (run-length)
    macro_atual = macros[-1]
    run_length_real = 0
    for m in reversed(macros):
        if m == macro_atual:
            run_length_real += 1
        else:
            break

    n_alvo = min(run_length_real, max_dias)
    perna_estados_exatos = states[-n_alvo:]

    # Busca com backoff de amostra mínima na macro-direção
    n_usado = n_alvo
    matched_indices: list[int] = []
    while n_usado >= 1:
        candidatos: list[int] = []
        # Último índice elegível é len(macros) - 2 para que idx + 1 exista
        for idx in range(n_usado - 1, len(macros) - 1):
            window = macros[idx - n_usado + 1 : idx + 1]
            if all(m == macro_atual for m in window):
                candidatos.append(idx)
        matched_indices = candidatos
        if len(matched_indices) >= amostra_minima or n_usado == 1:
            break
        n_usado -= 1

    stats_macro = _aggregate_d1_stats(matched_indices, macros, retornos_pct)

    # Tenta também o match exato de intensidade para n_alvo se >= amostra_minima
    exact_indices: list[int] = []
    for idx in range(n_alvo - 1, len(states) - 1):
        if states[idx - n_alvo + 1 : idx + 1] == perna_estados_exatos:
            exact_indices.append(idx)

    match_exato: dict[str, Any] | None = None
    if len(exact_indices) >= amostra_minima:
        match_exato = {
            "estados": perna_estados_exatos,
            **_aggregate_d1_stats(exact_indices, macros, retornos_pct),
        }

    backoff_aplicado = n_usado < n_alvo
    macro_pt = MACRO_DISPLAY_PT[macro_atual]
    dia_label = "dia" if run_length_real == 1 else "dias"
    if backoff_aplicado:
        descricao_janela = (
            f"Perna atual: {run_length_real} {dia_label} de {macro_pt} — "
            f"exibindo base estatística de {n_usado}+ dias por amostra mínima ({amostra_minima})"
        )
    else:
        sufixo = "+" if run_length_real >= max_dias else ""
        descricao_janela = (
            f"Perna atual: {run_length_real} {dia_label} de {macro_pt} — "
            f"base estatística de {n_usado}{sufixo} dia(s) consecutivo(s)"
        )

    # Probabilidades semanticamente orientadas à perna atual
    if macro_atual == "ALTA":
        prob_continuacao = stats_macro["prob_alta_pct"]
        prob_correcao = stats_macro["prob_queda_pct"]
    elif macro_atual == "QUEDA":
        prob_continuacao = stats_macro["prob_queda_pct"]
        prob_correcao = stats_macro["prob_alta_pct"]
    else:
        prob_continuacao = stats_macro["prob_lateral_pct"]
        prob_correcao = round(
            stats_macro["prob_alta_pct"] + stats_macro["prob_queda_pct"], 2
        )

    matrizes_5d = calculate_5d_statistical_matrices(
        df_closed_long=df_closed_long,
        parametros_estatisticos=parametros_estatisticos,
    )

    return {
        "data_referencia": datas_validas[-1],
        "total_pregoes_analisados": len(states),
        "macro_direcao_atual": macro_atual,
        "macro_direcao_pt": macro_pt,
        "estado_ultimo_dia": states[-1],
        "perna_atual_dias": run_length_real,
        "n_alvo": n_alvo,
        "n_usado": n_usado,
        "backoff_aplicado": backoff_aplicado,
        "amostra_minima_config": amostra_minima,
        "sequencia_atual_label": f"{run_length_real}x {macro_atual}",
        "descricao_janela": descricao_janela,
        "prob_alta_pct": stats_macro["prob_alta_pct"],
        "prob_lateral_pct": stats_macro["prob_lateral_pct"],
        "prob_queda_pct": stats_macro["prob_queda_pct"],
        "prob_continuacao_pct": prob_continuacao,
        "prob_correcao_pct": prob_correcao,
        "retorno_medio_d1_pct": stats_macro["retorno_medio_d1_pct"],
        "amostra_ocorrencias": stats_macro["amostra_ocorrencias"],
        "match_exato": match_exato,
        "matrizes_5d": matrizes_5d,
    }


def _aggregate_bucket_metrics(
    entries: list[dict[str, Any]],
    label: str,
    atual: bool = False,
    amostra_minima: int = 20,
) -> dict[str, Any]:
    """Agrega métricas D+1, D+3 e D+5 para uma faixa condicional das matrizes 5D."""
    n_obs = len(entries)
    if n_obs == 0:
        return {
            "faixa": label,
            "amostra": 0,
            "prob_alta_pct": 0.0,
            "prob_lateral_pct": 0.0,
            "prob_queda_pct": 0.0,
            "retorno_medio_d1_pct": 0.0,
            "retorno_medio_d3_pct": None,
            "retorno_medio_d5_pct": None,
            "amplitude_atr_pct": 0.0,
            "amostra_baixa": True,
            "atual": atual,
        }

    macros_d1 = [e["macro_d1"] for e in entries]
    rets_d1 = [e["ret_d1_pct"] for e in entries]
    rets_d3 = [e["ret_d3_pct"] for e in entries if e["ret_d3_pct"] is not None]
    rets_d5 = [e["ret_d5_pct"] for e in entries if e["ret_d5_pct"] is not None]
    amps_d1 = [e["amp_atr_pct"] for e in entries if e["amp_atr_pct"] is not None]

    return {
        "faixa": label,
        "amostra": n_obs,
        "prob_alta_pct": round(macros_d1.count("ALTA") / n_obs * 100.0, 1),
        "prob_lateral_pct": round(macros_d1.count("LATERAL") / n_obs * 100.0, 1),
        "prob_queda_pct": round(macros_d1.count("QUEDA") / n_obs * 100.0, 1),
        "retorno_medio_d1_pct": round(float(np.mean(rets_d1)), 3),
        "retorno_medio_d3_pct": round(float(np.mean(rets_d3)), 3) if rets_d3 else None,
        "retorno_medio_d5_pct": round(float(np.mean(rets_d5)), 3) if rets_d5 else None,
        "amplitude_atr_pct": round(float(np.mean(amps_d1)), 1) if amps_d1 else 0.0,
        "amostra_baixa": n_obs < amostra_minima,
        "atual": atual,
    }


def _er5_bucket_label(er5: float, ret_5d: float) -> str:
    if er5 >= 0.65:
        return "MUITO DIRECIONAL (Alta)" if ret_5d >= 0 else "MUITO DIRECIONAL (Baixa)"
    if er5 >= 0.35:
        return "MODERADO (Alta)" if ret_5d >= 0 else "MODERADO (Baixa)"
    return "LATERAL"


def _range_bucket_label(pos_pct: float) -> str:
    if pos_pct < 20.0:
        return "0% – 20% (Fundo 5D)"
    if pos_pct < 40.0:
        return "20% – 40%"
    if pos_pct < 60.0:
        return "40% – 60% (Meio 5D)"
    if pos_pct < 80.0:
        return "60% – 80%"
    return "80% – 100% (Topo 5D)"


def _placar_bucket_label(dias_alta: int) -> str:
    dias_baixa = 5 - dias_alta
    a_lbl = "Alta" if dias_alta == 1 else "Altas"
    b_lbl = "Baixa" if dias_baixa == 1 else "Baixas"
    return f"{dias_alta} {a_lbl} / {dias_baixa} {b_lbl}"


def calculate_5d_statistical_matrices(
    df_closed_long: pd.DataFrame,
    parametros_estatisticos: dict[str, Any],
) -> dict[str, Any]:
    """Calcula as 4 matrizes condicionais de 10 anos (^BVSP) para D+1."""
    amostra_minima = int(parametros_estatisticos["amostra_minima_ocorrencias"])
    max_dias = int(parametros_estatisticos["max_dias_sequencia"])
    limiar_forte = float(parametros_estatisticos["limiar_atr_forte"])
    limiar_moderado = float(parametros_estatisticos["limiar_atr_moderado"])

    df = df_closed_long.copy()
    high = df["High"].astype(float).to_numpy()
    low = df["Low"].astype(float).to_numpy()
    close = df["Close"].astype(float).to_numpy()
    n = len(df)

    # True Range e ATR_14 rolling
    tr = np.full(n, np.nan)
    for i in range(1, n):
        tr[i] = max(
            high[i] - low[i],
            abs(high[i] - close[i - 1]),
            abs(low[i] - close[i - 1]),
        )

    atr14 = np.full(n, np.nan)
    for i in range(14, n):
        atr14[i] = float(np.mean(tr[i - 13 : i + 1]))

    # Classifica cada dia i usando ATR14[i-1] (sem look-ahead)
    macros: list[str | None] = [None] * n
    for i in range(15, n):
        if np.isnan(atr14[i - 1]) or atr14[i - 1] <= 0:
            continue
        st = _classify_day_state(
            close[i] - close[i - 1], atr14[i - 1], limiar_forte, limiar_moderado
        )
        macros[i] = MACRO_LABELS[st]

    er5_buckets_order = [
        "MUITO DIRECIONAL (Alta)",
        "MUITO DIRECIONAL (Baixa)",
        "MODERADO (Alta)",
        "MODERADO (Baixa)",
        "LATERAL",
    ]
    range_buckets_order = [
        "0% – 20% (Fundo 5D)",
        "20% – 40%",
        "40% – 60% (Meio 5D)",
        "60% – 80%",
        "80% – 100% (Topo 5D)",
    ]
    placar_buckets_order = [_placar_bucket_label(k) for k in range(5, -1, -1)]

    by_er5: dict[str, list[dict[str, Any]]] = {k: [] for k in er5_buckets_order}
    by_range: dict[str, list[dict[str, Any]]] = {k: [] for k in range_buckets_order}
    by_placar: dict[str, list[dict[str, Any]]] = {k: [] for k in placar_buckets_order}
    by_seq: dict[tuple[str, int], list[dict[str, Any]]] = {
        (m, k): []
        for m in ("ALTA", "QUEDA", "LATERAL")
        for k in range(1, max_dias + 1)
    }

    atual_er5_label = ""
    atual_range_label = ""
    atual_placar_label = ""
    atual_seq_key: tuple[str, int] | None = None

    for i in range(15, n):
        if macros[i] is None:
            continue
        c6 = close[i - 5 : i + 1]
        diffs = np.diff(c6)
        denom = float(np.sum(np.abs(diffs)))
        er5 = 0.0 if denom == 0.0 else float(abs(c6[-1] - c6[0]) / denom)
        ret_5d = float(c6[-1] - c6[0])

        max_5 = float(np.max(high[i - 4 : i + 1]))
        min_5 = float(np.min(low[i - 4 : i + 1]))
        pos_pct = ((c6[-1] - min_5) / (max_5 - min_5) * 100.0) if max_5 > min_5 else 50.0
        dias_alta = int(np.sum(diffs > 0))

        er5_lbl = _er5_bucket_label(er5, ret_5d)
        rng_lbl = _range_bucket_label(pos_pct)
        plc_lbl = _placar_bucket_label(dias_alta)

        # Run-length terminando em i
        m_i = macros[i]
        run_len = 0
        j = i
        while j >= 15 and macros[j] == m_i:
            run_len += 1
            j -= 1

        if i == n - 1:
            atual_er5_label = er5_lbl
            atual_range_label = rng_lbl
            atual_placar_label = plc_lbl
            atual_seq_key = (m_i, min(run_len, max_dias))
            continue

        # Métricas de D+1, D+3 e D+5
        if macros[i + 1] is None or close[i] <= 0:
            continue
        ret_d1_pct = float((close[i + 1] / close[i] - 1.0) * 100.0)
        ret_d3_pct = (
            float((close[i + 3] / close[i] - 1.0) * 100.0) if i + 3 < n else None
        )
        ret_d5_pct = (
            float((close[i + 5] / close[i] - 1.0) * 100.0) if i + 5 < n else None
        )
        amp_atr_pct = (
            float((high[i + 1] - low[i + 1]) / atr14[i] * 100.0)
            if (not np.isnan(atr14[i]) and atr14[i] > 0)
            else None
        )
        entry = {
            "macro_d1": macros[i + 1],
            "ret_d1_pct": ret_d1_pct,
            "ret_d3_pct": ret_d3_pct,
            "ret_d5_pct": ret_d5_pct,
            "amp_atr_pct": amp_atr_pct,
        }

        by_er5[er5_lbl].append(entry)
        by_range[rng_lbl].append(entry)
        by_placar[plc_lbl].append(entry)

        for k in range(1, min(run_len, max_dias) + 1):
            by_seq[(m_i, k)].append(entry)

    matriz_er5 = [
        _aggregate_bucket_metrics(
            by_er5[k], k, atual=(k == atual_er5_label), amostra_minima=amostra_minima
        )
        for k in er5_buckets_order
    ]
    matriz_range = [
        _aggregate_bucket_metrics(
            by_range[k], k, atual=(k == atual_range_label), amostra_minima=amostra_minima
        )
        for k in range_buckets_order
    ]
    matriz_placar = [
        _aggregate_bucket_metrics(
            by_placar[k], k, atual=(k == atual_placar_label), amostra_minima=amostra_minima
        )
        for k in placar_buckets_order
    ]

    matriz_seq: list[dict[str, Any]] = []
    for macro_key in ("ALTA", "QUEDA", "LATERAL"):
        for k in range(1, max_dias + 1):
            lbl = f"{k}x {MACRO_DISPLAY_PT[macro_key]}"
            matriz_seq.append(
                _aggregate_bucket_metrics(
                    by_seq[(macro_key, k)],
                    lbl,
                    atual=(atual_seq_key == (macro_key, k)),
                    amostra_minima=amostra_minima,
                )
            )

    resumo_atual_er5 = next((r for r in matriz_er5 if r["atual"]), None)
    resumo_atual_range = next((r for r in matriz_range if r["atual"]), None)

    return {
        "matriz_er5_direcao": matriz_er5,
        "matriz_posicao_range": matriz_range,
        "matriz_placar_5d": matriz_placar,
        "matriz_sequencias_completa": matriz_seq,
        "resumo_atual_er5": resumo_atual_er5,
        "resumo_atual_range": resumo_atual_range,
    }


WEEKDAYS_PT = {
    0: "Segunda-feira",
    1: "Terça-feira",
    2: "Quarta-feira",
    3: "Quinta-feira",
    4: "Sexta-feira",
    5: "Sábado",
    6: "Domingo",
}


def next_brazilian_business_day(d: date) -> date:
    """Retorna o próximo dia útil nacional no Brasil estritamente posterior a d."""
    cursor = d + timedelta(days=1)
    while not is_brazilian_business_day(cursor):
        cursor += timedelta(days=1)
    return cursor


def calculate_next_scheduled_update(now_brt: datetime) -> dict[str, str]:
    """Calcula data e horário exatos (BRT) da próxima atualização automática do GitHub Actions."""
    brt_tz = _get_tz("America/Sao_Paulo", -3)
    now_local = (
        now_brt.astimezone(brt_tz) if now_brt.tzinfo else now_brt.replace(tzinfo=brt_tz)
    )
    today = now_local.date()

    def _next_day_open(d: date) -> datetime:
        nxt = next_brazilian_business_day(d)
        return datetime.combine(nxt, dt_time(8, 0), tzinfo=brt_tz)

    if not is_brazilian_business_day(today):
        next_dt = _next_day_open(today)
    else:
        cur_hm = (now_local.hour, now_local.minute)
        if cur_hm < (8, 0):
            next_dt = datetime.combine(today, dt_time(8, 0), tzinfo=brt_tz)
        elif cur_hm < (10, 55):
            next_min = ((now_local.minute // 5) + 1) * 5
            if next_min == 60:
                next_dt = datetime.combine(
                    today, dt_time(now_local.hour + 1, 0), tzinfo=brt_tz
                )
            else:
                next_dt = datetime.combine(
                    today, dt_time(now_local.hour, next_min), tzinfo=brt_tz
                )
        elif cur_hm < (11, 0):
            next_dt = datetime.combine(today, dt_time(11, 0), tzinfo=brt_tz)
        elif cur_hm < (17, 45):
            next_min = ((now_local.minute // 15) + 1) * 15
            if next_min == 60:
                next_dt = datetime.combine(
                    today, dt_time(now_local.hour + 1, 0), tzinfo=brt_tz
                )
            else:
                next_dt = datetime.combine(
                    today, dt_time(now_local.hour, next_min), tzinfo=brt_tz
                )
        else:
            next_dt = _next_day_open(today)

    return {
        "iso": next_dt.strftime("%Y-%m-%d %H:%M"),
        "texto_brt": next_dt.strftime("%d/%m/%Y às %H:%M BRT"),
        "dia_semana": WEEKDAYS_PT[next_dt.weekday()],
    }


def calculate_operational_clock(now_brt: datetime) -> dict[str, Any]:
    """Calcula horários críticos do dia (incluindo FDS/feriado e abertura dinâmica da NYSE)."""
    brt_tz = _get_tz("America/Sao_Paulo", -3)
    ny_tz = _get_tz("America/New_York", -5)

    now_local = now_brt.astimezone(brt_tz) if now_brt.tzinfo else now_brt.replace(tzinfo=brt_tz)
    today = now_local.date()

    mercado_fechado = not is_brazilian_business_day(today)
    if not mercado_fechado:
        motivo_fechamento = ""
        proximo_pregao_str = ""
        data_ref_ny = today
    else:
        motivo_fechamento = "Fim de semana" if today.weekday() >= 5 else "Feriado Nacional"
        prox = next_brazilian_business_day(today)
        proximo_pregao_str = f"{WEEKDAYS_PT[prox.weekday()]}, {prox.strftime('%d/%m/%Y')}"
        data_ref_ny = prox

    # Abertura dinâmica da NYSE: 09:30 em America/New_York convertido para BRT
    ny_open_ny = datetime.combine(data_ref_ny, dt_time(9, 30), tzinfo=ny_tz)
    ny_open_brt = ny_open_ny.astimezone(brt_tz)

    milestones_def = [
        ("Abertura WIN / WDO", datetime.combine(data_ref_ny, dt_time(9, 0), tzinfo=brt_tz)),
        ("Dados Macro EUA", datetime.combine(data_ref_ny, dt_time(9, 30), tzinfo=brt_tz)),
        ("Abertura À Vista B3", datetime.combine(data_ref_ny, dt_time(10, 0), tzinfo=brt_tz)),
        ("Abertura NYSE (Dinâmica)", ny_open_brt),
    ]
    milestones_def.sort(key=lambda item: item[1])

    marcos: list[dict[str, str]] = []
    for nome, dt_target in milestones_def:
        if mercado_fechado:
            status = "FECHADO"
            contagem = "Mercado fechado"
        else:
            delta_sec = int((dt_target - now_local).total_seconds())
            if delta_sec > 0:
                horas = delta_sec // 3600
                minutos = (delta_sec % 3600) // 60
                status = "AGUARDANDO"
                contagem = (
                    f"em {horas}h {minutos:02d}m" if horas > 0 else f"em {minutos} min"
                )
            else:
                status = "ABERTO / PASSOU"
                contagem = "Já ocorreu"

        marcos.append(
            {
                "nome": nome,
                "hora_brt": dt_target.strftime("%H:%M"),
                "status": status,
                "contagem": contagem,
            }
        )

    proxima_atualizacao = calculate_next_scheduled_update(now_local)

    return {
        "timestamp_brt_str": now_local.strftime("%Y-%m-%d %H:%M:%S"),
        "data_pregao": today.isoformat(),
        "hora_brt_str": now_local.strftime("%H:%M:%S"),
        "nyse_abertura_brt": ny_open_brt.strftime("%H:%M"),
        "mercado_fechado": mercado_fechado,
        "motivo_fechamento": motivo_fechamento,
        "proximo_pregao_str": proximo_pregao_str,
        "proxima_atualizacao_str": proxima_atualizacao["texto_brt"],
        "proxima_atualizacao_iso": proxima_atualizacao["iso"],
        "marcos": marcos,
    }


def _extract_open_and_prev_close(
    df: pd.DataFrame | None,
    target_date: date,
) -> tuple[float, float] | None:
    """Extrai (Open[target_date], Close anterior a target_date) de um DataFrame OHLC."""
    if df is None or df.empty:
        return None

    bars: list[tuple[date, float, float]] = []
    for idx, row in df.iterrows():
        o_val = row.get("Open")
        c_val = row.get("Close")
        if pd.isna(o_val) or pd.isna(c_val):
            continue
        o_f = float(o_val)
        c_f = float(c_val)
        if o_f <= 0 or c_f <= 0:
            continue
        bars.append((idx.date(), o_f, c_f))

    if not bars:
        return None

    prev_bars = [b for b in bars if b[0] < target_date]
    if not prev_bars:
        return None
    prev_close = prev_bars[-1][2]

    same_day = [b for b in bars if b[0] == target_date]
    if same_day:
        return same_day[-1][1], prev_close

    # Ex.: feriado nos EUA em dia útil de pregão na B3 -> variação 0% para o ativo externo
    return prev_close, prev_close


def calculate_backtest_audit(
    config: dict[str, Any],
    ibov_closed: pd.DataFrame,
    dolar_hist: pd.DataFrame,
    componentes_histories: dict[str, pd.DataFrame],
    max_pregoes: int = 5,
    exclude_dates: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Simula backtest dos últimos pregões fechados usando Open(t) vs Close(t-1)."""
    if ibov_closed is None or ibov_closed.empty or len(ibov_closed) < 2:
        return []

    excluded = exclude_dates or set()
    registros: list[dict[str, Any]] = []

    # Percorre do pregão fechado mais recente para trás
    for pos in range(len(ibov_closed) - 1, 0, -1):
        row_t = ibov_closed.iloc[pos]
        row_prev = ibov_closed.iloc[pos - 1]
        dt_t = ibov_closed.index[pos].date()
        data_iso = dt_t.isoformat()

        if data_iso in excluded:
            continue

        ibov_fech = float(row_prev["Close"])
        ibov_abertura = float(row_t["Open"])
        if ibov_fech <= 0 or ibov_abertura <= 0:
            continue

        usd_pair = _extract_open_and_prev_close(dolar_hist, dt_t)
        if usd_pair is None:
            continue
        usd_open, usd_prev = usd_pair

        comp_quotes: dict[str, dict[str, Any]] = {}
        missing_comp = False
        for comp in config["componentes_ibov"]:
            cid = comp["id"]
            pair = _extract_open_and_prev_close(componentes_histories.get(cid), dt_t)
            if pair is None:
                missing_comp = True
                break
            comp_quotes[cid] = {
                "preco_atual": pair[0],
                "fechamento_anterior": pair[1],
                "fonte_preco": "BACKTEST",
            }
        if missing_comp:
            continue

        calc = calculate_theoretical_win(
            config=config,
            ibov_fechamento=ibov_fech,
            usd_brl_atual=usd_open,
            usd_brl_fechamento=usd_prev,
            componentes_quotes=comp_quotes,
            selic_anual_pct=0.0,
            dias_uteis_venc=0,
        )
        ibov_teo = calc["ibov_teorico_pontos"]
        erro_pts = ibov_teo - ibov_abertura
        erro_abs = abs(erro_pts)
        erro_pct = (erro_pts / ibov_abertura) * 100.0 if ibov_abertura > 0 else 0.0

        gap_real_ibov = ibov_abertura - ibov_fech
        gap_prev_ibov = ibov_teo - ibov_fech
        acerto_dir = (gap_real_ibov * gap_prev_ibov > 0) or (
            abs(gap_real_ibov) < 1e-6 and abs(gap_prev_ibov) < 1e-6
        )

        registros.append(
            {
                "data_pregao": data_iso,
                "hora_projecao": "Simulado (Open)",
                "origem": "BACKTEST",
                "ibov_fechamento": round(ibov_fech, 2),
                "ibov_teorico": round(ibov_teo, 2),
                "ibov_abertura_real": round(ibov_abertura, 2),
                "erro_pontos": round(erro_pts, 2),
                "erro_abs_pontos": round(erro_abs, 2),
                "erro_pct": round(erro_pct, 3),
                "acerto_direcao": acerto_dir,
            }
        )
        if len(registros) >= max_pregoes:
            break

    return registros


def _evaluate_backtest_series(
    y_true: pd.Series,
    y_pred: pd.Series,
    gap_threshold: float = 0.005,
) -> dict[str, Any]:
    """Calcula métricas globais de acurácia para uma série de previsões vs. real."""
    valid = pd.DataFrame({"y_true": y_true, "y_pred": y_pred}).dropna()
    n_obs = len(valid)
    if n_obs == 0:
        return {
            "total_pregoes": 0,
            "acerto_direcional_geral_pct": 0.0,
            "acerto_gaps_relevantes_pct": 0.0,
            "n_gaps_relevantes": 0,
            "mae_pct": 0.0,
            "correlacao": 0.0,
        }

    yt = valid["y_true"]
    yp = valid["y_pred"]
    mae_pct = float((yp - yt).abs().mean() * 100.0)
    corr_val = float(yt.corr(yp)) if n_obs >= 2 else 0.0
    if pd.isna(corr_val):
        corr_val = 0.0
    dir_geral = float(((yt * yp) > 0).mean() * 100.0)

    mask_rel = yp.abs() >= gap_threshold
    n_rel = int(mask_rel.sum())
    dir_rel = (
        float(((yt[mask_rel] * yp[mask_rel]) > 0).mean() * 100.0)
        if n_rel > 0
        else 0.0
    )

    return {
        "total_pregoes": n_obs,
        "acerto_direcional_geral_pct": round(dir_geral, 1),
        "acerto_gaps_relevantes_pct": round(dir_rel, 1),
        "n_gaps_relevantes": n_rel,
        "mae_pct": round(mae_pct, 3),
        "correlacao": round(corr_val, 3),
    }


def calculate_static_5y_backtest(
    config: dict[str, Any],
    ibov_hist: pd.DataFrame,
    dolar_hist: pd.DataFrame,
    componentes_histories: dict[str, pd.DataFrame],
    data_calculo: str | None = None,
) -> dict[str, Any]:
    """Calcula o backtest estático (5 anos) do modelo teórico contra retorno diário ^BVSP."""
    if ibov_hist is None or ibov_hist.empty or len(ibov_hist) < 30:
        raise ValueError("Histórico de ^BVSP insuficiente para backtest de 5 anos.")

    ibov = ibov_hist.copy()
    ibov.index = ibov.index.normalize()
    ibov = ibov[~ibov.index.duplicated(keep="last")].sort_index()
    dates = ibov.index

    y_close = ibov["Close"].astype(float).pct_change()

    def _align_series(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
        clean = df.copy()
        clean.index = clean.index.normalize()
        clean = clean[~clean.index.duplicated(keep="last")].sort_index()
        cc = clean["Close"].astype(float).pct_change().reindex(dates).fillna(0.0)
        og = (
            (clean["Open"].astype(float) / clean["Close"].astype(float).shift(1)) - 1.0
        ).reindex(dates).fillna(0.0)
        return og, cc

    usd_og, usd_cc = _align_series(dolar_hist)
    beta_sp500 = float(config["referencia_b3"]["beta_sp500"])

    pred_abertura = pd.Series(0.0, index=dates)
    pred_intraday = pd.Series(0.0, index=dates)
    asia_ids = {"hsi", "n225"}

    for comp in config["componentes_ibov"]:
        cid = comp["id"]
        peso = float(comp["peso"])
        tipo = comp["tipo"]
        df_c = componentes_histories.get(cid)
        if df_c is None or df_c.empty:
            continue
        og, cc = _align_series(df_c)
        # Ásia já fechou antes das 08h50 BRT, portanto Close(t) é conhecido na pré-abertura
        pre_ret = cc if cid in asia_ids else og

        if tipo in ("adr", "etf_brl"):
            adj_pre = (1.0 + pre_ret) * (1.0 + usd_og) - 1.0
            adj_cc = (1.0 + cc) * (1.0 + usd_cc) - 1.0
        else:
            adj_pre = pre_ret * beta_sp500
            adj_cc = cc * beta_sp500

        pred_abertura += peso * adj_pre
        pred_intraday += peso * adj_cc

    df_eval = pd.DataFrame(
        {
            "y_real": y_close,
            "pred_abertura": pred_abertura,
            "pred_intraday": pred_intraday,
        },
        index=dates,
    ).dropna()

    resumo_abertura = _evaluate_backtest_series(
        df_eval["y_real"], df_eval["pred_abertura"], gap_threshold=0.005
    )
    resumo_intraday = _evaluate_backtest_series(
        df_eval["y_real"], df_eval["pred_intraday"], gap_threshold=0.005
    )

    # Breakdown por faixa de magnitude do Gap Teórico (leitura de abertura)
    faixas_def = [
        ("< 0,25% (Ruído / Fraco)", 0.0, 0.0025),
        ("0,25% – 0,50% (Moderado)", 0.0025, 0.0050),
        ("0,50% – 1,00% (Forte)", 0.0050, 0.0100),
        ("≥ 1,00% (Extremo)", 0.0100, float("inf")),
    ]
    por_faixa_gap: list[dict[str, Any]] = []
    abs_pred = df_eval["pred_abertura"].abs()
    for lbl, low_b, high_b in faixas_def:
        mask = (abs_pred >= low_b) & (abs_pred < high_b)
        sub = df_eval[mask]
        n_sub = len(sub)
        if n_sub == 0:
            por_faixa_gap.append(
                {
                    "faixa": lbl,
                    "amostra": 0,
                    "acerto_direcional_pct": 0.0,
                    "mae_pct": 0.0,
                    "acerto_intraday_pct": 0.0,
                }
            )
            continue
        dir_ab = float(((sub["y_real"] * sub["pred_abertura"]) > 0).mean() * 100.0)
        mae_ab = float((sub["pred_abertura"] - sub["y_real"]).abs().mean() * 100.0)
        dir_cc = float(((sub["y_real"] * sub["pred_intraday"]) > 0).mean() * 100.0)
        por_faixa_gap.append(
            {
                "faixa": lbl,
                "amostra": n_sub,
                "acerto_direcional_pct": round(dir_ab, 1),
                "mae_pct": round(mae_ab, 3),
                "acerto_intraday_pct": round(dir_cc, 1),
            }
        )

    # Breakdown ano a ano
    por_ano: list[dict[str, Any]] = []
    for ano in sorted(df_eval.index.year.unique(), reverse=True):
        sub = df_eval[df_eval.index.year == ano]
        m_ab = _evaluate_backtest_series(sub["y_real"], sub["pred_abertura"], 0.005)
        m_cc = _evaluate_backtest_series(sub["y_real"], sub["pred_intraday"], 0.005)
        por_ano.append(
            {
                "ano": int(ano),
                "amostra": m_ab["total_pregoes"],
                "acerto_abertura_pct": m_ab["acerto_direcional_geral_pct"],
                "acerto_gaps_relevantes_pct": m_ab["acerto_gaps_relevantes_pct"],
                "n_gaps_relevantes": m_ab["n_gaps_relevantes"],
                "mae_abertura_pct": m_ab["mae_pct"],
                "acerto_intraday_pct": m_cc["acerto_direcional_geral_pct"],
            }
        )

    assinatura = ",".join(
        f"{c['ticker']}:{c['peso']:.2f}" for c in config["componentes_ibov"]
    )

    return {
        "data_calculo": data_calculo or df_eval.index[-1].date().isoformat(),
        "periodo_inicio": df_eval.index[0].date().isoformat(),
        "periodo_fim": df_eval.index[-1].date().isoformat(),
        "total_pregoes": len(df_eval),
        "assinatura_modelo": assinatura,
        "resumo_abertura": resumo_abertura,
        "resumo_intraday": resumo_intraday,
        "por_faixa_gap": por_faixa_gap,
        "por_ano": por_ano,
    }


def calculate_accuracy_audit(
    snapshots_rows: list[dict[str, Any]],
    max_pregoes: int = 5,
) -> dict[str, Any]:
    """Audita projeção AO VIVO (08h50–08h59 BRT) contra abertura real nos últimos 5 pregões."""
    por_data: dict[str, dict[str, Any]] = {}

    for row in snapshots_rows:
        data_p = str(row.get("data_pregao") or "").strip()
        hora_p = str(row.get("hora_brt") or "").strip()
        if not data_p:
            continue

        bucket = por_data.setdefault(
            data_p, {"projecao": None, "abertura_real": None}
        )

        # Captura abertura real quando preenchida no dia
        raw_abertura = str(row.get("ibov_abertura_real") or "").strip()
        if raw_abertura:
            try:
                ab_val = float(raw_abertura)
                if ab_val > 0:
                    bucket["abertura_real"] = ab_val
            except ValueError:
                pass

        # Captura o snapshot mais recente da janela crítica 08:50:00–08:59:59
        if "08:50:00" <= hora_p <= "08:59:59":
            try:
                ibov_fech = float(row["ibov_fechamento"])
                ibov_var_pct = float(row["ibov_teorico_var_pct"])
                win_teo = float(row["win_teorico_pontos"])
                gap_teo = float(row["gap_teorico_pontos"])
                ibov_teo = ibov_fech * (1.0 + ibov_var_pct / 100.0)
                if (
                    bucket["projecao"] is None
                    or hora_p >= bucket["projecao"]["hora_brt"]
                ):
                    bucket["projecao"] = {
                        "hora_brt": hora_p,
                        "ibov_fechamento": ibov_fech,
                        "ibov_teorico": ibov_teo,
                        "win_teorico": win_teo,
                        "gap_teorico": gap_teo,
                    }
            except (KeyError, TypeError, ValueError):
                pass

    registros: list[dict[str, Any]] = []
    for data_p in sorted(por_data.keys(), reverse=True):
        item = por_data[data_p]
        proj = item["projecao"]
        ab_real = item["abertura_real"]
        if proj is None or ab_real is None:
            continue

        erro_pts = proj["ibov_teorico"] - ab_real
        erro_abs = abs(erro_pts)
        erro_pct = (erro_pts / ab_real) * 100.0 if ab_real > 0 else 0.0
        gap_real_ibov = ab_real - proj["ibov_fechamento"]
        gap_prev_ibov = proj["ibov_teorico"] - proj["ibov_fechamento"]
        acerto_dir = (gap_real_ibov * gap_prev_ibov > 0) or (
            abs(gap_real_ibov) < 1e-6 and abs(gap_prev_ibov) < 1e-6
        )

        registros.append(
            {
                "data_pregao": data_p,
                "hora_projecao": proj["hora_brt"],
                "origem": "AO VIVO",
                "ibov_fechamento": round(proj["ibov_fechamento"], 2),
                "ibov_teorico": round(proj["ibov_teorico"], 2),
                "ibov_abertura_real": round(ab_real, 2),
                "erro_pontos": round(erro_pts, 2),
                "erro_abs_pontos": round(erro_abs, 2),
                "erro_pct": round(erro_pct, 3),
                "acerto_direcao": acerto_dir,
            }
        )
        if len(registros) >= max_pregoes:
            break

    erro_medio_abs = (
        round(float(np.mean([r["erro_abs_pontos"] for r in registros])), 2)
        if registros
        else None
    )
    taxa_acerto = (
        round(
            sum(1 for r in registros if r["acerto_direcao"]) / len(registros) * 100.0,
            1,
        )
        if registros
        else None
    )

    return {
        "registros": registros,
        "total_auditado": len(registros),
        "erro_medio_abs_pontos": erro_medio_abs,
        "taxa_acerto_direcao_pct": taxa_acerto,
    }


def build_context_indicators_table(
    config: dict[str, Any],
    contexto_quotes: dict[str, dict[str, Any] | None],
) -> tuple[list[dict[str, Any]], dict[str, float | None]]:
    """Formata indicadores de contexto e extrai variações decimais chave (DXY, VIX)."""
    linhas: list[dict[str, Any]] = []
    vars_map: dict[str, float | None] = {}

    for ind in config["indicadores_contexto"]:
        iid = ind["id"]
        quote = contexto_quotes.get(iid)
        if quote is None:
            vars_map[iid] = None
            linhas.append(
                {
                    "id": iid,
                    "nome": ind["nome"],
                    "ticker": ind["ticker"],
                    "setor": ind["setor"],
                    "futuro_24h": bool(ind["futuro_24h"]),
                    "disponivel": False,
                    "preco_atual": None,
                    "fechamento_anterior": None,
                    "var_pct": None,
                    "sessao_atual_max": None,
                    "sessao_atual_min": None,
                    "dia_anterior_max": None,
                    "dia_anterior_min": None,
                }
            )
            continue

        preco = float(quote["preco_atual"])
        fech = float(quote["fechamento_anterior"])
        var_dec = calculate_pct_change(preco, fech)
        vars_map[iid] = var_dec
        linhas.append(
            {
                "id": iid,
                "nome": ind["nome"],
                "ticker": ind["ticker"],
                "setor": ind["setor"],
                "futuro_24h": bool(ind["futuro_24h"]),
                "disponivel": True,
                "preco_atual": preco,
                "fechamento_anterior": fech,
                "var_pct": var_dec * 100.0,
                "sessao_atual_max": quote.get("sessao_atual_max"),
                "sessao_atual_min": quote.get("sessao_atual_min"),
                "dia_anterior_max": quote.get("dia_anterior_max"),
                "dia_anterior_min": quote.get("dia_anterior_min"),
            }
        )

    return linhas, vars_map


def run_all_calculations(
    config: dict[str, Any],
    market_data: dict[str, Any],
    cached_sequence_stats: dict[str, Any] | None = None,
    cached_backtest: dict[str, Any] | None = None,
    snapshots_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Executa todos os cálculos puros do Monitor Macro WIN a partir dos dados coletados."""
    now_brt: datetime = market_data["timestamp_brt"]
    clock = calculate_operational_clock(now_brt)

    # 1. Vencimento WIN e DU
    vencimento = calculate_win_expiry_and_du(
        ref_date=now_brt.date(),
        fallback_du=int(config["referencia_b3"]["dias_uteis_vencimento_fallback"]),
    )

    # 2. WIN Abertura Teórica e paridade ADR
    win_calc = calculate_theoretical_win(
        config=config,
        ibov_fechamento=float(market_data["ibov_fechamento_ref"]),
        usd_brl_atual=float(market_data["dolar"]["preco_atual"]),
        usd_brl_fechamento=float(market_data["dolar"]["fechamento_anterior"]),
        componentes_quotes=market_data["componentes"],
        selic_anual_pct=float(market_data["selic_anual_pct"]),
        dias_uteis_venc=int(vencimento["dias_uteis"]),
    )

    # 3. Força relativa setorial
    setores = calculate_sector_strength(win_calc["resultados_ativos"])

    # 4. Indicadores de contexto (NQ=F, DXY, VIX, Brent)
    contexto_linhas, contexto_vars = build_context_indicators_table(
        config=config,
        contexto_quotes=market_data["contexto"],
    )

    # 5. Regime de mercado intraday
    sp500_item = next(
        (a for a in win_calc["resultados_ativos"] if a["id"] == "sp500"), None
    )
    es_var_dec = sp500_item["var_decimal"] if sp500_item else None
    regime = classify_market_regime(
        gap_teorico_pontos=win_calc["gap_teorico_pontos"],
        es_var_decimal=es_var_dec,
        dxy_var_decimal=contexto_vars.get("dxy"),
        vix_var_decimal=contexto_vars.get("vix"),
        commodities_var_decimal=setores["Commodities"]["var_ponderada_decimal"],
        bancos_var_decimal=setores["Bancos"]["var_ponderada_decimal"],
    )

    # 6. ATR (5 e 14 dias) para ^BVSP e EWZ
    ibov_closed_recent: pd.DataFrame = market_data["ibov_closed_recent"]
    atr_ibov = calculate_atr_metrics(ibov_closed_recent)

    ewz_hist = market_data["componentes"]["ewz"].get("history", pd.DataFrame())
    atr_ewz = calculate_atr_metrics(ewz_hist)

    # 7. Eficiência Direcional de Kaufman 5D (ER_5)
    direcionalidade_5d = calculate_kaufman_er5(ibov_closed_recent)

    # 8. Estudo Estatístico Adaptativo de Sequências (D+1) com cache diário
    ibov_long_closed: pd.DataFrame | None = market_data.get("ibov_long_closed")
    if ibov_long_closed is not None and not ibov_long_closed.empty:
        estudo_sequencias = calculate_adaptive_sequence_study(
            df_closed_long=ibov_long_closed,
            parametros_estatisticos=config["parametros_estatisticos"],
        )
        sequencias_atualizadas = True
    elif cached_sequence_stats is not None:
        estudo_sequencias = cached_sequence_stats
        sequencias_atualizadas = False
    else:
        raise ValueError(
            "Nem histórico longo de ^BVSP nem cache válido de estatística foram fornecidos."
        )

    # 9. Auditoria de acurácia histórica AO VIVO (últimos 5 pregões)
    auditoria = calculate_accuracy_audit(snapshots_rows or [], max_pregoes=5)

    # 9b. Backtest estático de 5 anos (calculado sob demanda / cacheado em JSON)
    backtest_histories = market_data.get("backtest_histories")
    if backtest_histories is not None:
        backtest_estatico = calculate_static_5y_backtest(
            config=config,
            ibov_hist=backtest_histories["ibov"],
            dolar_hist=backtest_histories["dolar"],
            componentes_histories=backtest_histories["componentes"],
            data_calculo=clock["data_pregao"],
        )
        backtest_atualizado = True
    else:
        backtest_estatico = cached_backtest
        backtest_atualizado = False

    # 9c. Síntese da expectativa de abertura (direção, intensidade e convicção histórica)
    expectativa_abertura = classify_opening_expectation(
        gap_teorico_pontos=win_calc["gap_teorico_pontos"],
        gap_teorico_pct=win_calc["gap_teorico_pct"],
        atr_14_ibov=atr_ibov.get("atr_14"),
        backtest_estatico=backtest_estatico,
    )

    # 10. Linha pronta para append em data/snapshots.csv (schema exato Seção 4.2)
    abertura_real = market_data.get("ibov_abertura_real")
    snapshot_row = {
        "timestamp_brt": clock["timestamp_brt_str"],
        "data_pregao": clock["data_pregao"],
        "hora_brt": clock["hora_brt_str"],
        "ibov_fechamento": f"{win_calc['ibov_fechamento']:.2f}",
        "ibov_abertura_real": f"{abertura_real:.2f}" if abertura_real is not None else "",
        "selic_anual_pct": f"{float(market_data['selic_anual_pct']):.2f}",
        "dias_uteis_venc": str(vencimento["dias_uteis"]),
        "basis_pontos": f"{win_calc['basis_pontos']:.2f}",
        "usd_brl_var_pct": f"{win_calc['usd_brl_var_pct']:.4f}",
        "ibov_teorico_var_pct": f"{win_calc['ibov_teorico_var_pct']:.4f}",
        "win_teorico_pontos": f"{win_calc['win_teorico_pontos']:.2f}",
        "gap_teorico_pontos": f"{win_calc['gap_teorico_pontos']:.2f}",
        "regime_mercado": regime["regime_mercado"],
        "er_5dias": f"{direcionalidade_5d['er_5']:.4f}",
        "sequencia_atual": estudo_sequencias["sequencia_atual_label"],
    }

    return {
        "clock": clock,
        "vencimento": vencimento,
        "selic_anual_pct": float(market_data["selic_anual_pct"]),
        "selic_fonte": market_data["selic_fonte"],
        "win": win_calc,
        "dolar": market_data["dolar"],
        "setores": setores,
        "contexto": contexto_linhas,
        "regime": regime,
        "atr_ibov": atr_ibov,
        "atr_ewz": atr_ewz,
        "direcionalidade_5d": direcionalidade_5d,
        "estudo_sequencias": estudo_sequencias,
        "sequencias_atualizadas": sequencias_atualizadas,
        "calendario": market_data["calendario"],
        "auditoria": auditoria,
        "backtest_estatico": backtest_estatico,
        "backtest_atualizado": backtest_atualizado,
        "expectativa_abertura": expectativa_abertura,
        "snapshot_row": snapshot_row,
        "refresh_html_segundos": int(config["referencia_b3"]["refresh_html_segundos"]),
    }
