"""Testes unitários para config_loader e calculator (100% determinísticos)."""

from __future__ import annotations

import copy
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from src.calculator import (
    calculate_5d_statistical_matrices,
    calculate_accuracy_audit,
    calculate_adaptive_sequence_study,
    calculate_atr_metrics,
    calculate_kaufman_er5,
    calculate_next_scheduled_update,
    calculate_operational_clock,
    calculate_sector_strength,
    calculate_static_5y_backtest,
    calculate_theoretical_win,
    calculate_win_expiry_and_du,
    classify_flow_confluence,
    classify_market_regime,
    classify_opening_expectation,
)
from src.config_loader import load_config, validate_config


def test_load_config_valid_weights_sum_to_one():
    cfg = load_config()
    soma = sum(item["peso"] for item in cfg["componentes_ibov"])
    assert abs(soma - 1.0) < 1e-6


def test_validate_config_rejects_invalid_weight_sum():
    cfg = copy.deepcopy(load_config())
    cfg["componentes_ibov"][0]["peso"] = 0.25
    with pytest.raises(ValueError, match="Soma dos pesos"):
        validate_config(cfg)


def test_win_expiry_nearest_wednesday_and_holiday_rollback():
    # Outubro 2022: dia 15 caiu no sábado -> quarta mais próxima era 12/10 (feriado N. Sra. Aparecida)
    # Deve recuar para terça-feira 11/10/2022 (WINV22)
    res_holiday = calculate_win_expiry_and_du(date(2022, 10, 10))
    assert res_holiday["contrato"] == "WINV22"
    assert res_holiday["data_vencimento"] == "2022-10-11"
    assert res_holiday["dias_uteis"] == 1

    # Abril 2026: dia 15 é quarta-feira -> vencimento 2026-04-15 (WINJ26)
    res_apr = calculate_win_expiry_and_du(date(2026, 4, 13))
    assert res_apr["contrato"] == "WINJ26"
    assert res_apr["data_vencimento"] == "2026-04-15"
    assert res_apr["dias_uteis"] == 2

    # Dezembro 2026: dia 15 é terça-feira -> quarta mais próxima é 2026-12-16 (WINZ26)
    res_dec = calculate_win_expiry_and_du(date(2026, 12, 6))
    assert res_dec["contrato"] == "WINZ26"
    assert res_dec["data_vencimento"] == "2026-12-16"
    # Dias úteis entre 06/12 (dom) e 16/12 (qua): 7, 8, 9, 10, 11, 14, 15, 16 -> 8 DU
    assert res_dec["dias_uteis"] == 8


