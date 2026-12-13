"""Motor matemático 100% puro e determinístico do Monitor Macro WIN (Regime de Amplitude)."""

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

WEEKDAYS_PT = {
    0: "Segunda-feira",
    1: "Terça-feira",
    2: "Quarta-feira",
    3: "Quinta-feira",
    4: "Sexta-feira",
    5: "Sábado",
    6: "Domingo",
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


def next_brazilian_business_day(d: date) -> date:
    """Retorna o próximo dia útil nacional no Brasil estritamente posterior a d."""
    cursor = d + timedelta(days=1)
    while not is_brazilian_business_day(cursor):
        cursor += timedelta(days=1)
    return cursor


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


def _options_expiry_for_month(year: int, month: int) -> date:
    """Calcula a 3ª sexta-feira do mês (Vencimento Opções sobre Ações B3), recuando se feriado."""
    first = date(year, month, 1)
    offset = (4 - first.weekday()) % 7  # 4 = sexta-feira
    third_friday = first + timedelta(days=offset + 14)
    while not is_brazilian_business_day(third_friday):
        third_friday -= timedelta(days=1)
    return third_friday


def _last_business_day_of_month(year: int, month: int) -> date:
    """Calcula o último dia útil nacional do mês (Rolagem Dólar WDO)."""
    next_month = date(year + (1 if month == 12 else 0), (month % 12) + 1, 1)
    cursor = next_month - timedelta(days=1)
    while not is_brazilian_business_day(cursor):
        cursor -= timedelta(days=1)
    return cursor


def calculate_b3_expiries(ref_date: date) -> dict[str, Any]:
    """Calcula o calendário determinístico de vencimentos B3 (Seção 5.2)."""
    venc_win: date | None = (
        _win_expiry_for_month(ref_date.year, ref_date.month)
        if ref_date.month % 2 == 0
        else None
    )
    venc_opcoes = _options_expiry_for_month(ref_date.year, ref_date.month)
    rolagem_wdo = _last_business_day_of_month(ref_date.year, ref_date.month)

    vencimentos_hoje: list[str] = []
    if venc_win is not None and ref_date == venc_win:
        vencimentos_hoje.append("Vencimento WIN")
    if ref_date == venc_opcoes:
        vencimentos_hoje.append("Vencimento Opções")
    if ref_date == rolagem_wdo:
        vencimentos_hoje.append("Rolagem Dólar (WDO)")

    return {
        "dia_vencimento_b3": bool(vencimentos_hoje),
        "vencimentos_hoje": vencimentos_hoje,
        "vencimento_win_mes": venc_win.isoformat() if venc_win else None,
        "vencimento_opcoes_mes": venc_opcoes.isoformat(),
        "rolagem_wdo_mes": rolagem_wdo.isoformat(),
    }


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
            "atr_ratio": None,
        }

    tr = calculate_true_range_series(df_closed)
    last_close = float(df_closed["Close"].iloc[-1])
    last_high = float(df_closed["High"].iloc[-1])
    last_low = float(df_closed["Low"].iloc[-1])

    atr_5 = float(tr.tail(5).mean()) if len(tr) >= 5 else None
    atr_14 = float(tr.tail(14).mean()) if len(tr) >= 14 else None
    atr_ratio = (
        (atr_5 / atr_14) if (atr_5 is not None and atr_14 is not None and atr_14 > 0) else None
    )

    return {
        "ultimo_fechamento": last_close,
        "ultima_maxima": last_high,
        "ultima_minima": last_low,
        "atr_5": atr_5,
        "atr_5_pct": (atr_5 / last_close * 100.0) if (atr_5 is not None and last_close > 0) else None,
        "atr_14": atr_14,
        "atr_14_pct": (atr_14 / last_close * 100.0) if (atr_14 is not None and last_close > 0) else None,
        "atr_ratio": atr_ratio,
    }


