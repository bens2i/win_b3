"""Orquestrador principal do Monitor Macro WIN (Regime de Amplitude & Volatilidade)."""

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
    is_brazilian_business_day,
    run_all_calculations,
)
from src.collector import (  # noqa: E402
    CollectionError,
    collect_market_data,
    get_brt_tz,
)
from src.config_loader import load_config  # noqa: E402
from src.renderer import (  # noqa: E402
    DEFAULT_AMPLITUDE_JSON_PATH,
    append_snapshot_csv,
    load_amplitude_cache,
    load_snapshots_csv,
    render_dashboard_html,
    save_amplitude_cache,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("monitor_macro_win")

WINDOW_START_BRT = dt_time(8, 0)
WINDOW_END_BRT = dt_time(17, 45)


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

    # Cache diário do estudo de amplitude 10 anos (^BVSP)
    cached_amp = load_amplitude_cache()
    cached_ref_date = cached_amp.get("data_referencia") if cached_amp else None

    try:
        market_data = collect_market_data(
            config=config,
            cached_stats_ref_date=cached_ref_date,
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
            cached_amplitude_stats=cached_amp,
            snapshots_rows=existing_snapshots,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Erro nos cálculos do modelo: %s", exc)
        return 1

    try:
        if results["amplitude_atualizada"] or not DEFAULT_AMPLITUDE_JSON_PATH.is_file():
            amp_path = save_amplitude_cache(results["estudo_amplitude"])
            logger.info("Cache estatístico de amplitude 10a atualizado: %s", amp_path.name)

        csv_path = append_snapshot_csv(results["snapshot_row"])
        beta_sp500 = float(config["referencia_b3"]["beta_sp500"])
        html_path = render_dashboard_html(
            results=results,
            beta_sp500=beta_sp500,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Erro ao gravar arquivos de saída: %s", exc)
        return 1

    win = results["win"]
    reg = results["regime_amplitude"]
    faixa = results["faixa_amplitude"]
    cal = results["calendario"]
    logger.info(
        "Concluído com sucesso | %s | WIN Teórico: %.0f pts | Gap: %+.0f pts | Regime: %s (%d/4) | Faixa P25-P75: %.0f-%.0f pts | Calendário: %s (%d ev) | Arquivos: %s, %s",
        results["vencimento"]["contrato"],
        win["win_teorico_pontos"],
        win["gap_teorico_pontos"],
        reg["regime_amplitude"],
        reg["placar_amplitude"],
        faixa["amplitude_p25_pts"] or 0.0,
        faixa["amplitude_p75_pts"] or 0.0,
        cal["status"],
        len(cal["eventos"]),
        html_path.name,
        csv_path.name,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