def test_theoretical_win_parity_carry_and_impact_sum():
    cfg = load_config()
    ibov_fech = 130000.0
    usd_fech = 5.00
    usd_atual = 5.05  # +1.0% no dólar
    selic = 14.75
    du = 22

    quotes = {
        "vale": {"preco_atual": 10.20, "fechamento_anterior": 10.00, "fonte_preco": "PRE"},   # +2%
        "petr": {"preco_atual": 14.85, "fechamento_anterior": 15.00, "fonte_preco": "PRE"},   # -1%
        "itub": {"preco_atual": 6.06, "fechamento_anterior": 6.00, "fonte_preco": "PRE"},     # +1%
        "bbd": {"preco_atual": 3.00, "fechamento_anterior": 3.00, "fonte_preco": "REGULAR"},  # 0%
        "abev": {"preco_atual": 2.50, "fechamento_anterior": 2.50, "fonte_preco": "REGULAR"}, # 0%
        "ewz": {"preco_atual": 30.30, "fechamento_anterior": 30.00, "fonte_preco": "PRE"},    # +1%
        "sp500": {"preco_atual": 6060.0, "fechamento_anterior": 6000.0, "fonte_preco": "REGULAR"}, # +1%
        "stoxx50": {"preco_atual": 5050.0, "fechamento_anterior": 5000.0, "fonte_preco": "REGULAR"}, # +1%
        "hsi": {"preco_atual": 20200.0, "fechamento_anterior": 20000.0, "fonte_preco": "REGULAR"},   # +1%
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

    # Verifica fórmula ADR com paridade cambial para Vale: (1 + 0.02)*(1 + 0.01) - 1 = 0.0302
    vale_res = next(a for a in res["resultados_ativos"] if a["id"] == "vale")
    assert vale_res["var_ajustada_decimal"] == pytest.approx(0.0302, rel=1e-9)

    # Verifica beta do S&P 500: 0.01 * 0.80 = 0.008
    sp_res = next(a for a in res["resultados_ativos"] if a["id"] == "sp500")
    assert sp_res["var_ajustada_decimal"] == pytest.approx(0.008, rel=1e-9)

    # Verifica carrego e basis
    fator_esperado = (1.0 + selic / 100.0) ** (du / 252.0)
    assert res["fator_carrego"] == pytest.approx(fator_esperado, rel=1e-12)
    assert res["basis_pontos"] == pytest.approx(ibov_fech * (fator_esperado - 1.0), rel=1e-9)

    # Validação obrigatória Seção 6: soma dos impactos == gap_teorico_pontos (<= 0.10)
    soma_impactos = sum(a["impacto_pontos"] for a in res["resultados_ativos"])
    assert abs(soma_impactos - res["gap_teorico_pontos"]) <= 1e-6

    # Verifica força setorial (Opção A: Commodities 22%, Bancos 18%, Externo 57%)
    setores = calculate_sector_strength(res["resultados_ativos"])
    assert set(setores.keys()) == {"Commodities", "Bancos", "Externo"}
    assert setores["Commodities"]["peso_total_pct"] == pytest.approx(22.0, rel=1e-6)
    assert setores["Bancos"]["peso_total_pct"] == pytest.approx(18.0, rel=1e-6)
    assert setores["Externo"]["peso_total_pct"] == pytest.approx(57.0, rel=1e-6)


def test_atr_5_and_14_calculation():
    dates = pd.date_range("2026-01-02", periods=20, freq="B")
    # Candles constantes com range = 200 e sem gap (High - Low = 200)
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
    assert atr["atr_5_pct"] == pytest.approx(0.2, rel=1e-9)
    assert atr["atr_14_pct"] == pytest.approx(0.2, rel=1e-9)


def test_kaufman_er5_regimes_and_zero_denominator():
    dates = pd.date_range("2026-01-02", periods=6, freq="B")

    # Tendência pura -> ER_5 == 1.0 (MUITO DIRECIONAL)
    df_trend = pd.DataFrame(
        {
            "Open": [100, 102, 104, 106, 108, 110],
            "High": [101, 103, 105, 107, 109, 111],
            "Low": [99, 101, 103, 105, 107, 109],
            "Close": [100.0, 102.0, 104.0, 106.0, 108.0, 110.0],
        },
        index=dates,
    )
    er_trend = calculate_kaufman_er5(df_trend)
    assert er_trend["er_5"] == pytest.approx(1.0, rel=1e-9)
    assert er_trend["regime_5d"] == "MUITO DIRECIONAL"
    assert er_trend["dias_alta"] == 5
    assert er_trend["dias_baixa"] == 0

    # Zig-zag simétrico terminando no mesmo nível -> ER_5 == 0.0 (LATERAL)
    df_chop = pd.DataFrame(
        {
            "Open": [100, 102, 100, 102, 100, 100],
            "High": [101, 103, 101, 103, 101, 101],
            "Low": [99, 101, 99, 101, 99, 99],
            "Close": [100.0, 102.0, 100.0, 102.0, 98.0, 100.0],
        },
        index=dates,
    )
    er_chop = calculate_kaufman_er5(df_chop)
    assert er_chop["er_5"] == pytest.approx(0.0, abs=1e-9)
    assert er_chop["regime_5d"] == "LATERAL"

    # Fechamento completamente flat (denominador == 0) -> ER_5 == 0.0
    df_flat = pd.DataFrame(
        {
            "Open": [100.0] * 6,
            "High": [100.0] * 6,
            "Low": [100.0] * 6,
            "Close": [100.0] * 6,
        },
        index=dates,
    )
    er_flat = calculate_kaufman_er5(df_flat)
    assert er_flat["er_5"] == 0.0
    assert er_flat["regime_5d"] == "LATERAL"


def test_adaptive_sequence_study_with_backoff():
    # Constrói série sintética determinística:
    # ~180 dias com blocos de 2 altas + 1 queda (muitas sequências de 2 altas, nenhuma histórica de 5 altas),
    # terminando com uma perna atual de 5 dias consecutivos de alta!
    # Deve detectar perna de 5 dias e fazer backoff automático até atingir >= 20 ocorrências.
    n_days = 220
    dates = pd.date_range("2025-01-02", periods=n_days, freq="B")
    closes = [100000.0]
    for i in range(1, n_days):
        if i >= n_days - 5:
            # Perna atual: 5 dias de alta forte (+1200 pts/dia)
            closes.append(closes[-1] + 1200.0)
        else:
            # Padrão repetitivo: +900, +900, -1000
            step = i % 3
            if step in (1, 2):
                closes.append(closes[-1] + 900.0)
            else:
                closes.append(closes[-1] - 1000.0)

    df = pd.DataFrame(
        {
            "Open": closes,
            "High": [c + 500.0 for c in closes],
            "Low": [c - 500.0 for c in closes],
            "Close": closes,
        },
        index=dates,
    )
    params = {
        "anos_historico_ibov": 10,
        "amostra_minima_ocorrencias": 20,
        "max_dias_sequencia": 5,
        "limiar_atr_forte": 0.80,
        "limiar_atr_moderado": 0.25,
    }
    study = calculate_adaptive_sequence_study(df, params)

    assert study["macro_direcao_atual"] == "ALTA"
    assert study["perna_atual_dias"] >= 5
    assert study["n_alvo"] == 5
    assert study["backoff_aplicado"] is True
    assert study["n_usado"] < 5
    assert study["amostra_ocorrencias"] >= 20
    assert "amostra mínima" in study["descricao_janela"]
    total_prob = (
        study["prob_alta_pct"] + study["prob_lateral_pct"] + study["prob_queda_pct"]
    )
    assert total_prob == pytest.approx(100.0, abs=0.1)


def test_classify_market_regime_all_rules_and_priority():
    # 1. VIX >= +8% tem prioridade máxima
    r_vix = classify_market_regime(
        gap_teorico_pontos=500.0,
        es_var_decimal=0.01,
        dxy_var_decimal=-0.01,
        vix_var_decimal=0.085,
        commodities_var_decimal=0.02,
        bancos_var_decimal=0.02,
    )
    assert r_vix["regime_mercado"] == "ALERTA VOLATILIDADE (VIX)"
    assert r_vix["alerta_vix"] is True

    # 2. TENDÊNCIA ALTA LIMPA
    r_bull = classify_market_regime(
        gap_teorico_pontos=320.0,
        es_var_decimal=0.005,
        dxy_var_decimal=-0.003,
        vix_var_decimal=-0.02,
        commodities_var_decimal=0.01,
        bancos_var_decimal=0.01,
    )
    assert r_bull["regime_mercado"] == "TENDÊNCIA ALTA LIMPA"

    # 3. TENDÊNCIA BAIXA LIMPA
    r_bear = classify_market_regime(
        gap_teorico_pontos=-350.0,
        es_var_decimal=-0.004,
        dxy_var_decimal=0.004,
        vix_var_decimal=0.03,
        commodities_var_decimal=-0.01,
        bancos_var_decimal=-0.01,
    )
    assert r_bear["regime_mercado"] == "TENDÊNCIA BAIXA LIMPA"

    # 4. CABO DE GUERRA / DIVERGÊNCIA
    r_div = classify_market_regime(
        gap_teorico_pontos=230.0,
        es_var_decimal=0.001,
        dxy_var_decimal=0.001,
        vix_var_decimal=0.01,
        commodities_var_decimal=0.015,
        bancos_var_decimal=-0.008,
    )
    assert r_div["regime_mercado"] == "CABO DE GUERRA / DIVERGÊNCIA"

    # 5. NEUTRO / LATERAL
    r_neu = classify_market_regime(
        gap_teorico_pontos=80.0,
        es_var_decimal=0.001,
        dxy_var_decimal=0.0,
        vix_var_decimal=0.0,
        commodities_var_decimal=0.002,
        bancos_var_decimal=0.001,
    )
    assert r_neu["regime_mercado"] == "NEUTRO / LATERAL"


def test_accuracy_audit_window_and_mae():
    rows = [
        # Dia 1: 08:50 e 08:55 (deve usar 08:55) + abertura real às 10:30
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
            "ibov_teorico_var_pct": "1.0000",  # IBOV teórico = 131300
            "win_teorico_pontos": "132000.00",
            "gap_teorico_pontos": "1300.00",
        },
        {
            "data_pregao": "2026-12-01",
            "hora_brt": "10:30:00",
            "ibov_fechamento": "130000.00",
            "ibov_abertura_real": "131100.00",  # erro = +200 pts, acerto direção = True
            "ibov_teorico_var_pct": "0.9000",
            "win_teorico_pontos": "131900.00",
            "gap_teorico_pontos": "1170.00",
        },
        # Dia 2: sem abertura real ainda (não entra na auditoria)
        {
            "data_pregao": "2026-12-02",
            "hora_brt": "08:55:00",
            "ibov_fechamento": "131000.00",
            "ibov_abertura_real": "",
            "ibov_teorico_var_pct": "-0.5000",
            "win_teorico_pontos": "131000.00",
            "gap_teorico_pontos": "-655.00",
        },
    ]
    audit = calculate_accuracy_audit(rows, max_pregoes=5)
    assert audit["total_auditado"] == 1
    reg = audit["registros"][0]
    assert reg["data_pregao"] == "2026-12-01"
    assert reg["hora_projecao"] == "08:55:00"
    assert reg["ibov_teorico"] == pytest.approx(131300.0, abs=0.01)
    assert reg["erro_pontos"] == pytest.approx(200.0, abs=0.01)
    assert reg["acerto_direcao"] is True
    assert audit["erro_medio_abs_pontos"] == pytest.approx(200.0, abs=0.01)


