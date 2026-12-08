"""Orquestrador principal do Monitor Macro WIN."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, time as dt_time
from pathlib import Path

# Garante execução direta via `python src/main.py` tanto no Windows quanto no Ubuntu
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.calculator import (  # noqa: E402
    classify_flow_confluence,
    is_brazilian_business_day,
    run_all_calculations,
)
from src.collector import (  # noqa: E402
    CollectionError,
    collect_market_data,
    fetch_b3_official_data,
    get_brt_tz,
)
from src.config_loader import load_config  # noqa: E402
from src.renderer import (  # noqa: E402
    DEFAULT_B3_JSON_PATH,
    DEFAULT_BACKTEST_JSON_PATH,
    DEFAULT_SEQ_JSON_PATH,
    append_snapshot_csv,
    load_b3_cache,
    load_backtest_cache,
    load_sequence_cache,
    load_snapshots_csv,
    render_dashboard_html,
    render_guide_html,
    render_statistics_html,
    save_b3_cache,
    save_backtest_cache,
    save_sequence_cache,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("monitor_macro_win")

WINDOW_START_BRT = dt_time(7, 30)
WINDOW_END_BRT = dt_time(18, 0)


def is_within_operational_window(now_brt: datetime) -> bool:
    """Verifica se agora (BRT) é dia útil brasileiro dentro da janela 08h00–17h45."""
    if not is_brazilian_business_day(now_brt.date()):
        return False
    current_t = now_brt.time()
    return WINDOW_START_BRT <= current_t <= WINDOW_END_BRT


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Atualiza o painel público Monitor Macro WIN (docs/index.html)."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Executa mesmo fora de dia útil ou fora da janela operacional BRT.",
    )
    parser.add_argument(
        "--recalc-backtest",
        action="store_true",
        help="Força recálculo do backtest estático de 5 anos (data/backtest_modelo.json).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    now_brt = datetime.now(get_brt_tz())

    if not args.force and not is_within_operational_window(now_brt):
        logger.info(
            "Fora da janela operacional BRT (08h00-17h45 em dia útil B3): %s. "
            "Use --force para forçar execução.",
            now_brt.strftime("%Y-%m-%d %H:%M:%S"),
        )
        return 0

    try:
        config = load_config()
    except Exception as exc:  # noqa: BLE001
        logger.error("Erro ao carregar/validar configuração: %s", exc)
        return 1

    # Cache diário de sequências + matrizes 5D (recalcula se faltarem matrizes_5d ou D+3/D+5)
    cached_seq = load_sequence_cache()
    has_d5 = bool(
        cached_seq
        and cached_seq.get("matrizes_5d")
        and cached_seq["matrizes_5d"].get("resumo_atual_er5")
        and "retorno_medio_d5_pct" in cached_seq["matrizes_5d"]["resumo_atual_er5"]
    )
    cached_ref_date = cached_seq.get("data_referencia") if has_d5 else None

    # Cache estático do backtest de 5 anos (só calcula se ausente, assinatura alterada ou --recalc-backtest)
    cached_backtest = load_backtest_cache()
    assinatura_atual = ",".join(
        f"{c['ticker']}:{c['peso']:.2f}" for c in config["componentes_ibov"]
    )
    need_backtest = (
        args.recalc_backtest
        or cached_backtest is None
        or cached_backtest.get("assinatura_modelo") != assinatura_atual
    )

    try:
        market_data = collect_market_data(
            config=config,
            cached_stats_ref_date=cached_ref_date,
            need_backtest=need_backtest,
            now_brt=now_brt,
        )
    except CollectionError as exc:
        logger.error(
            "Coleta de ativo obrigatório falhou. Preservando docs/index.html atual. Detalhe: %s",
            exc,
        )
        return 1
    except Exception as exc:  # noqa: BLE001
        logger.error("Erro inesperado na coleta de dados: %s", exc)
        return 1

    try:
        existing_snapshots = load_snapshots_csv()
        results = run_all_calculations(
            config=config,
            market_data=market_data,
            cached_sequence_stats=cached_seq,
            cached_backtest=cached_backtest,
            snapshots_rows=existing_snapshots,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Erro nos cálculos do modelo: %s", exc)
        return 1

    # Coleta opcional e isolada do BDI Oficial da B3 (cache diário em data/b3_participantes.json)
    b3_oficial = load_b3_cache()
    ultimo_fech_iso = market_data["ibov_ultimo_fechamento_data"]
    contrato_win = results["vencimento"]["contrato"]
    has_oi_delta = bool(b3_oficial and "data_anterior_oi" in b3_oficial)
    if (
        b3_oficial is None
        or not has_oi_delta
        or b3_oficial.get("data_referencia") != ultimo_fech_iso
        or (b3_oficial.get("win_oficial") or {}).get("contrato") != contrato_win
    ):
        fresh_b3 = fetch_b3_official_data(
            contrato_win=contrato_win,
            ref_date_iso=ultimo_fech_iso,
        )
        if fresh_b3 is not None:
            b3_oficial = fresh_b3
            b3_path = save_b3_cache(b3_oficial)
            logger.info(
                "Dados oficiais BDI B3 atualizados (%s): %s",
                b3_oficial["data_referencia"],
                b3_path.name,
            )

    confluencia_fluxo = classify_flow_confluence(
        gap_teorico_pct=results["win"]["gap_teorico_pct"],
        b3_oficial=b3_oficial,
    )

    try:
        if results["sequencias_atualizadas"] or not DEFAULT_SEQ_JSON_PATH.is_file():
            seq_path = save_sequence_cache(results["estudo_sequencias"])
            logger.info("Cache estatístico 10a atualizado: %s", seq_path.name)

        if results["backtest_atualizado"] or (
            results["backtest_estatico"] is not None
            and not DEFAULT_BACKTEST_JSON_PATH.is_file()
        ):
            bt_path = save_backtest_cache(results["backtest_estatico"])
            logger.info("Backtest estático 5a atualizado: %s", bt_path.name)

        csv_path = append_snapshot_csv(results["snapshot_row"])
        beta_sp500 = float(config["referencia_b3"]["beta_sp500"])
        html_path = render_dashboard_html(
            results=results,
            beta_sp500=beta_sp500,
            b3_oficial=b3_oficial,
            confluencia_fluxo=confluencia_fluxo,
        )
        stats_path = render_statistics_html(
            estudo_sequencias=results["estudo_sequencias"],
            backtest_estatico=results["backtest_estatico"],
        )
        guide_path = render_guide_html(beta_sp500=beta_sp500)
    except Exception as exc:  # noqa: BLE001
        logger.error("Erro ao gravar arquivos de saída: %s", exc)
        return 1

    win = results["win"]
    logger.info(
        "Concluído com sucesso | %s | WIN Teórico: %.0f pts | Gap: %+.0f pts | Regime: %s | ER5: %.2f | Arquivos: %s, %s, %s, %s",
        results["vencimento"]["contrato"],
        win["win_teorico_pontos"],
        win["gap_teorico_pontos"],
        results["regime"]["regime_mercado"],
        results["direcionalidade_5d"]["er_5"],
        html_path.name,
        stats_path.name,
        guide_path.name,
        csv_path.name,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
