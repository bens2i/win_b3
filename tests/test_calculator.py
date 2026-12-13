"""Testes unitários determinísticos para config_loader, collector (calendário) e calculator."""

from __future__ import annotations

import copy
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from src.calculator import (
    calculate_accuracy_audit,
    calculate_amplitude_history_study,
    calculate_atr_metrics,
    calculate_b3_expiries,
    calculate_next_scheduled_update,
    calculate_operational_clock,
    calculate_sector_strength,
    calculate_theoretical_win,
    calculate_win_expiry_and_du,
    classify_amplitude_regime,
    detect_compression_nr7_inside_day,
    project_amplitude_band,
)
from src.collector import (
    _parse_forexfactory_items,
    fetch_economic_calendar,
    is_us_nyse_holiday,
)
from src.config_loader import load_config, validate_config


def test_load_config_valid_weights_sum_to_one():
    cfg = load_config()
    soma = sum(item["peso"] for item in cfg["componentes_ibov"])
    assert abs(soma - 1.0) < 1e-6
    assert "parametros_amplitude" in cfg


def test_validate_config_rejects_invalid_weight_sum():
    cfg = copy.deepcopy(load_config())
    cfg["componentes_ibov"][0]["peso"] = 0.25
    with pytest.raises(ValueError, match="Soma dos pesos"):
        validate_config(cfg)


def test_win_expiry_nearest_wednesday_and_holiday_rollback():
    res_holiday = calculate_win_expiry_and_du(date(2022, 10, 10))
    assert res_holiday["contrato"] == "WINV22"
    assert res_holiday["data_vencimento"] == "2022-10-11"
    assert res_holiday["dias_uteis"] == 1

    res_apr = calculate_win_expiry_and_du(date(2026, 4, 13))
    assert res_apr["contrato"] == "WINJ26"
    assert res_apr["data_vencimento"] == "2026-04-15"
    assert res_apr["dias_uteis"] == 2

    res_dec = calculate_win_expiry_and_du(date(2026, 12, 6))
    assert res_dec["contrato"] == "WINZ26"
    assert res_dec["data_vencimento"] == "2026-12-16"
    assert res_dec["dias_uteis"] == 8


def test_b3_expiries_win_options_and_wdo():
    # Abril 2026: WIN = 15/04, Opções (3ª sexta) = 17/04, WDO (último dia útil) = 30/04
    exp_win = calculate_b3_expiries(date(2026, 4, 15))
    assert exp_win["dia_vencimento_b3"] is True
    assert "Vencimento WIN" in exp_win["vencimentos_hoje"]

    exp_opt = calculate_b3_expiries(date(2026, 4, 17))
    assert exp_opt["dia_vencimento_b3"] is True
    assert "Vencimento Opções" in exp_opt["vencimentos_hoje"]

    exp_wdo = calculate_b3_expiries(date(2026, 4, 30))
    assert exp_wdo["dia_vencimento_b3"] is True
    assert "Rolagem Dólar (WDO)" in exp_wdo["vencimentos_hoje"]

    exp_normal = calculate_b3_expiries(date(2026, 4, 14))
    assert exp_normal["dia_vencimento_b3"] is False
    assert exp_normal["vencimentos_hoje"] == []