def test_operational_clock_dynamic_nyse_open():
    brt = ZoneInfo("America/Sao_Paulo")
    # Julho (horário de verão EUA): NYSE 09:30 EDT == 10:30 BRT (quarta-feira útil)
    clock_summer = calculate_operational_clock(datetime(2026, 7, 15, 8, 30, tzinfo=brt))
    assert clock_summer["nyse_abertura_brt"] == "10:30"
    assert clock_summer["mercado_fechado"] is False

    # Dezembro (horário padrão EUA): NYSE 09:30 EST == 11:30 BRT (terça-feira útil)
    clock_winter = calculate_operational_clock(datetime(2026, 12, 15, 8, 30, tzinfo=brt))
    assert clock_winter["nyse_abertura_brt"] == "11:30"
    assert clock_winter["mercado_fechado"] is False

    # Fim de semana (Domingo 2026-12-06): mercado fechado
    clock_wknd = calculate_operational_clock(datetime(2026, 12, 6, 15, 0, tzinfo=brt))
    assert clock_wknd["mercado_fechado"] is True
    assert clock_wknd["motivo_fechamento"] == "Fim de semana"
    assert "07/12/2026" in clock_wknd["proximo_pregao_str"]
    assert all(m["status"] == "FECHADO" for m in clock_wknd["marcos"])

    # Feriado Nacional (Tiradentes, terça-feira 2026-04-21): mercado fechado
    clock_hol = calculate_operational_clock(datetime(2026, 4, 21, 10, 0, tzinfo=brt))
    assert clock_hol["mercado_fechado"] is True
    assert clock_hol["motivo_fechamento"] == "Feriado Nacional"
    assert "22/04/2026" in clock_hol["proximo_pregao_str"]
    assert clock_hol["proxima_atualizacao_str"] == "22/04/2026 às 08:00 BRT"