def detect_compression_nr7_inside_day(df_closed: pd.DataFrame) -> dict[str, Any]:
    """Detecta se o último pregão fechado do ^BVSP foi Inside Day ou NR7 (Seção 5.3)."""
    if df_closed is None or df_closed.empty or len(df_closed) < 2:
        return {
            "inside_day": False,
            "nr7": False,
            "comprimido": False,
            "range_ultimo": None,
            "range_min_7d": None,
        }

    highs = df_closed["High"].astype(float)
    lows = df_closed["Low"].astype(float)
    ranges = highs - lows

    h_t = float(highs.iloc[-1])
    l_t = float(lows.iloc[-1])
    h_prev = float(highs.iloc[-2])
    l_prev = float(lows.iloc[-2])

    inside_day = (h_t <= h_prev) and (l_t >= l_prev)

    range_ultimo = float(ranges.iloc[-1])
    if len(ranges) >= 7:
        last_7 = ranges.tail(7)
        range_min_7d = float(last_7.min())
        nr7 = range_ultimo <= range_min_7d + 1e-9
    else:
        range_min_7d = None
        nr7 = False

    return {
        "inside_day": inside_day,
        "nr7": nr7,
        "comprimido": inside_day or nr7,
        "range_ultimo": range_ultimo,
        "range_min_7d": range_min_7d,
    }


def classify_amplitude_regime(
    feriado_eua: bool,
    es_var_decimal: float | None,
    dxy_var_decimal: float | None,
    vix_atual: float | None,
    vix_var_decimal: float | None,
    atr_5_ibov: float | None,
    atr_14_ibov: float | None,
    inside_day: bool,
    nr7: bool,
    tem_evento_high: bool,
    dia_vencimento_b3: bool,
    parametros_amplitude: dict[str, Any],
    vencimentos_hoje: list[str] | None = None,
) -> dict[str, Any]:
    """Classifica o Regime de Amplitude Esperada (0–4 pontos + override Feriado EUA)."""
    lim_es = float(parametros_amplitude["limiar_es_var_pct"])
    lim_dxy = float(parametros_amplitude["limiar_dxy_var_pct"])
    lim_vix_lvl = float(parametros_amplitude["limiar_vix_nivel"])
    lim_vix_var = float(parametros_amplitude["limiar_vix_var_pct"])
    lim_atr_ratio = float(parametros_amplitude["limiar_atr_ratio"])

    # Pilar 1: Pressão Externa / VIX
    es_hit = es_var_decimal is not None and abs(es_var_decimal) >= lim_es
    dxy_hit = dxy_var_decimal is not None and abs(dxy_var_decimal) >= lim_dxy
    vix_lvl_hit = vix_atual is not None and vix_atual >= lim_vix_lvl
    vix_var_hit = vix_var_decimal is not None and vix_var_decimal >= lim_vix_var
    p1_ativo = es_hit or dxy_hit or vix_lvl_hit or vix_var_hit

    p1_parts: list[str] = []
    if es_var_decimal is not None:
        p1_parts.append(f"ES {es_var_decimal * 100:+.2f}%")
    if dxy_var_decimal is not None:
        p1_parts.append(f"DXY {dxy_var_decimal * 100:+.2f}%")
    if vix_atual is not None:
        vix_str = f"VIX {vix_atual:.1f}"
        if vix_var_decimal is not None:
            vix_str += f" ({vix_var_decimal * 100:+.1f}%)"
        p1_parts.append(vix_str)
    p1_detalhe = " | ".join(p1_parts) if p1_parts else "Sem dados externos"

    # Pilar 2: Regime Recente Quente (ATR5 / ATR14 >= 1.10)
    atr_ratio = (
        (atr_5_ibov / atr_14_ibov)
        if (atr_5_ibov is not None and atr_14_ibov is not None and atr_14_ibov > 0)
        else None
    )
    p2_ativo = atr_ratio is not None and atr_ratio >= lim_atr_ratio
    p2_detalhe = (
        f"ATR(5)/ATR(14) = {atr_ratio:.2f} (limiar ≥ {lim_atr_ratio:.2f})"
        if atr_ratio is not None
        else "ATR indisponível"
    )

    # Pilar 3: Compressão Prévia (Inside Day ou NR7)
    p3_ativo = bool(inside_day or nr7)
    p3_tags: list[str] = []
    if inside_day:
        p3_tags.append("Inside Day")
    if nr7:
        p3_tags.append("NR7")
    p3_detalhe = " + ".join(p3_tags) if p3_tags else "Sem compressão prévia (NR7/Inside Day)"

    # Pilar 4: Gatilho de Agenda (Evento High USD/BRL ou Vencimento B3)
    p4_ativo = bool(tem_evento_high or dia_vencimento_b3)
    p4_parts: list[str] = []
    if tem_evento_high:
        p4_parts.append("Evento Alto Impacto (USD/BRL)")
    if dia_vencimento_b3:
        venc_lbl = ", ".join(vencimentos_hoje or ["Vencimento B3"])
        p4_parts.append(venc_lbl)
    p4_detalhe = " + ".join(p4_parts) if p4_parts else "Agenda sem gatilho de alto impacto"

    pilares = [
        {"id": "externo_vix", "nome": "Pressão Externa / VIX", "ativo": p1_ativo, "detalhe": p1_detalhe},
        {"id": "atr_quente", "nome": "Regime Recente Quente", "ativo": p2_ativo, "detalhe": p2_detalhe},
        {"id": "compressao", "nome": "Compressão Prévia (NR7/ID)", "ativo": p3_ativo, "detalhe": p3_detalhe},
        {"id": "agenda", "nome": "Gatilho de Agenda / B3", "ativo": p4_ativo, "detalhe": p4_detalhe},
    ]

    if feriado_eua:
        regime = "TRAVADO (FERIADO EUA)"
        placar = 0
        cor = "neutral"
        motivo = "Feriado nos EUA (NYSE fechada): liquidez externa reduzida e tendência de baixa amplitude."
    else:
        placar = sum(1 for p in pilares if p["ativo"])
        if placar == 0:
            regime = "TRAVADO"
            cor = "neutral"
            motivo = "Nenhum gatilho de expansão ativo (placar 0/4): expectativa de pregão mais contido."
        elif placar == 1:
            regime = "NORMAL"
            cor = "info"
            motivo = "1 gatilho ativo (placar 1/4): expectativa de amplitude dentro do padrão histórico."
        else:
            regime = "AGITADO"
            cor = "warn" if placar == 2 else "danger"
            motivo = f"{placar} gatilhos ativos (placar {placar}/4): alta probabilidade de expansão de range."

    # Perfil observável para cruzamento com o estudo histórico de 10 anos
    if p3_ativo:
        perfil_historico = "COMPRIMIDO_NR7_ID"
    elif p2_ativo:
        perfil_historico = "VOLATIL_ATR_ALTO"
    else:
        perfil_historico = "NORMAL"

    return {
        "regime_amplitude": regime,
        "placar_amplitude": placar,
        "cor": cor,
        "motivo": motivo,
        "feriado_eua": feriado_eua,
        "perfil_historico": perfil_historico,
        "pilares": pilares,
    }