def test_theoretical_win_parity_carry_and_impact_sum():
    cfg = load_config()
    ibov_fech = 130000.0
    usd_fech = 5.00
    usd_atual = 5.05  # +1.0% no dólar
    selic = 14.75
    du = 22

    quotes = {
        "vale": {"preco_atual": 10.20, "fechamento_anterior": 10.00, "fonte_preco": "PRE"},
        "petr": {"preco_atual": 14.85, "fechamento_anterior": 15.00, "fonte_preco": "PRE"},
        "itub": {"preco_atual": 6.06, "fechamento_anterior": 6.00, "fonte_preco": "PRE"},
        "bbd": {"preco_atual": 3.00, "fechamento_anterior": 3.00, "fonte_preco": "REGULAR"},
        "abev": {"preco_atual": 2.50, "fechamento_anterior": 2.50, "fonte_preco": "REGULAR"},
        "ewz": {"preco_atual": 30.30, "fechamento_anterior": 30.00, "fonte_preco": "PRE"},
        "sp500": {"preco_atual": 6060.0, "fechamento_anterior": 6000.0, "fonte_preco": "REGULAR"},
        "stoxx50": {"preco_atual": 5050.0, "fechamento_anterior": 5000.0, "fonte_preco": "REGULAR"},
        "hsi": {"preco_atual": 20200.0, "fechamento_anterior": 20000.0, "fonte_preco": "REGULAR"},
    }

    res = calculate_theoretical_win(
        config=cfg,
        ibov_fechamento=ibov_fech,
        usd_brl_atual=usd_atual,
        usd_brl_fechamento=usd_fech,
        componentes_quotes=quotes,
        selic_anual_pct=selic,
        dias_uteis_venc=du,
    )

    vale_res = next(a for a in res["resultados_ativos"] if a["id"] == "vale")
    assert vale_res["var_ajustada_decimal"] == pytest.approx(0.0302, rel=1e-9)

    sp_res = next(a for a in res["resultados_ativos"] if a["id"] == "sp500")
    assert sp_res["var_ajustada_decimal"] == pytest.approx(0.008, rel=1e-9)

    fator_esperado = (1.0 + selic / 100.0) ** (du / 252.0)
    assert res["fator_carrego"] == pytest.approx(fator_esperado, rel=1e-12)
    assert res["basis_pontos"] == pytest.approx(ibov_fech * (fator_esperado - 1.0), rel=1e-9)

    soma_impactos = sum(a["impacto_pontos"] for a in res["resultados_ativos"])
    assert abs(soma_impactos - res["gap_teorico_pontos"]) <= 1e-6

    setores = calculate_sector_strength(res["resultados_ativos"])
    assert set(setores.keys()) == {"Commodities", "Bancos", "Externo"}
    assert setores["Commodities"]["peso_total_pct"] == pytest.approx(22.0, rel=1e-6)
    assert setores["Bancos"]["peso_total_pct"] == pytest.approx(18.0, rel=1e-6)
    assert setores["Externo"]["peso_total_pct"] == pytest.approx(57.0, rel=1e-6)


def test_atr_5_and_14_calculation():
    dates = pd.date_range("2026-01-02", periods=20, freq="B")
    closes = [100000.0] * 20
    df = pd.DataFrame(
        {
            "Open": closes,
            "High": [c + 100.0 for c in closes],
            "Low": [c - 100.0 for c in closes],
            "Close": closes,
        },
        index=dates,
    )
    atr = calculate_atr_metrics(df)
    assert atr["atr_5"] == pytest.approx(200.0, rel=1e-9)
    assert atr["atr_14"] == pytest.approx(200.0, rel=1e-9)
    assert atr["atr_ratio"] == pytest.approx(1.0, rel=1e-9)


def test_detect_compression_nr7_and_inside_day():
    dates = pd.date_range("2026-01-02", periods=10, freq="B")
    # Último pregão tem range menor dos últimos 7 (NR7) e está contido no anterior (Inside Day)
    highs = [101000.0] * 9 + [100400.0]
    lows = [99000.0] * 9 + [99600.0]
    df = pd.DataFrame(
        {"Open": [100000.0] * 10, "High": highs, "Low": lows, "Close": [100000.0] * 10},
        index=dates,
    )
    comp = detect_compression_nr7_inside_day(df)
    assert comp["inside_day"] is True
    assert comp["nr7"] is True
    assert comp["comprimido"] is True

    # Último pregão expandido -> sem compressão
    df_exp = df.copy()
    df_exp.iloc[-1, df_exp.columns.get_loc("High")] = 102000.0
    df_exp.iloc[-1, df_exp.columns.get_loc("Low")] = 98000.0
    comp_exp = detect_compression_nr7_inside_day(df_exp)
    assert comp_exp["inside_day"] is False
    assert comp_exp["nr7"] is False
    assert comp_exp["comprimido"] is False