def test_next_scheduled_update_windows():
    brt = ZoneInfo("America/Sao_Paulo")
    # Antes das 08h00 em dia útil -> hoje às 08:00
    assert calculate_next_scheduled_update(datetime(2026, 12, 7, 7, 35, tzinfo=brt))["texto_brt"] == "07/12/2026 às 08:00 BRT"
    # Janela 5 min (08:00–10:55) -> 08:52 vai para 08:55
    assert calculate_next_scheduled_update(datetime(2026, 12, 7, 8, 52, tzinfo=brt))["texto_brt"] == "07/12/2026 às 08:55 BRT"
    # Transição 10:56 -> 11:00
    assert calculate_next_scheduled_update(datetime(2026, 12, 7, 10, 56, tzinfo=brt))["texto_brt"] == "07/12/2026 às 11:00 BRT"
    # Janela 15 min (11:00–17:45) -> 14:20 vai para 14:30
    assert calculate_next_scheduled_update(datetime(2026, 12, 7, 14, 20, tzinfo=brt))["texto_brt"] == "07/12/2026 às 14:30 BRT"
    # Após 17:45 na sexta -> segunda às 08:00
    assert calculate_next_scheduled_update(datetime(2026, 12, 4, 17, 50, tzinfo=brt))["texto_brt"] == "07/12/2026 às 08:00 BRT"


