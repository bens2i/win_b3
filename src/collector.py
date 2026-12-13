"""Coleta de dados externos (yfinance, BCB Selic e calendário econômico)."""

from __future__ import annotations

import json
import logging
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
import requests
import yfinance as yf

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CALENDAR_CACHE_PATH = PROJECT_ROOT / "data" / "calendario_cache.json"

BCB_SELIC_URL = (
    "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json"
)
SELIC_FALLBACK_PCT = 14.75

FOREX_FACTORY_JSON_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
B3_BDI_BASE_URL = "https://arquivos.b3.com.br/bdi/table"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 2.0


class CollectionError(RuntimeError):
    """Erro crítico na coleta de ativo obrigatório (sem inventar preços)."""


def get_brt_tz() -> timezone | ZoneInfo:
    """Retorna timezone America/Sao_Paulo (fallback UTC-3)."""
    try:
        return ZoneInfo("America/Sao_Paulo")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=-3))


def get_ny_tz() -> timezone | ZoneInfo:
    """Retorna timezone America/New_York (fallback UTC-5)."""
    try:
        return ZoneInfo("America/New_York")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=-5))


def _safe_float(value: Any) -> float | None:
    """Converte valor para float finito ou retorna None."""
    if value is None:
        return None
    try:
        num = float(value)
        if pd.isna(num):
            return None
        return num
    except (TypeError, ValueError):
        return None


def _retry_fetch(func, description: str):
    """Executa uma coleta com até 3 tentativas e backoff de 2 segundos."""
    last_exc: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return func()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning(
                "Falha na tentativa %d/%d para %s: %s",
                attempt,
                MAX_RETRIES,
                description,
                exc,
            )
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_BACKOFF_SECONDS)
    raise CollectionError(
        f"Falha definitiva após {MAX_RETRIES} tentativas para {description}: {last_exc}"
    ) from last_exc