def calculate_amplitude_history_study(
    df_closed_long: pd.DataFrame,
    parametros_amplitude: dict[str, Any],
) -> dict[str, Any]:
    """Estudo histórico de 10 anos do ^BVSP: percentis P25, Mediana (P50) e P75 de (High-Low)/ATR14."""
    if df_closed_long is None or df_closed_long.empty or len(df_closed_long) < 25:
        raise ValueError("Histórico insuficiente de ^BVSP para estudo de amplitude.")

    lim_atr_ratio = float(parametros_amplitude["limiar_atr_ratio"])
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

    atr_14_prev = tr.rolling(window=14, min_periods=14).mean().shift(1)
    atr_5_prev = tr.rolling(window=5, min_periods=5).mean().shift(1)
    daily_range = high - low

    # Sinais observáveis no pregão anterior (t-1) sem look-ahead
    inside_prev = (high.shift(1) <= high.shift(2)) & (low.shift(1) >= low.shift(2))
    min_range_7_prev = daily_range.shift(1).rolling(window=7, min_periods=7).min()
    nr7_prev = daily_range.shift(1) <= (min_range_7_prev + 1e-9)

    buckets: dict[str, list[float]] = {
        "COMPRIMIDO_NR7_ID": [],
        "VOLATIL_ATR_ALTO": [],
        "NORMAL": [],
        "GERAL": [],
    }

    for idx in range(len(df)):
        atr14 = atr_14_prev.iloc[idx]
        atr5 = atr_5_prev.iloc[idx]
        rng = daily_range.iloc[idx]
        if pd.isna(atr14) or pd.isna(rng) or atr14 <= 0 or rng <= 0:
            continue

        ratio = float(rng / atr14)
        buckets["GERAL"].append(ratio)

        is_comp = bool(inside_prev.iloc[idx]) or bool(nr7_prev.iloc[idx])
        is_vol = (not pd.isna(atr5)) and (float(atr5 / atr14) >= lim_atr_ratio)

        if is_comp:
            buckets["COMPRIMIDO_NR7_ID"].append(ratio)
        elif is_vol:
            buckets["VOLATIL_ATR_ALTO"].append(ratio)
        else:
            buckets["NORMAL"].append(ratio)

    if not buckets["GERAL"]:
        raise ValueError("Nenhum pregão válido encontrado para o estudo de amplitude.")

    perfis: dict[str, dict[str, Any]] = {}
    for nome, vals in buckets.items():
        arr = np.array(vals if vals else buckets["GERAL"], dtype=float)
        p25, p50, p75 = np.percentile(arr, [25, 50, 75])
        perfis[nome] = {
            "amostra": len(vals),
            "p25_ratio": round(float(p25), 4),
            "p50_ratio": round(float(p50), 4),
            "p75_ratio": round(float(p75), 4),
        }

    return {
        "data_referencia": df.index[-1].date().isoformat(),
        "periodo_inicio": df.index[0].date().isoformat(),
        "periodo_fim": df.index[-1].date().isoformat(),
        "total_pregoes": len(buckets["GERAL"]),
        "perfis": perfis,
    }