def test_5d_statistical_matrices_and_static_5y_backtest():
    cfg = load_config()
    n_days = 120
    dates = pd.date_range("2025-06-02", periods=n_days, freq="B")
    rng = np.random.default_rng(42)
    rets = rng.normal(0.0005, 0.012, size=n_days)
    closes = 130000.0 * np.cumprod(1.0 + rets)
    ibov_df = pd.DataFrame(
        {
            "Open": closes * (1.0 - 0.001),
            "High": closes * 1.008,
            "Low": closes * 0.992,
            "Close": closes,
        },
        index=dates,
    )

    # 1. Testa as 4 matrizes estatísticas 5D
    matrices = calculate_5d_statistical_matrices(ibov_df, cfg["parametros_estatisticos"])
    assert len(matrices["matriz_er5_direcao"]) == 5
    assert len(matrices["matriz_posicao_range"]) == 5
    assert len(matrices["matriz_placar_5d"]) == 6
    assert len(matrices["matriz_sequencias_completa"]) == 15
    assert sum(1 for r in matrices["matriz_er5_direcao"] if r["atual"]) == 1
    assert sum(1 for r in matrices["matriz_posicao_range"] if r["atual"]) == 1
    assert sum(1 for r in matrices["matriz_placar_5d"] if r["atual"]) == 1
    assert matrices["resumo_atual_er5"] is not None
    assert matrices["resumo_atual_range"] is not None
    assert "retorno_medio_d3_pct" in matrices["resumo_atual_er5"]
    assert "retorno_medio_d5_pct" in matrices["resumo_atual_er5"]

    # 2. Testa o backtest estático multi-ano (modelo alinhado com retorno real)
    dolar_df = pd.DataFrame(
        {"Open": [5.0] * n_days, "High": [5.05] * n_days, "Low": [4.95] * n_days, "Close": [5.0] * n_days},
        index=dates,
    )
    comp_hists = {}
    for comp in cfg["componentes_ibov"]:
        c_series = 100.0 * np.cumprod(1.0 + rets)
        comp_hists[comp["id"]] = pd.DataFrame(
            {
                "Open": c_series,
                "High": c_series * 1.005,
                "Low": c_series * 0.995,
                "Close": c_series,
            },
            index=dates,
        )

    bt = calculate_static_5y_backtest(
        config=cfg,
        ibov_hist=ibov_df,
        dolar_hist=dolar_df,
        componentes_histories=comp_hists,
        data_calculo="2026-12-06",
    )
    assert bt["total_pregoes"] == n_days - 1
    assert bt["resumo_abertura"]["acerto_direcional_geral_pct"] > 95.0
    assert bt["resumo_intraday"]["acerto_direcional_geral_pct"] > 95.0
    assert len(bt["por_faixa_gap"]) == 4
    assert len(bt["por_ano"]) >= 1
    assert "EWZ:0.22" in bt["assinatura_modelo"]