def test_classify_amplitude_regime_all_states_and_holiday_override():
    amp_cfg = load_config()["parametros_amplitude"]

    # 1. Override Feriado EUA -> TRAVADO (FERIADO EUA), placar 0 mesmo com todos os pilares ativos
    r_hol = classify_amplitude_regime(
        feriado_eua=True,
        es_var_decimal=0.02,
        dxy_var_decimal=0.01,
        vix_atual=28.0,
        vix_var_decimal=0.12,
        atr_5_ibov=2200.0,
        atr_14_ibov=1500.0,
        inside_day=True,
        nr7=True,
        tem_evento_high=True,
        dia_vencimento_b3=True,
        parametros_amplitude=amp_cfg,
    )
    assert r_hol["regime_amplitude"] == "TRAVADO (FERIADO EUA)"
    assert r_hol["placar_amplitude"] == 0

    # 2. Placar 0 -> TRAVADO
    r_zero = classify_amplitude_regime(
        feriado_eua=False,
        es_var_decimal=0.001,
        dxy_var_decimal=-0.001,
        vix_atual=15.0,
        vix_var_decimal=0.01,
        atr_5_ibov=1400.0,
        atr_14_ibov=1500.0,
        inside_day=False,
        nr7=False,
        tem_evento_high=False,
        dia_vencimento_b3=False,
        parametros_amplitude=amp_cfg,
    )
    assert r_zero["regime_amplitude"] == "TRAVADO"
    assert r_zero["placar_amplitude"] == 0

    # 3. Placar 1 -> NORMAL
    r_one = classify_amplitude_regime(
        feriado_eua=False,
        es_var_decimal=0.001,
        dxy_var_decimal=0.0,
        vix_atual=15.0,
        vix_var_decimal=0.0,
        atr_5_ibov=1400.0,
        atr_14_ibov=1500.0,
        inside_day=True,
        nr7=False,
        tem_evento_high=False,
        dia_vencimento_b3=False,
        parametros_amplitude=amp_cfg,
    )
    assert r_one["regime_amplitude"] == "NORMAL"
    assert r_one["placar_amplitude"] == 1
    assert r_one["perfil_historico"] == "COMPRIMIDO_NR7_ID"

    # 4. Placar >= 2 -> AGITADO
    r_two = classify_amplitude_regime(
        feriado_eua=False,
        es_var_decimal=0.006,
        dxy_var_decimal=0.0,
        vix_atual=21.0,
        vix_var_decimal=0.02,
        atr_5_ibov=1700.0,
        atr_14_ibov=1500.0,
        inside_day=False,
        nr7=False,
        tem_evento_high=True,
        dia_vencimento_b3=False,
        parametros_amplitude=amp_cfg,
    )
    assert r_two["regime_amplitude"] == "AGITADO"
    assert r_two["placar_amplitude"] == 3


def test_amplitude_history_study_and_band_projection():
    amp_cfg = load_config()["parametros_amplitude"]
    dates = pd.date_range("2024-01-02", periods=60, freq="B")
    highs = [100000.0 + (1200.0 if i % 3 == 0 else 800.0) for i in range(60)]
    lows = [100000.0 - (1200.0 if i % 3 == 0 else 800.0) for i in range(60)]
    df = pd.DataFrame(
        {"Open": [100000.0] * 60, "High": highs, "Low": lows, "Close": [100000.0] * 60},
        index=dates,
    )

    study = calculate_amplitude_history_study(df, amp_cfg)
    assert study["total_pregoes"] > 30
    assert set(study["perfis"].keys()) == {"COMPRIMIDO_NR7_ID", "VOLATIL_ATR_ALTO", "NORMAL", "GERAL"}

    band = project_amplitude_band(
        amplitude_study=study,
        perfil_atual="NORMAL",
        atr_14_ibov=2000.0,
        fator_carrego=1.01,
        gap_teorico_pontos=1000.0,
        limiar_gap_exaustao_atr_pct=0.45,
    )
    assert band["amplitude_p25_pts"] <= band["amplitude_p50_pts"] <= band["amplitude_p75_pts"]
    assert band["alerta_exaustao_gap"] is True
    assert band["gap_pct_atr_100"] == pytest.approx(1000.0 / 2020.0 * 100.0, abs=0.2)