def project_amplitude_band(
    amplitude_study: dict[str, Any],
    perfil_atual: str,
    atr_14_ibov: float | None,
    fator_carrego: float,
    gap_teorico_pontos: float,
    limiar_gap_exaustao_atr_pct: float = 0.45,
) -> dict[str, Any]:
    """Converte P25/P50/P75 históricos em pontos do WIN e calcula exaustão de gap."""
    perfis = amplitude_study.get("perfis") or {}
    perfil_usado = perfil_atual if (perfil_atual in perfis and perfis[perfil_atual].get("amostra", 0) >= 10) else "GERAL"
    stats = perfis.get(perfil_usado) or perfis.get("GERAL") or {
        "amostra": 0,
        "p25_ratio": 0.70,
        "p50_ratio": 0.95,
        "p75_ratio": 1.25,
    }

    atr_14_win = (atr_14_ibov * fator_carrego) if (atr_14_ibov is not None and atr_14_ibov > 0) else None
    if atr_14_win is not None:
        p25_pts = round(float(stats["p25_ratio"]) * atr_14_win, 2)
        p50_pts = round(float(stats["p50_ratio"]) * atr_14_win, 2)
        p75_pts = round(float(stats["p75_ratio"]) * atr_14_win, 2)
        if not (p25_pts <= p50_pts <= p75_pts):
            raise ValueError(
                f"Percentis de amplitude fora de ordem: P25={p25_pts}, P50={p50_pts}, P75={p75_pts}"
            )
        gap_pct_atr = abs(gap_teorico_pontos) / atr_14_win
        gap_pct_atr_100 = gap_pct_atr * 100.0
        alerta_exaustao = gap_pct_atr >= limiar_gap_exaustao_atr_pct
    else:
        p25_pts = None
        p50_pts = None
        p75_pts = None
        gap_pct_atr = None
        gap_pct_atr_100 = None
        alerta_exaustao = False

    return {
        "perfil_usado": perfil_usado,
        "amostra_perfil": int(stats.get("amostra", 0)),
        "p25_ratio": float(stats["p25_ratio"]),
        "p50_ratio": float(stats["p50_ratio"]),
        "p75_ratio": float(stats["p75_ratio"]),
        "atr_14_win_pontos": round(atr_14_win, 2) if atr_14_win is not None else None,
        "amplitude_p25_pts": p25_pts,
        "amplitude_p50_pts": p50_pts,
        "amplitude_p75_pts": p75_pts,
        "gap_pct_atr": round(gap_pct_atr, 4) if gap_pct_atr is not None else None,
        "gap_pct_atr_100": round(gap_pct_atr_100, 1) if gap_pct_atr_100 is not None else None,
        "alerta_exaustao_gap": alerta_exaustao,
        "limiar_exaustao_pct": round(limiar_gap_exaustao_atr_pct * 100.0, 0),
    }