def test_classify_opening_expectation_tiers():
    fake_bt = {
        "por_faixa_gap": [
            {"acerto_direcional_pct": 52.0, "amostra": 298},
            {"acerto_direcional_pct": 59.7, "amostra": 273},
            {"acerto_direcional_pct": 65.5, "amostra": 383},
            {"acerto_direcional_pct": 76.9, "amostra": 303},
        ]
    }
    e_weak = classify_opening_expectation(-120.0, -0.07, 3789.0, fake_bt)
    assert e_weak["direcao"] == "QUEDA"
    assert e_weak["nivel"] == 1
    assert e_weak["rotulo"] == "LEVE VIÉS DE QUEDA"
    assert e_weak["acerto_historico_faixa_pct"] == 52.0

    e_strong = classify_opening_expectation(1100.0, 0.65, 3789.0, fake_bt)
    assert e_strong["direcao"] == "ALTA"
    assert e_strong["nivel"] == 3
    assert e_strong["rotulo"] == "VIÉS DE ALTA FORTE"
    assert e_strong["acerto_historico_faixa_pct"] == 65.5

    e_ext = classify_opening_expectation(-2200.0, -1.30, 3789.0, fake_bt)
    assert e_ext["nivel"] == 4
    assert e_ext["rotulo"] == "VIÉS DE QUEDA MUITO FORTE"
    assert e_ext["acerto_historico_faixa_pct"] == 76.9


def test_classify_flow_confluence_all_scenarios():
    def _make_b3(est, inst, pf, di_osc, oi_delta, win_osc):
        return {
            "data_referencia": "2026-12-04",
            "participantes": [
                {"participante": "Investidor Estrangeiro", "saldo_mi": est},
                {"participante": "Institucionais", "saldo_mi": inst},
                {"participante": "Investidores Individuais", "saldo_mi": pf},
            ],
            "triade_aberto": [
                {"id": "indice", "delta_pct": oi_delta},
            ],
            "win_oficial": {"oscilacao_pct": win_osc},
            "di_futuros": [
                {"contrato": "DI1F28", "prazo": "Médio", "oscilacao_pct": di_osc},
            ],
        }

    # 1. Risco de Short Squeeze
    r1 = classify_flow_confluence(0.70, _make_b3(-1200, -300, 900, 0.2, 2.5, -0.5))
    assert r1["cenario"] == "RISCO DE SHORT SQUEEZE"
    assert "novas vendas" in r1["leitura_oi"]

    # 2. Risco de Long Squeeze
    r2 = classify_flow_confluence(-0.65, _make_b3(900, 200, -700, -0.1, 1.8, 0.6))
    assert r2["cenario"] == "RISCO DE LONG SQUEEZE"
    assert "novas compras" in r2["leitura_oi"]

    # 3. Confluência Compradora
    r3 = classify_flow_confluence(0.40, _make_b3(800, 100, -500, -0.15, -0.8, 0.4))
    assert r3["cenario"] == "CONFLUÊNCIA COMPRADORA"
    assert "cobertura de vendidos" in r3["leitura_oi"]

    # 4. Confluência Vendedora
    r4 = classify_flow_confluence(-0.40, _make_b3(-900, -200, 400, 0.35, -1.2, -0.3))
    assert r4["cenario"] == "CONFLUÊNCIA VENDEDORA"
    assert "desmonte de comprados" in r4["leitura_oi"]

    # 5. Distribuição Institucional / Peso em Repiques (cenário 04/12)
    r5 = classify_flow_confluence(-0.07, _make_b3(-1997.7, -988.1, 1100.8, 0.54, 0.5, -0.31))
    assert r5["cenario"] == "DISTRIBUIÇÃO INSTITUCIONAL / PESO EM REPIQUES"

    # 6. Neutro
    r6 = classify_flow_confluence(0.05, _make_b3(100, -50, -50, 0.0, 0.1, 0.1))
    assert r6["cenario"] == "FLUXO NEUTRO / SEM CONFLUÊNCIA DOMINANTE"