def _normalize_history_df(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza DataFrame OHLCV diário retornado pelo yfinance."""
    if df is None or df.empty:
        return pd.DataFrame()

    clean = df.copy()
    if isinstance(clean.columns, pd.MultiIndex):
        clean.columns = clean.columns.get_level_values(0)

    required_cols = [c for c in ("Open", "High", "Low", "Close") if c in clean.columns]
    if len(required_cols) < 4:
        return pd.DataFrame()

    clean = clean[required_cols].dropna(subset=["Close"])
    if clean.empty:
        return pd.DataFrame()

    if getattr(clean.index, "tz", None) is not None:
        clean.index = clean.index.tz_localize(None)

    clean = clean[~clean.index.duplicated(keep="last")].sort_index()
    return clean


def _extract_previous_close_for_premarket(
    info: dict[str, Any],
    pre_price: float,
    reg_price: float | None,
    prev_close_info: float | None,
    hist: pd.DataFrame,
) -> float | None:
    """Identifica com precisão o fechamento anterior para preço em pré-mercado."""
    pre_change = _safe_float(info.get("preMarketChange"))
    if pre_change is not None and reg_price and prev_close_info:
        err_reg = abs((pre_price - reg_price) - pre_change)
        err_prev = abs((pre_price - prev_close_info) - pre_change)
        return reg_price if err_reg <= err_prev else prev_close_info

    if reg_price and reg_price > 0:
        return reg_price
    if prev_close_info and prev_close_info > 0:
        return prev_close_info
    if not hist.empty:
        return _safe_float(hist["Close"].iloc[-1])
    return None


def fetch_ticker_snapshot(
    ticker_symbol: str,
    allow_premarket: bool = False,
    history_period: str = "2mo",
    now_brt: datetime | None = None,
) -> dict[str, Any]:
    """Coleta cotação atual, extremos da sessão 24h, dia anterior e histórico recente."""
    now_ref = now_brt or datetime.now(get_brt_tz())
    today_brt = now_ref.date()

    def _do_fetch() -> dict[str, Any]:
        ticker = yf.Ticker(ticker_symbol)
        info: dict[str, Any] = {}
        try:
            raw_info = ticker.info
            if isinstance(raw_info, dict):
                info = raw_info
        except Exception as exc:  # noqa: BLE001
            logger.debug("ticker.info falhou para %s: %s", ticker_symbol, exc)

        hist_raw = ticker.history(period=history_period, interval="1d", auto_adjust=False)
        hist = _normalize_history_df(hist_raw)

        if hist.empty and not info:
            raise ValueError(f"Sem dados de mercado ou histórico para {ticker_symbol}.")

        market_state = str(info.get("marketState") or "").upper()
        pre_price = _safe_float(info.get("preMarketPrice"))
        reg_price = _safe_float(info.get("regularMarketPrice"))
        prev_close_info = _safe_float(
            info.get("regularMarketPreviousClose") or info.get("previousClose")
        )

        # Fallback via fast_info se info estiver incompleto
        if reg_price is None:
            try:
                fast = ticker.fast_info
                reg_price = _safe_float(fast.get("lastPrice"))
                if prev_close_info is None:
                    prev_close_info = _safe_float(fast.get("previousClose"))
            except Exception:  # noqa: BLE001
                pass

        if reg_price is None and not hist.empty:
            reg_price = _safe_float(hist["Close"].iloc[-1])

        fonte_preco = "REGULAR"
        preco_atual: float | None = None
        fechamento_anterior: float | None = None

        if allow_premarket and market_state == "PRE" and pre_price and pre_price > 0:
            preco_atual = pre_price
            fonte_preco = "PRE"
            fechamento_anterior = _extract_previous_close_for_premarket(
                info=info,
                pre_price=pre_price,
                reg_price=reg_price,
                prev_close_info=prev_close_info,
                hist=hist,
            )
        else:
            preco_atual = reg_price
            fechamento_anterior = prev_close_info
            if fechamento_anterior is None and len(hist) >= 2:
                fechamento_anterior = _safe_float(hist["Close"].iloc[-2])
            elif fechamento_anterior is None and len(hist) == 1:
                fechamento_anterior = _safe_float(hist["Close"].iloc[-1])

        if preco_atual is None or preco_atual <= 0:
            raise ValueError(f"Preço atual inválido para {ticker_symbol}: {preco_atual}")
        if fechamento_anterior is None or fechamento_anterior <= 0:
            raise ValueError(
                f"Fechamento anterior inválido para {ticker_symbol}: {fechamento_anterior}"
            )

        # Extremos da sessão atual / overnight 24h
        sessao_max = _safe_float(info.get("regularMarketDayHigh"))
        sessao_min = _safe_float(info.get("regularMarketDayLow"))
        if sessao_max is None and not hist.empty:
            sessao_max = _safe_float(hist["High"].iloc[-1])
        if sessao_min is None and not hist.empty:
            sessao_min = _safe_float(hist["Low"].iloc[-1])

        # Dia anterior (pregão diário anterior à sessão atual)
        dia_ant_max: float | None = None
        dia_ant_min: float | None = None
        dia_ant_close: float | None = None
        ultima_barra_data: date | None = None
        abertura_hoje: float | None = None

        if not hist.empty:
            ultima_barra_data = hist.index[-1].date()
            if ultima_barra_data == today_brt:
                abertura_hoje = _safe_float(hist["Open"].iloc[-1])

            if fonte_preco == "PRE" and ultima_barra_data < today_brt:
                prev_row = hist.iloc[-1]
            elif len(hist) >= 2:
                prev_row = hist.iloc[-2]
            else:
                prev_row = hist.iloc[-1]

            dia_ant_max = _safe_float(prev_row["High"])
            dia_ant_min = _safe_float(prev_row["Low"])
            dia_ant_close = _safe_float(prev_row["Close"])

        return {
            "ticker": ticker_symbol,
            "market_state": market_state or "UNKNOWN",
            "fonte_preco": fonte_preco,
            "preco_atual": preco_atual,
            "fechamento_anterior": fechamento_anterior,
            "sessao_atual_max": sessao_max,
            "sessao_atual_min": sessao_min,
            "dia_anterior_max": dia_ant_max,
            "dia_anterior_min": dia_ant_min,
            "dia_anterior_close": dia_ant_close,
            "abertura_hoje": abertura_hoje,
            "ultima_barra_data": (
                ultima_barra_data.isoformat() if ultima_barra_data else None
            ),
            "history": hist,
        }

    return _retry_fetch(_do_fetch, f"ticker {ticker_symbol}")


def extract_closed_sessions(
    hist: pd.DataFrame,
    now_brt: datetime | None = None,
    market_close_hour_brt: int = 18,
) -> pd.DataFrame:
    """Remove a barra do dia atual se o pregão ainda estiver em andamento."""
    if hist is None or hist.empty:
        return pd.DataFrame()

    now_ref = now_brt or datetime.now(get_brt_tz())
    today_brt = now_ref.date()

    closed = hist.copy()
    last_bar_date = closed.index[-1].date()
    if last_bar_date == today_brt and now_ref.hour < market_close_hour_brt:
        closed = closed.iloc[:-1]
    return closed


def fetch_ibov_long_history(
    ticker_ibov: str = "^BVSP",
    anos: int = 10,
    now_brt: datetime | None = None,
) -> pd.DataFrame:
    """Coleta histórico diário de longo prazo (10 anos + folga p/ ATR) do ^BVSP."""
    now_ref = now_brt or datetime.now(get_brt_tz())
    start_date = (now_ref.date() - timedelta(days=anos * 365 + 45)).isoformat()

    def _do_fetch() -> pd.DataFrame:
        ticker = yf.Ticker(ticker_ibov)
        raw = ticker.history(start=start_date, interval="1d", auto_adjust=False)
        hist = _normalize_history_df(raw)
        if hist.empty or len(hist) < 30:
            raise ValueError(
                f"Histórico insuficiente para {ticker_ibov}: {len(hist)} pregões."
            )
        return hist

    return _retry_fetch(_do_fetch, f"histórico {anos}a de {ticker_ibov}")


def fetch_selic_anual() -> tuple[float, str]:
    """Consulta a meta Selic anual via API BCB SGS 432 com timeout de 5s e fallback."""
    try:
        resp = requests.get(BCB_SELIC_URL, headers=DEFAULT_HEADERS, timeout=5)
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, list) and payload:
            raw_val = str(payload[-1].get("valor", "")).strip().replace(",", ".")
            val = float(raw_val)
            if 0.0 < val < 100.0:
                return val, "BCB SGS 432"
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Falha ao consultar Selic no BCB (%s). Usando fallback %.2f%%.",
            exc,
            SELIC_FALLBACK_PCT,
        )
    return SELIC_FALLBACK_PCT, f"Fallback ({SELIC_FALLBACK_PCT:.2f}%)"


def _easter_sunday_us(year: int) -> date:
    """Calcula a data da Páscoa (algoritmo gregoriano) para Sexta-Feira Santa da NYSE."""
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


def _observed_nyse_holiday(d: date) -> date:
    """Regra NYSE: se cair no sábado observa na sexta; se cair no domingo observa na segunda."""
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


def _nth_weekday_of_month(year: int, month: int, weekday: int, n: int) -> date:
    """Retorna o n-ésimo dia da semana (0=seg..6=dom) de um mês."""
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + (n - 1) * 7)


def _last_weekday_of_month(year: int, month: int, weekday: int) -> date:
    """Retorna o último dia da semana (0=seg..6=dom) de um mês."""
    next_month = date(year + (1 if month == 12 else 0), (month % 12) + 1, 1)
    last_day = next_month - timedelta(days=1)
    offset = (last_day.weekday() - weekday) % 7
    return last_day - timedelta(days=offset)


def us_nyse_holidays(year: int) -> set[date]:
    """Retorna o conjunto determinístico de feriados oficiais da NYSE (fallback seguro)."""
    easter = _easter_sunday_us(year)
    holidays = {
        _observed_nyse_holiday(date(year, 1, 1)),            # New Year's Day
        _nth_weekday_of_month(year, 1, 0, 3),               # MLK Jr. Day (3ª seg Jan)
        _nth_weekday_of_month(year, 2, 0, 3),               # Washington's Birthday (3ª seg Fev)
        easter - timedelta(days=2),                         # Good Friday
        _last_weekday_of_month(year, 5, 0),                 # Memorial Day (última seg Mai)
        _observed_nyse_holiday(date(year, 6, 19)),          # Juneteenth
        _observed_nyse_holiday(date(year, 7, 4)),           # Independence Day
        _nth_weekday_of_month(year, 9, 0, 1),               # Labor Day (1ª seg Set)
        _nth_weekday_of_month(year, 11, 3, 4),              # Thanksgiving (4ª qui Nov)
        _observed_nyse_holiday(date(year, 12, 25)),         # Christmas Day
    }
    return holidays


def is_us_nyse_holiday(d: date) -> bool:
    """Retorna True se a data for feriado oficial da NYSE."""
    return d in us_nyse_holidays(d.year)


def _load_calendar_cache(
    today_brt: date,
    cache_path: Path | str | None = None,
) -> list[dict[str, Any]] | None:
    """Lê o cache diário data/calendario_cache.json se corresponder à data BRT atual."""
    target = Path(cache_path) if cache_path is not None else DEFAULT_CALENDAR_CACHE_PATH
    if not target.is_file():
        return None
    try:
        with target.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if (
            isinstance(data, dict)
            and data.get("data_brt") == today_brt.isoformat()
            and isinstance(data.get("items"), list)
        ):
            return data["items"]
    except (OSError, json.JSONDecodeError):
        return None
    return None


def _save_calendar_cache(
    today_brt: date,
    items: list[dict[str, Any]],
    cache_path: Path | str | None = None,
) -> None:
    """Salva o JSON bruto do ForexFactory vinculado à data BRT atual."""
    target = Path(cache_path) if cache_path is not None else DEFAULT_CALENDAR_CACHE_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "data_brt": today_brt.isoformat(),
            "items": items,
        }
        with target.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError as exc:
        logger.warning("Não foi possível salvar cache do calendário em %s: %s", target, exc)


def _parse_forexfactory_items(
    items: list[dict[str, Any]],
    today_brt: date,
) -> tuple[list[dict[str, str]], bool]:
    """Filtra eventos USD/BRL (High/Medium) do dia BRT e detecta feriado EUA."""
    brt_tz = get_brt_tz()
    eventos: list[dict[str, str]] = []
    feriado_feed = False

    for item in items:
        if not isinstance(item, dict):
            continue
        country = str(item.get("country") or "").upper()
        if country not in {"USD", "BRL"}:
            continue

        raw_date = str(item.get("date") or "").strip()
        if not raw_date:
            continue
        try:
            dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            dt_brt = dt.astimezone(brt_tz)
        except ValueError:
            continue

        if dt_brt.date() != today_brt:
            continue

        impact_raw = str(item.get("impact") or "").strip()
        impact_low = impact_raw.lower()
        title = str(item.get("title") or "").strip()
        title_low = title.lower()

        if country == "USD" and (
            impact_low == "holiday"
            or "bank holiday" in title_low
            or ("all day" in title_low and "holiday" in title_low)
        ):
            feriado_feed = True
            continue

        if impact_low not in {"high", "medium"}:
            continue

        is_high = impact_low == "high"
        eventos.append(
            {
                "hora_brt": dt_brt.strftime("%H:%M"),
                "pais": "EUA" if country == "USD" else "Brasil",
                "moeda": country,
                "evento": title,
                "impacto": "Alto" if is_high else "Médio",
                "impacto_en": "High" if is_high else "Medium",
                "previsao": str(item.get("forecast") or "-").strip() or "-",
                "anterior": str(item.get("previous") or "-").strip() or "-",
            }
        )

    eventos.sort(key=lambda e: (e["hora_brt"], 0 if e["impacto_en"] == "High" else 1))
    feriado_eua = feriado_feed or is_us_nyse_holiday(today_brt)
    return eventos, feriado_eua


def fetch_economic_calendar(
    now_brt: datetime | None = None,
    cache_path: Path | str | None = None,
) -> dict[str, Any]:
    """Coleta calendário econômico via JSON ForexFactory com cache diário e fallback seguro."""
    now_ref = now_brt or datetime.now(get_brt_tz())
    today_brt = now_ref.date()

    items = _load_calendar_cache(today_brt, cache_path=cache_path)
    fonte = "cache"

    if items is None:
        fonte = "feed"
        try:
            resp = requests.get(FOREX_FACTORY_JSON_URL, headers=DEFAULT_HEADERS, timeout=8)
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, list):
                raise ValueError("Formato inesperado no feed de calendário.")
            items = payload
            _save_calendar_cache(today_brt, items, cache_path=cache_path)
        except Exception as exc_ff:  # noqa: BLE001
            logger.warning("Calendário ForexFactory indisponível: %s", exc_ff)
            return {
                "status": "indisponivel",
                "calendario_disponivel": False,
                "feriado_eua": is_us_nyse_holiday(today_brt),
                "tem_evento_high": False,
                "qtd_high": 0,
                "fonte": "fallback",
                "mensagem": "Calendário indisponível no momento",
                "eventos": [],
            }

    eventos, feriado_eua = _parse_forexfactory_items(items, today_brt)
    qtd_high = sum(1 for e in eventos if e["impacto_en"] == "High")
    qtd_med = sum(1 for e in eventos if e["impacto_en"] == "Medium")

    if feriado_eua:
        msg = "Feriado nos EUA (NYSE fechada) — liquidez externa reduzida."
    elif eventos:
        msg = f"{qtd_high} evento(s) Alto impacto e {qtd_med} Médio impacto hoje (EUA/Brasil)."
    else:
        msg = "Nenhum evento de alto/médio impacto agendado para hoje (EUA/Brasil)."

    return {
        "status": "ok",
        "calendario_disponivel": True,
        "feriado_eua": feriado_eua,
        "tem_evento_high": qtd_high > 0,
        "qtd_high": qtd_high,
        "fonte": fonte,
        "mensagem": msg,
        "eventos": eventos,
    }


def _b3_post_table(table_name: str, dt_iso: str, page: int = 1, page_size: int = 100, filter_str: str | None = None) -> dict[str, Any]:
    """Consulta uma tabela pública JSON no Boletim Diário (BDI) da B3."""
    url = f"{B3_BDI_BASE_URL}/{table_name}/{dt_iso}/{dt_iso}/{page}/{page_size}"
    if filter_str:
        url = f"{url}?filter={filter_str}"
    headers = {
        **DEFAULT_HEADERS,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    resp = requests.post(url, json={}, headers=headers, timeout=10)
    resp.raise_for_status()
    payload = resp.json()
    return payload.get("table", {}) if isinstance(payload, dict) else {}


def fetch_b3_official_data(
    contrato_win: str,
    ref_date_iso: str,
) -> dict[str, Any] | None:
    """Coleta dados oficiais do BDI B3 (Fluxo, Contratos em Aberto, Ajuste WIN e DI1) em try/except."""
    try:
        ref_dt = date.fromisoformat(ref_date_iso)
    except ValueError:
        return None

    # Tenta a data do último fechamento e recua até 3 dias úteis caso B3 ainda não tenha publicado
    candidate_dates: list[str] = []
    cursor = ref_dt
    for _ in range(7):
        if cursor.weekday() < 5:
            candidate_dates.append(cursor.isoformat())
            if len(candidate_dates) >= 3:
                break
        cursor -= timedelta(days=1)

    try:
        data_usada: str | None = None
        participantes_raw: list[Any] = []
        for dt_iso in candidate_dates:
            tbl = _b3_post_table("SharesInvesVolum", dt_iso, page=1, page_size=20)
            vals = tbl.get("values") or []
            if vals:
                data_usada = dt_iso
                participantes_raw = vals
                break

        if not data_usada:
            return None

        # 1. Participação / Fluxo dos Investidores (valores em R$ mil -> R$ milhões)
        participantes: list[dict[str, Any]] = []
        for row in participantes_raw:
            if len(row) < 5:
                continue
            nome = str(row[0]).strip()
            compra_mil = _safe_float(row[1]) or 0.0
            part_compra = _safe_float(row[2]) or 0.0
            venda_mil = _safe_float(row[3]) or 0.0
            part_venda = _safe_float(row[4]) or 0.0
            saldo_mi = (compra_mil - venda_mil) / 1000.0
            participantes.append(
                {
                    "participante": nome,
                    "compra_bi": round(compra_mil / 1_000_000.0, 2),
                    "venda_bi": round(venda_mil / 1_000_000.0, 2),
                    "saldo_mi": round(saldo_mi, 1),
                    "part_media_pct": round((part_compra + part_venda) / 2.0, 2),
                }
            )

        # 2. Contratos em Aberto da Tríade (IND+WIN, DOL+WDO, DI1) via AnalyticalFramework2 (D-1 e D-2)
        def _fetch_oi_map(target_iso: str) -> dict[str, dict[str, float]]:
            out: dict[str, dict[str, float]] = {}
            first_af = _b3_post_table("AnalyticalFramework2", target_iso, page=1, page_size=100)
            p_count = min(int(first_af.get("pageCount") or 1), 8)
            rows = list(first_af.get("values") or [])
            for p in range(2, p_count + 1):
                more = _b3_post_table("AnalyticalFramework2", target_iso, page=p, page_size=100)
                rows.extend(more.get("values") or [])
            for row in rows:
                if len(row) < 6:
                    continue
                desc = str(row[1] or "").lower()
                asst = str(row[2] or "").upper()
                if asst in ("IND", "WIN", "DOL", "WDO", "DI1") and desc.endswith("- futuro"):
                    out[asst] = {
                        "contratos": _safe_float(row[4]) or 0.0,
                        "valor_mil_brl": _safe_float(row[5]) or 0.0,
                    }
            return out

        oi_map = _fetch_oi_map(data_usada)

        # Busca pregão anterior (D-2) para calcular Δ Contratos em Aberto
        prev_oi_map: dict[str, dict[str, float]] = {}
        data_anterior_oi: str | None = None
        cursor_prev = date.fromisoformat(data_usada) - timedelta(days=1)
        for _ in range(7):
            if cursor_prev.weekday() < 5:
                cand_iso = cursor_prev.isoformat()
                cand_map = _fetch_oi_map(cand_iso)
                if cand_map:
                    prev_oi_map = cand_map
                    data_anterior_oi = cand_iso
                    break
            cursor_prev -= timedelta(days=1)

        def _make_triade_entry(
            ativo_id: str,
            nome: str,
            eq_mini_atual: float,
            eq_mini_prev: float | None,
            detalhe: str,
            valor_mil: float,
        ) -> dict[str, Any]:
            delta_c: int | None = None
            delta_p: float | None = None
            if eq_mini_prev is not None and eq_mini_prev > 0:
                delta_c = int(round(eq_mini_atual - eq_mini_prev))
                delta_p = round((eq_mini_atual - eq_mini_prev) / eq_mini_prev * 100.0, 2)
            return {
                "id": ativo_id,
                "ativo": nome,
                "contratos_eq_mini": int(round(eq_mini_atual)),
                "delta_contratos": delta_c,
                "delta_pct": delta_p,
                "detalhe": detalhe,
                "valor_bi_brl": round(valor_mil / 1_000_000.0, 2),
            }

        ind_oi = oi_map.get("IND", {"contratos": 0.0, "valor_mil_brl": 0.0})
        win_oi = oi_map.get("WIN", {"contratos": 0.0, "valor_mil_brl": 0.0})
        dol_oi = oi_map.get("DOL", {"contratos": 0.0, "valor_mil_brl": 0.0})
        wdo_oi = oi_map.get("WDO", {"contratos": 0.0, "valor_mil_brl": 0.0})
        di1_oi = oi_map.get("DI1", {"contratos": 0.0, "valor_mil_brl": 0.0})

        win_eq_prev = (
            prev_oi_map.get("IND", {}).get("contratos", 0.0) * 5
            + prev_oi_map.get("WIN", {}).get("contratos", 0.0)
            if prev_oi_map
            else None
        )
        wdo_eq_prev = (
            prev_oi_map.get("DOL", {}).get("contratos", 0.0) * 5
            + prev_oi_map.get("WDO", {}).get("contratos", 0.0)
            if prev_oi_map
            else None
        )
        di1_eq_prev = (
            prev_oi_map.get("DI1", {}).get("contratos", 0.0) if prev_oi_map else None
        )

        triade_aberto = [
            _make_triade_entry(
                "indice",
                "Índice Futuro (IND + WIN)",
                ind_oi["contratos"] * 5 + win_oi["contratos"],
                win_eq_prev,
                f"{int(ind_oi['contratos']):,} IND + {int(win_oi['contratos']):,} WIN".replace(",", "."),
                ind_oi["valor_mil_brl"] + win_oi["valor_mil_brl"],
            ),
            _make_triade_entry(
                "dolar",
                "Dólar Futuro (DOL + WDO)",
                dol_oi["contratos"] * 5 + wdo_oi["contratos"],
                wdo_eq_prev,
                f"{int(dol_oi['contratos']):,} DOL + {int(wdo_oi['contratos']):,} WDO".replace(",", "."),
                dol_oi["valor_mil_brl"] + wdo_oi["valor_mil_brl"],
            ),
            _make_triade_entry(
                "di1",
                "Juros Futuro (DI1)",
                di1_oi["contratos"],
                di1_eq_prev,
                "Todos os vencimentos DI1",
                di1_oi["valor_mil_brl"],
            ),
        ]

        # 3. Ajuste Oficial B3 do WIN vigente + Vértices líquidos do DI Futuro (DI1)
        win_oficial: dict[str, Any] | None = None
        tbl_win = _b3_post_table(
            "ConsolidatedTradesDerivatives", data_usada, page=1, page_size=5, filter_str=contrato_win
        )
        for row in tbl_win.get("values") or []:
            if len(row) >= 16 and str(row[1]).upper() == contrato_win.upper():
                win_oficial = {
                    "contrato": contrato_win.upper(),
                    "abertura": _safe_float(row[5]),
                    "minima": _safe_float(row[6]),
                    "maxima": _safe_float(row[7]),
                    "fechamento": _safe_float(row[9]),
                    "oscilacao_pct": _safe_float(row[10]),
                    "ajuste": _safe_float(row[11]),
                    "ajuste_anterior": _safe_float(row[13]),
                    "variacao_pts": _safe_float(row[15]),
                }
                break

        # Vértices DI1 líquidos: Jan do ano+1, ano+2 e ano+4 (curto, médio e longo)
        ano_base = ref_dt.year
        di_tickers = [
            (f"DI1F{str(ano_base + 1)[-2:]}", "Curto"),
            (f"DI1F{str(ano_base + 2)[-2:]}", "Médio"),
            (f"DI1F{str(ano_base + 4)[-2:]}", "Longo"),
        ]
        di_futuros: list[dict[str, Any]] = []
        for tk, prazo_lbl in di_tickers:
            tbl_di = _b3_post_table(
                "ConsolidatedTradesDerivatives", data_usada, page=1, page_size=5, filter_str=tk
            )
            for row in tbl_di.get("values") or []:
                if len(row) >= 13 and str(row[1]).upper() == tk:
                    di_futuros.append(
                        {
                            "contrato": tk,
                            "prazo": prazo_lbl,
                            "taxa_fechamento_pct": _safe_float(row[9]),
                            "taxa_ajuste_pct": _safe_float(row[12]),
                            "oscilacao_pct": _safe_float(row[10]),
                        }
                    )
                    break

        return {
            "data_referencia": data_usada,
            "data_anterior_oi": data_anterior_oi,
            "participantes": participantes,
            "triade_aberto": triade_aberto,
            "win_oficial": win_oficial,
            "di_futuros": di_futuros,
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("Dados oficiais BDI B3 indisponíveis no momento: %s", exc)
        return None


def fetch_backtest_histories(
    config: dict[str, Any],
    anos: int = 5,
    now_brt: datetime | None = None,
) -> dict[str, Any]:
    """Coleta histórico diário de 5 anos sob demanda para o backtest estático do modelo."""
    now_ref = now_brt or datetime.now(get_brt_tz())
    start_date = (now_ref.date() - timedelta(days=anos * 365 + 15)).isoformat()
    ref_cfg = config["referencia_b3"]

    def _download(symbol: str) -> pd.DataFrame:
        def _do() -> pd.DataFrame:
            raw = yf.Ticker(symbol).history(
                start=start_date, interval="1d", auto_adjust=False
            )
            hist = _normalize_history_df(raw)
            if hist.empty or len(hist) < 30:
                raise ValueError(f"Histórico 5a insuficiente para {symbol}.")
            return hist

        return _retry_fetch(_do, f"backtest {anos}a de {symbol}")

    ibov_hist = extract_closed_sessions(_download(ref_cfg["ticker_ibov"]), now_brt=now_ref)
    dolar_hist = _download(ref_cfg["ticker_dolar"])
    componentes_hists: dict[str, pd.DataFrame] = {}
    for comp in config["componentes_ibov"]:
        componentes_hists[comp["id"]] = _download(comp["ticker"])

    return {
        "ibov": ibov_hist,
        "dolar": dolar_hist,
        "componentes": componentes_hists,
    }


def collect_market_data(
    config: dict[str, Any],
    cached_stats_ref_date: str | None = None,
    now_brt: datetime | None = None,
) -> dict[str, Any]:
    """Coleta todos os insumos de mercado necessários para o cálculo."""
    now_ref = now_brt or datetime.now(get_brt_tz())
    ref_cfg = config["referencia_b3"]
    amp_cfg = config["parametros_amplitude"]

    ticker_ibov = ref_cfg["ticker_ibov"]
    ticker_dolar = ref_cfg["ticker_dolar"]

    # 1. Ativos obrigatórios: ^BVSP e USDBRL=X
    ibov_snap = fetch_ticker_snapshot(
        ticker_ibov, allow_premarket=False, history_period="2mo", now_brt=now_ref
    )
    dolar_snap = fetch_ticker_snapshot(
        ticker_dolar, allow_premarket=False, history_period="1mo", now_brt=now_ref
    )

    # Identifica último pregão fechado do ^BVSP para referência de fechamento e cache
    ibov_closed_recent = extract_closed_sessions(ibov_snap["history"], now_brt=now_ref)
    if ibov_closed_recent.empty:
        raise CollectionError(f"Sem pregões fechados disponíveis para {ticker_ibov}.")

    ultimo_fechamento_data = ibov_closed_recent.index[-1].date().isoformat()
    ibov_fechamento_ref = float(ibov_closed_recent["Close"].iloc[-1])

    # Abertura real do IBOV disponível apenas após 10h15 BRT quando hoje há pregão
    ibov_abertura_real: float | None = None
    if (
        ibov_snap["ultima_barra_data"] == now_ref.date().isoformat()
        and ibov_snap["abertura_hoje"] is not None
        and (now_ref.hour > 10 or (now_ref.hour == 10 and now_ref.minute >= 15))
    ):
        ibov_abertura_real = ibov_snap["abertura_hoje"]

    # Histórico 10 anos do ^BVSP (recalcula apenas quando muda último pregão fechado)
    ibov_long_closed: pd.DataFrame | None = None
    if cached_stats_ref_date != ultimo_fechamento_data:
        long_raw = fetch_ibov_long_history(
            ticker_ibov=ticker_ibov,
            anos=int(amp_cfg["anos_historico_ibov"]),
            now_brt=now_ref,
        )
        ibov_long_closed = extract_closed_sessions(long_raw, now_brt=now_ref)

    # 2. Componentes obrigatórios do IBOV teórico
    componentes_data: dict[str, dict[str, Any]] = {}
    for comp in config["componentes_ibov"]:
        allow_pre = comp["tipo"] in ("adr", "etf_brl")
        hist_period = "2mo" if comp["id"] == "ewz" else "1mo"
        snap = fetch_ticker_snapshot(
            comp["ticker"],
            allow_premarket=allow_pre,
            history_period=hist_period,
            now_brt=now_ref,
        )
        componentes_data[comp["id"]] = snap

    # 3. Indicadores de contexto (tolerantes a falha isolada, sem inventar preços)
    contexto_data: dict[str, dict[str, Any] | None] = {}
    for ind in config["indicadores_contexto"]:
        try:
            snap = fetch_ticker_snapshot(
                ind["ticker"],
                allow_premarket=False,
                history_period="10d",
                now_brt=now_ref,
            )
            contexto_data[ind["id"]] = snap
        except CollectionError as exc:
            logger.warning(
                "Indicador de contexto '%s' (%s) indisponível: %s",
                ind["id"],
                ind["ticker"],
                exc,
            )
            contexto_data[ind["id"]] = None

    # 4. Selic anual via BCB (com fallback 14.75%)
    selic_pct, selic_fonte = fetch_selic_anual()

    # 5. Calendário econômico isolado (JSON ForexFactory + cache diário)
    calendario = fetch_economic_calendar(now_brt=now_ref)

    return {
        "timestamp_brt": now_ref,
        "ibov": ibov_snap,
        "ibov_closed_recent": ibov_closed_recent,
        "ibov_long_closed": ibov_long_closed,
        "ibov_ultimo_fechamento_data": ultimo_fechamento_data,
        "ibov_fechamento_ref": ibov_fechamento_ref,
        "ibov_abertura_real": ibov_abertura_real,
        "dolar": dolar_snap,
        "componentes": componentes_data,
        "contexto": contexto_data,
        "selic_anual_pct": selic_pct,
        "selic_fonte": selic_fonte,
        "calendario": calendario,
    }