def calculate_next_scheduled_update(now_brt: datetime) -> dict[str, str]:
    """Calcula data e horário exatos (BRT) da próxima atualização automática do GitHub Actions."""
    brt_tz = _get_tz("America/Sao_Paulo", -3)
    now_local = (
        now_brt.astimezone(brt_tz) if now_brt.tzinfo else now_brt.replace(tzinfo=brt_tz)
    )
    today = now_local.date()

    daily_slots: list[tuple[int, int]] = []
    for h in (8, 9, 10):
        for m in range(0, 60, 5):
            daily_slots.append((h, m))
    for h in range(11, 18):
        for m in (0, 15, 30, 45):
            daily_slots.append((h, m))
    daily_slots.sort()

    def _next_day_open(d: date) -> datetime:
        nxt = next_brazilian_business_day(d)
        return datetime.combine(nxt, dt_time(8, 0), tzinfo=brt_tz)

    if not is_brazilian_business_day(today):
        next_dt = _next_day_open(today)
    else:
        cur_hm = (now_local.hour, now_local.minute)
        found = next((slot for slot in daily_slots if slot > cur_hm), None)
        if found is not None:
            next_dt = datetime.combine(today, dt_time(found[0], found[1]), tzinfo=brt_tz)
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
        "timestamp_brt_curto": now_local.strftime("%d/%m às %H:%M BRT"),
        "timestamp_iso_tz": now_local.isoformat(timespec="seconds"),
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