def test_economic_calendar_parsing_cache_and_fallback(tmp_path: Path):
    # Feriados NYSE determinísticos
    assert is_us_nyse_holiday(date(2026, 7, 3)) is True   # Independence Day observed (4 Jul = sáb)
    assert is_us_nyse_holiday(date(2026, 11, 26)) is True # Thanksgiving
    assert is_us_nyse_holiday(date(2026, 7, 15)) is False

    # Parsing de eventos USD/BRL High/Medium e detecção de Holiday
    sample_items = [
        {"country": "USD", "impact": "High", "title": "CPI m/m", "date": "2026-07-15T12:30:00Z", "forecast": "0.2%", "previous": "0.3%"},
        {"country": "BRL", "impact": "Medium", "title": "IBC-Br", "date": "2026-07-15T12:00:00Z", "forecast": "", "previous": "0.1%"},
        {"country": "EUR", "impact": "High", "title": "ECB Rate", "date": "2026-07-15T12:15:00Z"},
        {"country": "USD", "impact": "Holiday", "title": "Bank Holiday", "date": "2026-07-15T00:00:00-04:00"},
    ]
    evs, is_hol = _parse_forexfactory_items(sample_items, date(2026, 7, 15))
    assert len(evs) == 2
    assert evs[0]["moeda"] == "BRL"
    assert evs[1]["moeda"] == "USD" and evs[1]["impacto_en"] == "High"
    assert is_hol is True

    # Fallback limpo quando requisição falha e não há cache
    cache_file = tmp_path / "calendario_cache.json"
    brt = ZoneInfo("America/Sao_Paulo")
    with patch("src.collector.requests.get", side_effect=RuntimeError("network down")):
        res = fetch_economic_calendar(
            now_brt=datetime(2026, 7, 15, 8, 30, tzinfo=brt),
            cache_path=cache_file,
        )
    assert res["calendario_disponivel"] is False
    assert res["eventos"] == []
    assert res["mensagem"] == "Calendário indisponível no momento"


def test_accuracy_audit_window_and_mae():
    rows = [
        {
            "data_pregao": "2026-12-01",
            "hora_brt": "08:50:00",
            "ibov_fechamento": "130000.00",
            "ibov_abertura_real": "",
            "ibov_teorico_var_pct": "0.5000",
            "win_teorico_pontos": "131500.00",
            "gap_teorico_pontos": "650.00",
        },
        {
            "data_pregao": "2026-12-01",
            "hora_brt": "08:55:00",
            "ibov_fechamento": "130000.00",
            "ibov_abertura_real": "",
            "ibov_teorico_var_pct": "1.0000",
            "win_teorico_pontos": "132000.00",
            "gap_teorico_pontos": "1300.00",
            "regime_amplitude": "AGITADO",
            "amplitude_p25_pts": "1500.00",
            "amplitude_p75_pts": "2800.00",
        },
        {
            "data_pregao": "2026-12-01",
            "hora_brt": "10:30:00",
            "ibov_fechamento": "130000.00",
            "ibov_abertura_real": "131100.00",
            "ibov_teorico_var_pct": "0.9000",
            "win_teorico_pontos": "131900.00",
            "gap_teorico_pontos": "1170.00",
        },
    ]
    audit = calculate_accuracy_audit(rows, max_pregoes=5)
    assert audit["total_auditado"] == 1
    reg = audit["registros"][0]
    assert reg["data_pregao"] == "2026-12-01"
    assert reg["hora_projecao"] == "08:55:00"
    assert reg["erro_pontos"] == pytest.approx(200.0, abs=0.01)
    assert reg["regime_amplitude"] == "AGITADO"
    assert audit["erro_medio_abs_pontos"] == pytest.approx(200.0, abs=0.01)


def test_operational_clock_dynamic_nyse_open():
    brt = ZoneInfo("America/Sao_Paulo")
    clock_summer = calculate_operational_clock(datetime(2026, 7, 15, 8, 30, tzinfo=brt))
    assert clock_summer["nyse_abertura_brt"] == "10:30"
    assert clock_summer["mercado_fechado"] is False

    clock_winter = calculate_operational_clock(datetime(2026, 12, 15, 8, 30, tzinfo=brt))
    assert clock_winter["nyse_abertura_brt"] == "11:30"
    assert clock_winter["mercado_fechado"] is False

    clock_wknd = calculate_operational_clock(datetime(2026, 12, 6, 15, 0, tzinfo=brt))
    assert clock_wknd["mercado_fechado"] is True
    assert clock_wknd["motivo_fechamento"] == "Fim de semana"

    # Próxima atualização
    assert calculate_next_scheduled_update(datetime(2026, 12, 7, 7, 35, tzinfo=brt))["texto_brt"] == "07/12/2026 às 08:00 BRT"