def calculate_accuracy_audit(
    snapshots_rows: list[dict[str, Any]],
    ibov_closed_recent: pd.DataFrame | None = None,
    max_pregoes: int = 5,
) -> dict[str, Any]:
    """Audita projeção (08h50–08h59 BRT, fallback 07h30–08h59) vs abertura e amplitude reais."""
    # Mapa de amplitude real (High - Low) por data a partir do histórico fechado do ^BVSP
    real_range_by_date: dict[str, float] = {}
    if ibov_closed_recent is not None and not ibov_closed_recent.empty:
        for idx, row in ibov_closed_recent.iterrows():
            try:
                h_v = float(row["High"])
                l_v = float(row["Low"])
                if h_v > 0 and l_v > 0:
                    real_range_by_date[idx.date().isoformat()] = round(h_v - l_v, 2)
            except (TypeError, ValueError):
                pass

    por_data: dict[str, dict[str, Any]] = {}
    for row in snapshots_rows:
        data_p = str(row.get("data_pregao") or "").strip()
        hora_p = str(row.get("hora_brt") or "").strip()
        if not data_p:
            continue

        bucket = por_data.setdefault(
            data_p, {"projecao": None, "abertura_real": None}
        )

        raw_abertura = str(row.get("ibov_abertura_real") or "").strip()
        if raw_abertura:
            try:
                ab_val = float(raw_abertura)
                if ab_val > 0:
                    bucket["abertura_real"] = ab_val
            except ValueError:
                pass

        if "07:30:00" <= hora_p <= "08:59:59":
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
                    p25_raw = str(row.get("amplitude_p25_pts") or "").strip()
                    p75_raw = str(row.get("amplitude_p75_pts") or "").strip()
                    bucket["projecao"] = {
                        "hora_brt": hora_p,
                        "ibov_fechamento": ibov_fech,
                        "ibov_teorico": ibov_teo,
                        "win_teorico": win_teo,
                        "gap_teorico": gap_teo,
                        "regime_amplitude": str(row.get("regime_amplitude") or row.get("regime_mercado") or "—").strip(),
                        "amplitude_p25_pts": float(p25_raw) if p25_raw else None,
                        "amplitude_p75_pts": float(p75_raw) if p75_raw else None,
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

        registros.append(
            {
                "data_pregao": data_p,
                "hora_projecao": proj["hora_brt"],
                "ibov_fechamento": round(proj["ibov_fechamento"], 2),
                "ibov_teorico": round(proj["ibov_teorico"], 2),
                "ibov_abertura_real": round(ab_real, 2),
                "erro_pontos": round(erro_pts, 2),
                "erro_abs_pontos": round(erro_abs, 2),
                "erro_pct": round(erro_pct, 3),
                "regime_amplitude": proj["regime_amplitude"],
                "amplitude_p25_pts": proj["amplitude_p25_pts"],
                "amplitude_p75_pts": proj["amplitude_p75_pts"],
                "amplitude_real_pts": real_range_by_date.get(data_p),
            }
        )
        if len(registros) >= max_pregoes:
            break

    erro_medio_abs = (
        round(float(np.mean([r["erro_abs_pontos"] for r in registros])), 2)
        if registros
        else None
    )

    return {
        "registros": registros,
        "total_auditado": len(registros),
        "erro_medio_abs_pontos": erro_medio_abs,
    }


def build_context_indicators_table(
    config: dict[str, Any],
    contexto_quotes: dict[str, dict[str, Any] | None],
) -> tuple[list[dict[str, Any]], dict[str, float | None], dict[str, float | None]]:
    """Formata indicadores de contexto e extrai variações e níveis chave (DXY, VIX)."""
    linhas: list[dict[str, Any]] = []
    vars_map: dict[str, float | None] = {}
    levels_map: dict[str, float | None] = {}

    for ind in config["indicadores_contexto"]:
        iid = ind["id"]
        quote = contexto_quotes.get(iid)
        if quote is None:
            vars_map[iid] = None
            levels_map[iid] = None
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
        levels_map[iid] = preco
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

    return linhas, vars_map, levels_map


def run_all_calculations(
    config: dict[str, Any],
    market_data: dict[str, Any],
    cached_amplitude_stats: dict[str, Any] | None = None,
    snapshots_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Executa todos os cálculos puros do Monitor Macro WIN a partir dos dados coletados."""
    now_brt: datetime = market_data["timestamp_brt"]
    amp_cfg = config["parametros_amplitude"]
    clock = calculate_operational_clock(now_brt)

    # 1. Vencimentos B3 (WIN, Opções, WDO) e DU do contrato WIN vigente
    vencimento = calculate_win_expiry_and_du(
        ref_date=now_brt.date(),
        fallback_du=int(config["referencia_b3"]["dias_uteis_vencimento_fallback"]),
    )
    vencimentos_b3 = calculate_b3_expiries(now_brt.date())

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

    # 4. Indicadores de contexto (NQ=F, DXY, VIX, Brent, etc.)
    contexto_linhas, contexto_vars, contexto_levels = build_context_indicators_table(
        config=config,
        contexto_quotes=market_data["contexto"],
    )

    # 5. ATR(5) e ATR(14) para ^BVSP e EWZ + Compressão (NR7 / Inside Day)
    ibov_closed_recent: pd.DataFrame = market_data["ibov_closed_recent"]
    atr_ibov = calculate_atr_metrics(ibov_closed_recent)
    compressao = detect_compression_nr7_inside_day(ibov_closed_recent)

    ewz_hist = market_data["componentes"]["ewz"].get("history", pd.DataFrame())
    atr_ewz = calculate_atr_metrics(ewz_hist)

    # 6. Regime de Amplitude Esperada (placar 0–4 + override Feriado EUA)
    sp500_item = next(
        (a for a in win_calc["resultados_ativos"] if a["id"] == "sp500"), None
    )
    es_var_dec = sp500_item["var_decimal"] if sp500_item else None
    calendario = market_data["calendario"]

    regime_amplitude = classify_amplitude_regime(
        feriado_eua=bool(calendario.get("feriado_eua", False)),
        es_var_decimal=es_var_dec,
        dxy_var_decimal=contexto_vars.get("dxy"),
        vix_atual=contexto_levels.get("vix"),
        vix_var_decimal=contexto_vars.get("vix"),
        atr_5_ibov=atr_ibov.get("atr_5"),
        atr_14_ibov=atr_ibov.get("atr_14"),
        inside_day=compressao["inside_day"],
        nr7=compressao["nr7"],
        tem_evento_high=bool(calendario.get("tem_evento_high", False)),
        dia_vencimento_b3=vencimentos_b3["dia_vencimento_b3"],
        parametros_amplitude=amp_cfg,
        vencimentos_hoje=vencimentos_b3["vencimentos_hoje"],
    )

    # 7. Estudo histórico de amplitude (10 anos ^BVSP) com cache diário
    ibov_long_closed: pd.DataFrame | None = market_data.get("ibov_long_closed")
    if ibov_long_closed is not None and not ibov_long_closed.empty:
        estudo_amplitude = calculate_amplitude_history_study(
            df_closed_long=ibov_long_closed,
            parametros_amplitude=amp_cfg,
        )
        amplitude_atualizada = True
    elif cached_amplitude_stats is not None:
        estudo_amplitude = cached_amplitude_stats
        amplitude_atualizada = False
    else:
        raise ValueError(
            "Nem histórico longo de ^BVSP nem cache válido de amplitude foram fornecidos."
        )

    # 8. Faixa Esperada de Amplitude (P25 - Mediana - P75) & Exaustão de Gap
    faixa_amplitude = project_amplitude_band(
        amplitude_study=estudo_amplitude,
        perfil_atual=regime_amplitude["perfil_historico"],
        atr_14_ibov=atr_ibov.get("atr_14"),
        fator_carrego=win_calc["fator_carrego"],
        gap_teorico_pontos=win_calc["gap_teorico_pontos"],
        limiar_gap_exaustao_atr_pct=float(amp_cfg["limiar_gap_exaustao_atr_pct"]),
    )

    # 9. Auditoria de acurácia recente (últimos 5 pregões)
    auditoria = calculate_accuracy_audit(
        snapshots_rows or [],
        ibov_closed_recent=ibov_closed_recent,
        max_pregoes=5,
    )

    # 10. Linha pronta para append em data/snapshots.csv (schema exato Seção 4.2)
    abertura_real = market_data.get("ibov_abertura_real")
    gap_pct_atr_val = faixa_amplitude.get("gap_pct_atr")
    p25_val = faixa_amplitude.get("amplitude_p25_pts")
    p75_val = faixa_amplitude.get("amplitude_p75_pts")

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
        "gap_pct_atr": f"{gap_pct_atr_val:.4f}" if gap_pct_atr_val is not None else "",
        "regime_amplitude": regime_amplitude["regime_amplitude"],
        "placar_amplitude": str(regime_amplitude["placar_amplitude"]),
        "amplitude_p25_pts": f"{p25_val:.2f}" if p25_val is not None else "",
        "amplitude_p75_pts": f"{p75_val:.2f}" if p75_val is not None else "",
    }

    return {
        "clock": clock,
        "vencimento": vencimento,
        "vencimentos_b3": vencimentos_b3,
        "selic_anual_pct": float(market_data["selic_anual_pct"]),
        "selic_fonte": market_data["selic_fonte"],
        "win": win_calc,
        "dolar": market_data["dolar"],
        "setores": setores,
        "contexto": contexto_linhas,
        "atr_ibov": atr_ibov,
        "atr_ewz": atr_ewz,
        "compressao": compressao,
        "regime_amplitude": regime_amplitude,
        "estudo_amplitude": estudo_amplitude,
        "amplitude_atualizada": amplitude_atualizada,
        "faixa_amplitude": faixa_amplitude,
        "calendario": calendario,
        "auditoria": auditoria,
        "snapshot_row": snapshot_row,
        "refresh_html_segundos": int(config["referencia_b3"]["refresh_html_segundos"]),
    }
