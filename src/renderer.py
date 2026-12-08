"""Renderização do dashboard HTML (Jinja2) e persistência em CSV/JSON."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, select_autoescape

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HTML_PATH = PROJECT_ROOT / "docs" / "index.html"
DEFAULT_GUIDE_HTML_PATH = PROJECT_ROOT / "docs" / "guia.html"
DEFAULT_STATS_HTML_PATH = PROJECT_ROOT / "docs" / "estatisticas.html"
DEFAULT_CSV_PATH = PROJECT_ROOT / "data" / "snapshots.csv"
DEFAULT_SEQ_JSON_PATH = PROJECT_ROOT / "data" / "estatistica_sequencias.json"
DEFAULT_BACKTEST_JSON_PATH = PROJECT_ROOT / "data" / "backtest_modelo.json"
DEFAULT_B3_JSON_PATH = PROJECT_ROOT / "data" / "b3_participantes.json"

SNAPSHOT_COLUMNS = [
    "timestamp_brt",
    "data_pregao",
    "hora_brt",
    "ibov_fechamento",
    "ibov_abertura_real",
    "selic_anual_pct",
    "dias_uteis_venc",
    "basis_pontos",
    "usd_brl_var_pct",
    "ibov_teorico_var_pct",
    "win_teorico_pontos",
    "gap_teorico_pontos",
    "regime_mercado",
    "er_5dias",
    "sequencia_atual",
]


def load_sequence_cache(path: Path | str | None = None) -> dict[str, Any] | None:
    """Lê o cache diário data/estatistica_sequencias.json se existir e for válido."""
    target = Path(path) if path is not None else DEFAULT_SEQ_JSON_PATH
    if not target.is_file():
        return None
    try:
        with target.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and data.get("data_referencia"):
            return data
    except (OSError, json.JSONDecodeError):
        return None
    return None


def save_sequence_cache(
    estudo_sequencias: dict[str, Any],
    path: Path | str | None = None,
) -> Path:
    """Salva o estudo estatístico de 10 anos em data/estatistica_sequencias.json."""
    target = Path(path) if path is not None else DEFAULT_SEQ_JSON_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(estudo_sequencias, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return target


def load_backtest_cache(path: Path | str | None = None) -> dict[str, Any] | None:
    """Lê o backtest estático de 5 anos em data/backtest_modelo.json se existir."""
    target = Path(path) if path is not None else DEFAULT_BACKTEST_JSON_PATH
    if not target.is_file():
        return None
    try:
        with target.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and data.get("resumo_abertura"):
            return data
    except (OSError, json.JSONDecodeError):
        return None
    return None


def save_backtest_cache(
    backtest_data: dict[str, Any],
    path: Path | str | None = None,
) -> Path:
    """Salva o backtest estático de 5 anos em data/backtest_modelo.json."""
    target = Path(path) if path is not None else DEFAULT_BACKTEST_JSON_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(backtest_data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return target


def load_b3_cache(path: Path | str | None = None) -> dict[str, Any] | None:
    """Lê o cache diário oficial do BDI da B3 em data/b3_participantes.json."""
    target = Path(path) if path is not None else DEFAULT_B3_JSON_PATH
    if not target.is_file():
        return None
    try:
        with target.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and data.get("data_referencia"):
            return data
    except (OSError, json.JSONDecodeError):
        return None
    return None


def save_b3_cache(
    b3_data: dict[str, Any],
    path: Path | str | None = None,
) -> Path:
    """Salva os dados oficiais do BDI B3 em data/b3_participantes.json."""
    target = Path(path) if path is not None else DEFAULT_B3_JSON_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(b3_data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return target


def load_snapshots_csv(path: Path | str | None = None) -> list[dict[str, str]]:
    """Carrega o histórico existente de data/snapshots.csv para auditoria."""
    target = Path(path) if path is not None else DEFAULT_CSV_PATH
    if not target.is_file():
        return []
    rows: list[dict[str, str]] = []
    with target.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            rows.append(dict(row))
    return rows


def append_snapshot_csv(
    snapshot_row: dict[str, Any],
    path: Path | str | None = None,
) -> Path:
    """Faz append seguro de uma nova linha em data/snapshots.csv (UTF-8)."""
    target = Path(path) if path is not None else DEFAULT_CSV_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    write_header = not target.is_file() or target.stat().st_size == 0
    ordered_row = {col: snapshot_row.get(col, "") for col in SNAPSHOT_COLUMNS}

    with target.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SNAPSHOT_COLUMNS)
        if write_header:
            writer.writeheader()
        writer.writerow(ordered_row)
    return target


def _fmt_num(val: float | None, decimals: int = 2, signed: bool = False) -> str:
    if val is None:
        return "—"
    fmt = f"{{:+,.{decimals}f}}" if signed else f"{{:,.{decimals}f}}"
    return fmt.format(val).replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_pts(val: float | None, signed: bool = False) -> str:
    return _fmt_num(val, decimals=0, signed=signed)


def _fmt_pct(val: float | None, decimals: int = 2, signed: bool = True) -> str:
    if val is None:
        return "—"
    return f"{_fmt_num(val, decimals=decimals, signed=signed)}%"


def _sign_class(val: float | None) -> str:
    if val is None:
        return "muted"
    if val > 1e-9:
        return "pos"
    if val < -1e-9:
        return "neg"
    return "flat"


DASHBOARD_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="refresh" content="{{ refresh_html_segundos }}">
  <title>Monitor Macro WIN — Abertura Teórica &amp; Regime Estatístico B3</title>
  <style>
    :root {
      --bg: #0b0f17;
      --bg-card: #121826;
      --bg-card-alt: #161e2e;
      --border: #232d42;
      --text: #e6edf7;
      --text-muted: #93a3bc;
      --pos: #22c55e;
      --pos-bg: rgba(34, 197, 94, 0.14);
      --neg: #ef4444;
      --neg-bg: rgba(239, 68, 68, 0.14);
      --warn: #f59e0b;
      --warn-bg: rgba(245, 158, 11, 0.15);
      --info: #38bdf8;
      --info-bg: rgba(56, 189, 248, 0.14);
      --neutral: #94a3b8;
      --neutral-bg: rgba(148, 163, 184, 0.14);
      --radius: 12px;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.45;
      font-variant-numeric: tabular-nums;
      padding: 18px 14px 40px;
    }

    .container {
      max-width: 1320px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    header.topbar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 16px 20px;
      background: linear-gradient(135deg, #121a2b 0%, #0f1624 100%);
      border: 1px solid var(--border);
      border-radius: var(--radius);
    }

    .brand h1 {
      font-size: 1.25rem;
      font-weight: 700;
      letter-spacing: -0.01em;
    }

    .brand p {
      font-size: 0.84rem;
      color: var(--text-muted);
      margin-top: 2px;
    }

    .meta-clock {
      text-align: right;
      font-size: 0.84rem;
      color: var(--text-muted);
    }

    .meta-clock strong {
      color: var(--text);
      font-size: 0.92rem;
    }

    .zone-title {
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.09em;
      color: var(--text-muted);
      font-weight: 700;
      margin-bottom: 10px;
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .zone-title::after {
      content: "";
      flex: 1;
      height: 1px;
      background: var(--border);
    }

    .grid-4 {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 14px;
    }

    .grid-3 {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 14px;
    }

    .grid-2 {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
    }

    .card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 18px;
    }

    .card-label {
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--text-muted);
      font-weight: 600;
    }

    .kpi-value {
      font-size: 1.75rem;
      font-weight: 700;
      margin-top: 6px;
      letter-spacing: -0.02em;
    }

    .kpi-sub {
      font-size: 0.82rem;
      color: var(--text-muted);
      margin-top: 6px;
    }

    .pos { color: var(--pos); }
    .neg { color: var(--neg); }
    .flat, .muted { color: var(--text-muted); }

    .regime-bar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 14px 18px;
      border-radius: var(--radius);
      border: 1px solid var(--border);
      background: var(--bg-card);
    }

    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 700;
      letter-spacing: 0.04em;
    }

    .badge-bull { background: var(--pos-bg); color: var(--pos); border: 1px solid rgba(34, 197, 94, 0.35); }
    .badge-bear { background: var(--neg-bg); color: var(--neg); border: 1px solid rgba(239, 68, 68, 0.35); }
    .badge-danger { background: var(--neg-bg); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.55); }
    .badge-warn { background: var(--warn-bg); color: var(--warn); border: 1px solid rgba(245, 158, 11, 0.4); }
    .badge-neutral { background: var(--neutral-bg); color: var(--neutral); border: 1px solid rgba(148, 163, 184, 0.35); }
    .badge-pre { background: var(--info-bg); color: var(--info); border: 1px solid rgba(56, 189, 248, 0.4); font-size: 0.68rem; padding: 2px 6px; }

    .regime-reason {
      font-size: 0.86rem;
      color: var(--text-muted);
    }

    .milestones-list {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
      margin-top: 10px;
    }

    .milestone-item {
      background: var(--bg-card-alt);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }

    .milestone-name { font-size: 0.84rem; font-weight: 600; }
    .milestone-time { font-size: 0.78rem; color: var(--text-muted); }
    .milestone-status { font-size: 0.76rem; font-weight: 600; text-align: right; }

    .calendar-list {
      margin-top: 10px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .cal-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding: 8px 10px;
      background: var(--bg-card-alt);
      border-radius: 8px;
      border-left: 3px solid var(--warn);
      font-size: 0.83rem;
    }

    .cal-empty {
      margin-top: 10px;
      padding: 12px;
      border-radius: 8px;
      background: var(--bg-card-alt);
      color: var(--text-muted);
      font-size: 0.84rem;
    }

    .stat-row {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      padding: 6px 0;
      border-bottom: 1px solid rgba(35, 45, 66, 0.7);
      font-size: 0.88rem;
    }

    .stat-row:last-child { border-bottom: none; }

    .range-track {
      width: 100%;
      height: 10px;
      background: #1f293d;
      border-radius: 999px;
      overflow: hidden;
      margin: 8px 0 4px;
      position: relative;
    }

    .range-fill {
      height: 100%;
      background: linear-gradient(90deg, var(--neg), var(--warn), var(--pos));
      border-radius: 999px;
    }

    .prob-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
      margin-top: 12px;
    }

    .prob-box {
      background: var(--bg-card-alt);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px;
      text-align: center;
    }

    .prob-box .val {
      font-size: 1.25rem;
      font-weight: 700;
      margin-top: 4px;
    }

    .prob-box .lbl {
      font-size: 0.74rem;
      color: var(--text-muted);
      text-transform: uppercase;
    }

    .prob-bar-stack {
      display: flex;
      height: 10px;
      border-radius: 999px;
      overflow: hidden;
      margin-top: 12px;
      background: #1f293d;
    }

    .prob-seg-alta { background: var(--pos); }
    .prob-seg-lat { background: var(--warn); }
    .prob-seg-queda { background: var(--neg); }

    .table-wrap {
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      margin-top: 10px;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.85rem;
      min-width: 720px;
    }

    th, td {
      padding: 10px 10px;
      text-align: right;
      border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }

    th {
      font-size: 0.73rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--text-muted);
      font-weight: 600;
      background: var(--bg-card-alt);
    }

    th:first-child, td:first-child { text-align: left; }

    tbody tr:hover { background: rgba(255, 255, 255, 0.025); }

    tfoot td {
      font-weight: 700;
      border-top: 2px solid var(--border);
      border-bottom: none;
      background: var(--bg-card-alt);
    }

    .ticker-sub {
      display: block;
      font-size: 0.74rem;
      color: var(--text-muted);
    }

    footer {
      margin-top: 10px;
      padding: 16px 18px;
      border-top: 1px solid var(--border);
      text-align: center;
      font-size: 0.8rem;
      color: var(--text-muted);
    }

    footer .legal {
      color: #cbd5e1;
      font-weight: 500;
      margin-bottom: 4px;
    }

    @media (max-width: 1024px) {
      .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .grid-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .grid-2 { grid-template-columns: 1fr; }
    }

    .btn-guide {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 14px;
      border-radius: 8px;
      background: var(--info-bg);
      color: var(--info);
      border: 1px solid rgba(56, 189, 248, 0.4);
      text-decoration: none;
      font-size: 0.84rem;
      font-weight: 600;
      transition: background 0.15s ease, border-color 0.15s ease;
    }

    .btn-guide:hover {
      background: rgba(56, 189, 248, 0.24);
      border-color: rgba(56, 189, 248, 0.7);
    }

    .expectation-hero {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 14px;
      padding: 16px 20px;
      border-radius: var(--radius);
      border: 1px solid var(--border);
      background: linear-gradient(135deg, #141c2f 0%, #101726 100%);
      margin-bottom: 14px;
    }

    .expectation-hero.hero-bull { border-left: 4px solid var(--pos); }
    .expectation-hero.hero-bear { border-left: 4px solid var(--neg); }
    .expectation-hero.hero-neutral { border-left: 4px solid var(--neutral); }

    .expectation-title {
      font-size: 1.32rem;
      font-weight: 800;
      letter-spacing: -0.01em;
      margin-top: 3px;
    }

    .intensity-bars {
      display: inline-flex;
      align-items: flex-end;
      gap: 4px;
      vertical-align: middle;
      margin-left: 6px;
    }

    .intensity-bars span {
      width: 6px;
      border-radius: 2px;
      background: #28344d;
      display: inline-block;
    }

    .intensity-bars span.on-bull { background: var(--pos); }
    .intensity-bars span.on-bear { background: var(--neg); }
    .intensity-bars span.on-neutral { background: var(--warn); }

    .confluence-box {
      width: 100%;
      margin-top: 10px;
      padding-top: 12px;
      border-top: 1px solid rgba(35, 45, 66, 0.85);
      display: flex;
      flex-direction: column;
      gap: 6px;
    }

    .factor-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 2px;
    }

    .factor-pill {
      font-size: 0.74rem;
      padding: 2px 8px;
      border-radius: 6px;
      background: var(--bg-card-alt);
      border: 1px solid var(--border);
      color: #cbd5e1;
    }

    .closed-banner {
      margin-top: 10px;
      padding: 10px 12px;
      border-radius: 8px;
      background: var(--warn-bg);
      border: 1px solid rgba(245, 158, 11, 0.4);
      color: #fcd34d;
      font-size: 0.84rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 6px;
    }

    .guide-cta {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 14px;
    }

    .guide-cta p {
      font-size: 0.86rem;
      color: var(--text-muted);
      margin-top: 4px;
      max-width: 820px;
    }

    @media (max-width: 640px) {
      .grid-4, .grid-3, .milestones-list, .prob-grid { grid-template-columns: 1fr; }
      .meta-clock { text-align: left; }
      .kpi-value { font-size: 1.5rem; }
    }
  </style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <div class="brand">
        <h1>Monitor Macro &amp; Abertura Teórica — Mini-Índice B3 ({{ vencimento.contrato }})</h1>
        <p>Paridade ADR/EWZ + S&amp;P 500 (&beta;={{ "%.2f"|format(beta_sp500) }}) + Carrego Selic + Regime Estatístico 10 Anos</p>
      </div>
      <div style="display: flex; align-items: center; gap: 14px; flex-wrap: wrap;">
        <div class="meta-clock">
          <div>
            Última atualização (BRT): <strong>{{ clock.timestamp_brt_str }}</strong>
            <span id="freshness-badge" class="badge badge-neutral" style="margin-left: 6px; vertical-align: middle;">calculando...</span>
          </div>
          <div>Próxima atualização prevista: <strong style="color: var(--info);">{{ clock.proxima_atualizacao_str }}</strong> <span style="font-size: 0.74rem;">(sujeita à fila do GitHub)</span></div>
          <div>Relógio local: <strong id="live-brt-clock">--:--:--</strong> &bull; Recarrega página em <span id="refresh-countdown">{{ refresh_html_segundos }}s</span></div>
          <div style="font-size: 0.74rem; margin-top: 2px;">Cotações Yahoo Finance (atraso de até 15 min na B3/futuros) &amp; BCB</div>
        </div>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <a class="btn-guide" href="estatisticas.html">Estatísticas 10a &amp; Backtest</a>
          <a class="btn-guide" href="guia.html">Guia &amp; Metodologia &rarr;</a>
        </div>
      </div>
    </header>

    <!-- ZONA 1: DECISÃO RÁPIDA -->
    <section>
      <div class="zone-title">Zona 1 — Decisão Rápida, Saída do Modelo &amp; Relógio Operacional</div>

      <div class="expectation-hero hero-{{ expectativa_abertura.cor }}">
        <div>
          <div class="card-label">Saída do Modelo — Expectativa de Abertura ({{ vencimento.contrato }})</div>
          <div class="expectation-title {{ 'pos' if expectativa_abertura.cor == 'bull' else ('neg' if expectativa_abertura.cor == 'bear' else '') }}">
            {{ expectativa_abertura.rotulo }}
            <span class="badge badge-{{ expectativa_abertura.cor }}" style="vertical-align: middle; margin-left: 6px;">
              INTENSIDADE: {{ expectativa_abertura.intensidade }}
            </span>
            <span class="intensity-bars" title="Nível de intensidade {{ expectativa_abertura.nivel }}/4 ({{ expectativa_abertura.faixa_texto }})">
              <span style="height: 8px;" class="{{ 'on-' ~ expectativa_abertura.cor if expectativa_abertura.nivel >= 1 else '' }}"></span>
              <span style="height: 12px;" class="{{ 'on-' ~ expectativa_abertura.cor if expectativa_abertura.nivel >= 2 else '' }}"></span>
              <span style="height: 16px;" class="{{ 'on-' ~ expectativa_abertura.cor if expectativa_abertura.nivel >= 3 else '' }}"></span>
              <span style="height: 20px;" class="{{ 'on-' ~ expectativa_abertura.cor if expectativa_abertura.nivel >= 4 else '' }}"></span>
            </span>
          </div>
          <div class="kpi-sub" style="margin-top: 4px;">
            {{ expectativa_abertura.interpretacao }}
          </div>
          <div class="kpi-sub" style="margin-top: 4px; color: #94a3b8; font-size: 0.78rem;">
            O viés, a intensidade e o WIN Teórico são atualizados dinamicamente a cada execução conforme a movimentação dos 9 ativos que compõem o modelo (ADRs, EWZ, S&amp;P 500, Europa, Ásia e USD/BRL), podendo mudar ao longo da pré-abertura e do pregão.
          </div>
        </div>
        <div style="text-align: right; font-size: 0.84rem; color: var(--text-muted);">
          <div>
            Gap: <strong class="{{ win.gap_teorico_pontos | sign_class }}">{{ win.gap_teorico_pontos | fmt_pts(True) }} pts ({{ win.gap_teorico_pct | fmt_pct }})</strong>
            {% if expectativa_abertura.gap_pct_atr14 is not none %}
              &bull; <strong>{{ expectativa_abertura.gap_pct_atr14 | fmt_num(1) }}%</strong> do ATR₁₄
            {% endif %}
          </div>
          {% if expectativa_abertura.acerto_historico_faixa_pct is not none %}
            <div style="margin-top: 4px;">
              Acerto histórico nesta faixa ({{ expectativa_abertura.faixa_texto }}):
              <strong style="color: var(--text);">{{ expectativa_abertura.acerto_historico_faixa_pct | fmt_num(1) }}%</strong>
              ({{ expectativa_abertura.amostra_faixa }} pregões em 5a)
            </div>
          {% endif %}
        </div>

        {% if confluencia_fluxo %}
          <div class="confluence-box">
            <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
              <span class="card-label" style="margin: 0;">Confluência B3 (Open Interest + DI1 de D-1):</span>
              <span class="badge badge-{{ confluencia_fluxo.cor }}">{{ confluencia_fluxo.cenario }}</span>
              <span style="font-size: 0.78rem; color: var(--text-muted);">{{ confluencia_fluxo.leitura_oi }}</span>
            </div>
            <div style="font-size: 0.84rem; color: #cbd5e1;">
              {{ confluencia_fluxo.nota_explicativa }}
            </div>
            <div class="factor-pills">
              {% for f in confluencia_fluxo.fatores %}
                <span class="factor-pill">{{ f }}</span>
              {% endfor %}
              <span class="factor-pill" style="color: var(--text-muted);">Heurística de microestrutura (Ref. BDI {{ confluencia_fluxo.data_referencia }})</span>
            </div>
          </div>
        {% endif %}
      </div>

      <div class="grid-4">
        <div class="card">
          <div style="display: flex; justify-content: space-between; align-items: center; gap: 6px; flex-wrap: wrap;">
            <div class="card-label">WIN Abertura Teórica ({{ vencimento.contrato }})</div>
            <span class="badge badge-pre" title="Horário do último recálculo do WIN Teórico">{{ clock.timestamp_brt_curto }}</span>
          </div>
          <div class="kpi-value">{{ win.win_teorico_pontos | fmt_pts }} pts</div>
          <div class="kpi-sub">
            IBOV Teórico: <strong>{{ win.ibov_teorico_pontos | fmt_pts }}</strong> ({{ win.ibov_teorico_var_pct | fmt_pct }})<br>
            Ref. Fechamento IBOV: {{ win.ibov_fechamento | fmt_pts }} pts &bull; <span id="win-age-inline">recém-atualizado</span>
          </div>
        </div>

        <div class="card">
          <div class="card-label">Gap Teórico Esperado</div>
          <div class="kpi-value {{ win.gap_teorico_pontos | sign_class }}">
            {{ win.gap_teorico_pontos | fmt_pts(True) }} pts
          </div>
          <div class="kpi-sub">
            Variação sobre WIN Ref.: <strong class="{{ win.gap_teorico_pct | sign_class }}">{{ win.gap_teorico_pct | fmt_pct }}</strong><br>
            WIN Referência (IBOV + Basis): {{ win.win_referencia_pontos | fmt_pts }} pts
          </div>
        </div>

        <div class="card">
          <div class="card-label">Carrego Real Calculado (Basis)</div>
          <div class="kpi-value">+{{ win.basis_pontos | fmt_pts }} pts</div>
          <div class="kpi-sub">
            Selic: <strong>{{ selic_anual_pct | fmt_num(2) }}% a.a.</strong> ({{ selic_fonte }})<br>
            DU até {{ vencimento.data_vencimento or "venc." }}: <strong>{{ vencimento.dias_uteis }} DU</strong>
          </div>
        </div>

        <div class="card">
          <div class="card-label">Câmbio USD/BRL</div>
          <div class="kpi-value {{ win.usd_brl_var_pct | sign_class }}">
            {{ win.usd_brl_var_pct | fmt_pct }}
          </div>
          <div class="kpi-sub">
            Atual: <strong>R$ {{ win.usd_brl_atual | fmt_num(4) }}</strong> (Fech.: R$ {{ win.usd_brl_fechamento | fmt_num(4) }})<br>
            Sessão 24h: {{ dolar.sessao_atual_min | fmt_num(4) }} – {{ dolar.sessao_atual_max | fmt_num(4) }}
          </div>
        </div>
      </div>

      <div class="regime-bar" style="margin-top: 14px;">
        <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;">
          <span class="badge badge-{{ regime.cor }}">{{ regime.regime_mercado }}</span>
          <span class="regime-reason">{{ regime.motivo }}</span>
        </div>
        <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
          {% if regime.alerta_vix %}
            <span class="badge badge-danger">ALERTA VIX ATIVO</span>
          {% else %}
            <span class="badge badge-neutral">VIX Sob Controle</span>
          {% endif %}
          {% if vix_indicator and vix_indicator.disponivel %}
            <span class="regime-reason">
              ^VIX: <strong>{{ vix_indicator.preco_atual | fmt_num(2) }}</strong>
              (<span class="{{ vix_indicator.var_pct | sign_class }}">{{ vix_indicator.var_pct | fmt_pct }}</span>)
            </span>
          {% endif %}
        </div>
      </div>

      <div class="grid-2" style="margin-top: 14px;">
        <div class="card">
          <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;">
            <div class="card-label">Relógio Operacional (Horários Críticos BRT)</div>
            {% if clock.mercado_fechado %}
              <span class="badge badge-warn">MERCADO B3 FECHADO</span>
            {% else %}
              <span class="badge badge-bull">DIA ÚTIL B3</span>
            {% endif %}
          </div>
          {% if clock.mercado_fechado %}
            <div class="closed-banner">
              <strong>Mercado fechado ({{ clock.motivo_fechamento }})</strong>
              <span>Próximo pregão: <strong>{{ clock.proximo_pregao_str }}</strong></span>
            </div>
          {% endif %}
          <div class="milestones-list">
            {% for m in clock.marcos %}
              <div class="milestone-item">
                <div>
                  <div class="milestone-name">{{ m.nome }}</div>
                  <div class="milestone-time">{{ m.hora_brt }} BRT</div>
                </div>
                <div class="milestone-status {{ 'pos' if m.status == 'AGUARDANDO' else 'muted' }}">
                  {{ m.contagem }}
                </div>
              </div>
            {% endfor %}
          </div>
        </div>

        <div class="card">
          <div class="card-label">Calendário Econômico — Alto Impacto (EUA / Brasil)</div>
          {% if calendario.eventos %}
            <div class="calendar-list">
              {% for ev in calendario.eventos %}
                <div class="cal-item">
                  <div>
                    <strong>{{ ev.hora_brt }}</strong> &bull;
                    <span class="badge badge-warn">{{ ev.pais }}</span>
                    <span>{{ ev.evento }}</span>
                  </div>
                  <div class="muted" style="font-size: 0.78rem;">
                    Prev: {{ ev.previsao }} | Ant: {{ ev.anterior }}
                  </div>
                </div>
              {% endfor %}
            </div>
          {% else %}
            <div class="cal-empty">{{ calendario.mensagem }}</div>
          {% endif %}
        </div>
      </div>
    </section>

    <!-- ZONA 2: CONTEXTO ESTATÍSTICO, FORÇA SETORIAL & LIQUIDEZ -->
    <section>
      <div class="zone-title">Zona 2 — Contexto Estatístico, Força Setorial &amp; Níveis de Liquidez</div>

      <div class="grid-2">
        <div class="card">
          <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;">
            <div class="card-label">Direcionalidade dos Últimos 5 Pregões (^BVSP)</div>
            <span class="badge {{ 'badge-bull' if direcionalidade_5d.regime_5d == 'MUITO DIRECIONAL' else ('badge-warn' if direcionalidade_5d.regime_5d == 'MODERADO' else 'badge-neutral') }}">
              {{ direcionalidade_5d.regime_5d }}
            </span>
          </div>

          <div style="margin-top: 12px;">
            <div class="stat-row">
              <span class="muted">Razão de Eficiência de Kaufman (ER₅)</span>
              <strong>{{ direcionalidade_5d.er_5 | fmt_num(2) }}</strong>
            </div>
            <div class="stat-row">
              <span class="muted">Placar 5D</span>
              <strong>{{ direcionalidade_5d.placar_texto }}</strong>
            </div>
            <div class="stat-row">
              <span class="muted">Retorno Acumulado 5D</span>
              <strong class="{{ direcionalidade_5d.retorno_5d_pct | sign_class }}">{{ direcionalidade_5d.retorno_5d_pct | fmt_pct }}</strong>
            </div>
            <div class="stat-row">
              <span class="muted">Range 5D (Mín – Máx)</span>
              <strong>{{ direcionalidade_5d.min_5d | fmt_pts }} – {{ direcionalidade_5d.max_5d | fmt_pts }} ({{ direcionalidade_5d.range_5d_pontos | fmt_pts }} pts)</strong>
            </div>
          </div>

          <div style="margin-top: 10px;">
            <div style="display: flex; justify-content: space-between; font-size: 0.8rem; color: var(--text-muted);">
              <span>Posição do fechamento no Range 5D</span>
              <strong>{{ direcionalidade_5d.posicao_no_range_pct | fmt_num(1) }}%</strong>
            </div>
            <div class="range-track">
              <div class="range-fill" style="width: {{ [0, [100, direcionalidade_5d.posicao_no_range_pct]|min]|max }}%;"></div>
            </div>
          </div>

          {% if estudo_sequencias.matrizes_5d and estudo_sequencias.matrizes_5d.resumo_atual_range %}
            {% set rr = estudo_sequencias.matrizes_5d.resumo_atual_range %}
            <div class="kpi-sub" style="margin-top: 10px; padding-top: 10px; border-top: 1px solid rgba(35, 45, 66, 0.7);">
              <strong>Histórico 10a — faixa {{ rr.faixa }} ({{ rr.amostra }} obs.):</strong>
              D+1 Alta <span class="pos">{{ rr.prob_alta_pct | fmt_num(1) }}%</span> / Queda <span class="neg">{{ rr.prob_queda_pct | fmt_num(1) }}%</span>
              &bull; Ret. médio: D+1 <strong class="{{ rr.retorno_medio_d1_pct | sign_class }}">{{ rr.retorno_medio_d1_pct | fmt_pct }}</strong>
              | D+3 <strong class="{{ rr.retorno_medio_d3_pct | sign_class }}">{{ rr.retorno_medio_d3_pct | fmt_pct }}</strong>
              | D+5 <strong class="{{ rr.retorno_medio_d5_pct | sign_class }}">{{ rr.retorno_medio_d5_pct | fmt_pct }}</strong>
            </div>
          {% endif %}
          <div style="margin-top: 10px;">
            <a href="estatisticas.html" style="color: var(--info); font-size: 0.83rem; font-weight: 600; text-decoration: none;">
              Ver matrizes completas 10 anos (ER₅, Range 5D, Placar e Sequências) &rarr;
            </a>
          </div>
        </div>

        <div class="card">
          <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;">
            <div class="card-label">Estudo Estatístico Adaptativo de Sequências (D+1 — 10 Anos ^BVSP)</div>
            <span class="badge badge-neutral">{{ estudo_sequencias.sequencia_atual_label }}</span>
          </div>

          <p style="font-size: 0.85rem; color: #cbd5e1; margin-top: 10px;">
            {{ estudo_sequencias.descricao_janela }}
          </p>

          <div class="prob-grid">
            <div class="prob-box">
              <div class="lbl">Alta (D+1)</div>
              <div class="val pos">{{ estudo_sequencias.prob_alta_pct | fmt_num(1) }}%</div>
            </div>
            <div class="prob-box">
              <div class="lbl">Lateral (D+1)</div>
              <div class="val" style="color: var(--warn);">{{ estudo_sequencias.prob_lateral_pct | fmt_num(1) }}%</div>
            </div>
            <div class="prob-box">
              <div class="lbl">Queda (D+1)</div>
              <div class="val neg">{{ estudo_sequencias.prob_queda_pct | fmt_num(1) }}%</div>
            </div>
          </div>

          <div class="prob-bar-stack" title="Distribuição histórica de D+1">
            <div class="prob-seg-alta" style="width: {{ estudo_sequencias.prob_alta_pct }}%;"></div>
            <div class="prob-seg-lat" style="width: {{ estudo_sequencias.prob_lateral_pct }}%;"></div>
            <div class="prob-seg-queda" style="width: {{ estudo_sequencias.prob_queda_pct }}%;"></div>
          </div>

          <div class="kpi-sub" style="margin-top: 10px;">
            Retorno médio D+1:
            <strong class="{{ estudo_sequencias.retorno_medio_d1_pct | sign_class }}">{{ estudo_sequencias.retorno_medio_d1_pct | fmt_pct }}</strong>
            &bull; Amostra: <strong>{{ estudo_sequencias.amostra_ocorrencias }} ocorrências</strong>
            ({{ estudo_sequencias.total_pregoes_analisados }} pregões até {{ estudo_sequencias.data_referencia }})
            {% if estudo_sequencias.match_exato %}
              <br>Match exato de intensidade ({{ estudo_sequencias.match_exato.amostra_ocorrencias }} obs.):
              Alta {{ estudo_sequencias.match_exato.prob_alta_pct | fmt_num(1) }}% |
              Lateral {{ estudo_sequencias.match_exato.prob_lateral_pct | fmt_num(1) }}% |
              Queda {{ estudo_sequencias.match_exato.prob_queda_pct | fmt_num(1) }}%
              (Ret. médio {{ estudo_sequencias.match_exato.retorno_medio_d1_pct | fmt_pct }})
            {% endif %}
          </div>
        </div>
      </div>

      <!-- Força Relativa Setorial -->
      <div class="grid-3" style="margin-top: 14px;">
        {% for nome_setor in ["Commodities", "Bancos", "Externo"] %}
          {% set s = setores[nome_setor] %}
          <div class="card">
            <div class="card-label">Força Setorial — {{ s.setor }} (Peso {{ s.peso_total_pct | fmt_num(0) }}%)</div>
            <div class="kpi-value {{ s.var_ponderada_pct | sign_class }}">{{ s.var_ponderada_pct | fmt_pct }}</div>
            <div class="kpi-sub">
              Impacto no WIN: <strong class="{{ s.impacto_pontos | sign_class }}">{{ s.impacto_pontos | fmt_pts(True) }} pts</strong><br>
              Composição: {{ s.ativos | join(", ") }}
            </div>
          </div>
        {% endfor %}
      </div>

      <!-- Tabela Completa de Componentes do WIN -->
      <div class="card" style="margin-top: 14px;">
        <div class="card-label">Componentes do Modelo Teórico — Preços, Paridade Cambial &amp; Níveis de Liquidez</div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ativo</th>
                <th>Setor</th>
                <th>Peso</th>
                <th>Preço Atual</th>
                <th>Var. Ativo</th>
                <th>Var. Ajust. (BRL/&beta;)</th>
                <th>Máx / Mín Sessão Atual</th>
                <th>Máx / Mín Dia Anterior</th>
                <th>Impacto WIN</th>
              </tr>
            </thead>
            <tbody>
              {% for a in win.resultados_ativos %}
                <tr>
                  <td>
                    <strong>{{ a.nome }}</strong>
                    {% if a.fonte_preco == "PRE" %}
                      <span class="badge badge-pre">PRE</span>
                    {% endif %}
                    <span class="ticker-sub">{{ a.ticker }}</span>
                  </td>
                  <td>{{ a.setor }}</td>
                  <td>{{ (a.peso * 100) | fmt_num(0) }}%</td>
                  <td>{{ a.preco_atual | fmt_num(2) }}</td>
                  <td class="{{ a.var_pct | sign_class }}">{{ a.var_pct | fmt_pct }}</td>
                  <td class="{{ a.var_ajustada_pct | sign_class }}"><strong>{{ a.var_ajustada_pct | fmt_pct }}</strong></td>
                  <td>{{ a.sessao_atual_max | fmt_num(2) }} / {{ a.sessao_atual_min | fmt_num(2) }}</td>
                  <td>{{ a.dia_anterior_max | fmt_num(2) }} / {{ a.dia_anterior_min | fmt_num(2) }}</td>
                  <td class="{{ a.impacto_pontos | sign_class }}"><strong>{{ a.impacto_pontos | fmt_pts(True) }} pts</strong></td>
                </tr>
              {% endfor %}
            </tbody>
            <tfoot>
              <tr>
                <td colspan="2">Total Ponderado (Soma dos Impactos)</td>
                <td>100%</td>
                <td colspan="2">IBOV Teórico: {{ win.ibov_teorico_pontos | fmt_pts }}</td>
                <td class="{{ win.ibov_teorico_var_pct | sign_class }}">{{ win.ibov_teorico_var_pct | fmt_pct }}</td>
                <td colspan="2">Basis: +{{ win.basis_pontos | fmt_pts }} pts</td>
                <td class="{{ win.gap_teorico_pontos | sign_class }}">{{ win.gap_teorico_pontos | fmt_pts(True) }} pts</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </div>

      <!-- Indicadores Globais de Contexto & Referências ATR B3 -->
      <div class="grid-2" style="margin-top: 14px;">
        <div class="card">
          <div class="card-label">Indicadores Globais de Contexto (Futuros 24h &amp; Risco)</div>
          <div class="table-wrap">
            <table style="min-width: 520px;">
              <thead>
                <tr>
                  <th>Indicador</th>
                  <th>Atual</th>
                  <th>Var. %</th>
                  <th>Sessão 24h (Máx / Mín)</th>
                  <th>Dia Ant. (Máx / Mín)</th>
                </tr>
              </thead>
              <tbody>
                {% for c in contexto %}
                  <tr>
                    <td>
                      <strong>{{ c.nome }}</strong>
                      <span class="ticker-sub">{{ c.ticker }} &bull; {{ c.setor }}</span>
                    </td>
                    {% if c.disponivel %}
                      <td>{{ c.preco_atual | fmt_num(2) }}</td>
                      <td class="{{ c.var_pct | sign_class }}"><strong>{{ c.var_pct | fmt_pct }}</strong></td>
                      <td>{{ c.sessao_atual_max | fmt_num(2) }} / {{ c.sessao_atual_min | fmt_num(2) }}</td>
                      <td>{{ c.dia_anterior_max | fmt_num(2) }} / {{ c.dia_anterior_min | fmt_num(2) }}</td>
                    {% else %}
                      <td colspan="4" class="muted">Indisponível no momento</td>
                    {% endif %}
                  </tr>
                {% endfor %}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-label">Referências B3 (^BVSP &amp; EWZ) — Extremos &amp; ATR (5 / 14 Dias)</div>
          <div class="table-wrap">
            <table style="min-width: 480px;">
              <thead>
                <tr>
                  <th>Referência</th>
                  <th>Fech. Ant.</th>
                  <th>Máx / Mín Ant.</th>
                  <th>ATR 5D</th>
                  <th>ATR 14D</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><strong>Ibovespa</strong><span class="ticker-sub">^BVSP</span></td>
                  <td>{{ atr_ibov.ultimo_fechamento | fmt_pts }}</td>
                  <td>{{ atr_ibov.ultima_maxima | fmt_pts }} / {{ atr_ibov.ultima_minima | fmt_pts }}</td>
                  <td>
                    <strong>{{ atr_ibov.atr_5 | fmt_pts }} pts</strong>
                    <span class="ticker-sub">{{ atr_ibov.atr_5_pct | fmt_num(2) }}%</span>
                  </td>
                  <td>
                    <strong>{{ atr_ibov.atr_14 | fmt_pts }} pts</strong>
                    <span class="ticker-sub">{{ atr_ibov.atr_14_pct | fmt_num(2) }}%</span>
                  </td>
                </tr>
                <tr>
                  <td><strong>MSCI Brazil ETF</strong><span class="ticker-sub">EWZ</span></td>
                  <td>US$ {{ atr_ewz.ultimo_fechamento | fmt_num(2) }}</td>
                  <td>{{ atr_ewz.ultima_maxima | fmt_num(2) }} / {{ atr_ewz.ultima_minima | fmt_num(2) }}</td>
                  <td>
                    <strong>US$ {{ atr_ewz.atr_5 | fmt_num(2) }}</strong>
                    <span class="ticker-sub">{{ atr_ewz.atr_5_pct | fmt_num(2) }}%</span>
                  </td>
                  <td>
                    <strong>US$ {{ atr_ewz.atr_14 | fmt_num(2) }}</strong>
                    <span class="ticker-sub">{{ atr_ewz.atr_14_pct | fmt_num(2) }}%</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          {% if b3_oficial and b3_oficial.win_oficial %}
            {% set wo = b3_oficial.win_oficial %}
            <div class="kpi-sub" style="margin-top: 12px; padding-top: 10px; border-top: 1px solid rgba(35, 45, 66, 0.7);">
              <strong>Ajuste Oficial B3 — {{ wo.contrato }} ({{ b3_oficial.data_referencia }}):</strong>
              Ajuste <strong>{{ wo.ajuste | fmt_pts }} pts</strong>
              (<span class="{{ wo.variacao_pts | sign_class }}">{{ wo.variacao_pts | fmt_pts(True) }} pts</span>)
              &bull; Fech.: {{ wo.fechamento | fmt_pts }}
              &bull; Máx/Mín: {{ wo.maxima | fmt_pts }} / {{ wo.minima | fmt_pts }}
            </div>
          {% endif %}
        </div>
      </div>

      <!-- Contratos em Aberto (Tríade B3) & DI Futuro (Oficial BDI B3) -->
      {% if b3_oficial %}
        <div class="grid-2" style="margin-top: 14px;">
          <div class="card">
            <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;">
              <div class="card-label">Contratos em Aberto — Tríade de Derivativos B3 (Oficial BDI)</div>
              <span class="badge badge-neutral">Ref. {{ b3_oficial.data_referencia }}</span>
            </div>
            <div class="table-wrap">
              <table style="min-width: 480px;">
                <thead>
                  <tr>
                    <th>Mercado Futuro</th>
                    <th>Em Aberto (Eq. Mini)</th>
                    <th>&Delta; vs D-2</th>
                    <th>Valor Ref. (R$ bi)</th>
                  </tr>
                </thead>
                <tbody>
                  {% for t in b3_oficial.triade_aberto %}
                    <tr>
                      <td>
                        <strong>{{ t.ativo }}</strong>
                        <span class="ticker-sub">{{ t.detalhe }}</span>
                      </td>
                      <td><strong>{{ t.contratos_eq_mini | fmt_pts }}</strong></td>
                      <td class="{{ t.delta_pct | sign_class }}">
                        {% if t.delta_pct is not none %}
                          <strong>{{ t.delta_pct | fmt_pct }}</strong>
                          <span class="ticker-sub">{{ t.delta_contratos | fmt_pts(True) }}</span>
                        {% else %}
                          —
                        {% endif %}
                      </td>
                      <td>R$ {{ t.valor_bi_brl | fmt_num(1) }} bi</td>
                    </tr>
                  {% endfor %}
                </tbody>
              </table>
            </div>
            <div class="kpi-sub" style="margin-top: 8px;">
              Fonte: BDI Oficial B3 (<code>AnalyticalFramework2</code> — 1 IND = 5 WIN; 1 DOL = 5 WDO).
            </div>
          </div>

          <div class="card">
            <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;">
              <div class="card-label">Juros Futuro — Curva DI1 (Ajuste Oficial B3)</div>
              <span class="badge badge-neutral">Ref. {{ b3_oficial.data_referencia }}</span>
            </div>
            {% if b3_oficial.di_futuros %}
              <div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-top: 12px;">
                {% for di in b3_oficial.di_futuros %}
                  <div class="prob-box" style="padding: 12px 10px;">
                    <div class="lbl">{{ di.contrato }} ({{ di.prazo }})</div>
                    <div class="val" style="font-size: 1.25rem;">{{ di.taxa_ajuste_pct | fmt_num(2) }}%</div>
                    <div class="kpi-sub {{ di.oscilacao_pct | sign_class }}" style="margin-top: 4px; font-size: 0.78rem;">
                      {{ di.oscilacao_pct | fmt_pct }}<br>Fech. {{ di.taxa_fechamento_pct | fmt_num(2) }}%
                    </div>
                  </div>
                {% endfor %}
              </div>
              <div class="kpi-sub" style="margin-top: 12px;">
                Abertura da curva de juros (DI1 subindo) tende a pressionar Bancos, Varejo e Utilities; fechamento da curva (DI1 caindo) tende a aliviar o Ibovespa. Fonte: BDI Oficial B3 (<code>ConsolidatedTradesDerivatives</code>).
              </div>
            {% else %}
              <div class="cal-empty">Curva DI1 indisponível no BDI de hoje.</div>
            {% endif %}
          </div>
        </div>
      {% endif %}
    </section>

    <!-- ZONA 3: AUDITORIA DE ACURÁCIA -->
    <section>
      <div class="zone-title">Zona 3 — Auditoria de Acurácia do Modelo (Dia a Dia AO VIVO + Referência Backtest 5 Anos)</div>
      <div class="card">
        {% if backtest_estatico %}
          {% set b_ab = backtest_estatico.resumo_abertura %}
          {% set b_in = backtest_estatico.resumo_intraday %}
          <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; padding: 12px 14px; border-radius: 8px; background: var(--bg-card-alt); border: 1px solid var(--border); margin-bottom: 14px;">
            <div style="font-size: 0.86rem;">
              <div style="color: var(--text-muted); font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.06em; font-weight: 600;">
                Referência Estática — Backtest Histórico ({{ backtest_estatico.total_pregoes }} pregões | {{ backtest_estatico.periodo_inicio }} a {{ backtest_estatico.periodo_fim }})
              </div>
              <div style="margin-top: 4px; display: flex; gap: 16px; flex-wrap: wrap;">
                <span>Acerto Direcional (Abertura): <strong class="pos">{{ b_ab.acerto_direcional_geral_pct | fmt_num(1) }}%</strong></span>
                <span>Gaps Relevantes (&ge;0,50%): <strong class="pos">{{ b_ab.acerto_gaps_relevantes_pct | fmt_num(1) }}%</strong> ({{ b_ab.n_gaps_relevantes }} pregões)</span>
                <span title="Taxa de acerto direcional quando B3 e NYSE estão abertas simultaneamente (fechamento completo dos ativos vs. ^BVSP)">Liquidez Plena (Pregão Aberto): <strong>{{ b_in.acerto_direcional_geral_pct | fmt_num(1) }}%</strong></span>
                <span title="Mean Absolute Error (Erro Médio Absoluto): distância média, em módulo, entre o previsto e o realizado">Erro Médio (MAE): <strong>{{ b_ab.mae_pct | fmt_num(2) }}%</strong></span>
              </div>
            </div>
            <a class="btn-guide" href="estatisticas.html#backtest">Ver Backtest Completo &rarr;</a>
          </div>
        {% endif %}

        <div class="card-label" style="margin-bottom: 8px;">Auditoria Diária AO VIVO (Últimos 5 Pregões — Último Snapshot Pré-Abertura 07h30–08h59 BRT vs. ^BVSP)</div>
        {% if auditoria.registros %}
          <div style="display: flex; gap: 20px; flex-wrap: wrap; margin-bottom: 10px; font-size: 0.88rem;">
            <div>Pregões auditados ao vivo: <strong>{{ auditoria.total_auditado }}</strong></div>
            <div>Erro Médio Absoluto (MAE): <strong>{{ auditoria.erro_medio_abs_pontos | fmt_pts }} pts</strong></div>
            <div>Acerto Direcional: <strong>{{ auditoria.taxa_acerto_direcao_pct | fmt_num(1) }}%</strong></div>
          </div>
          <div class="table-wrap">
            <table style="min-width: 620px;">
              <thead>
                <tr>
                  <th>Pregão</th>
                  <th>Snapshot</th>
                  <th>IBOV Teórico (Pré-Abertura)</th>
                  <th>IBOV Abertura Real</th>
                  <th>Erro (Pts)</th>
                  <th>Erro (%)</th>
                  <th>Direção</th>
                </tr>
              </thead>
              <tbody>
                {% for r in auditoria.registros %}
                  <tr>
                    <td><strong>{{ r.data_pregao }}</strong></td>
                    <td>{{ r.hora_projecao }}</td>
                    <td>{{ r.ibov_teorico | fmt_pts }}</td>
                    <td>{{ r.ibov_abertura_real | fmt_pts }}</td>
                    <td class="{{ r.erro_pontos | sign_class }}">{{ r.erro_pontos | fmt_pts(True) }} pts</td>
                    <td>{{ r.erro_pct | fmt_pct(3) }}</td>
                    <td>
                      {% if r.acerto_direcao %}
                        <span class="badge badge-bull">Acertou</span>
                      {% else %}
                        <span class="badge badge-bear">Divergiu</span>
                      {% endif %}
                    </td>
                  </tr>
                {% endfor %}
              </tbody>
            </table>
          </div>
          <div class="kpi-sub" style="margin-top: 10px;">
            <strong>Nota sobre a referência:</strong> A auditoria compara o <strong>IBOV Teórico</strong> projetado às 08h50–08h59 BRT contra a abertura real do índice à vista (<code>^BVSP</code>, ativo-objeto do WIN), pois o Yahoo Finance não disponibiliza cotações gratuitas dos contratos futuros <code>WIN</code>.
          </div>
        {% else %}
          <div class="cal-empty">
            Ainda não há pregões completos registrados ao vivo na janela <strong>08h50–08h59 BRT</strong> + abertura real pós-10h15 BRT em <code>data/snapshots.csv</code>. A tabela será preenchida automaticamente dia a dia a partir do próximo pregão útil.
          </div>
        {% endif %}
      </div>
    </section>

    <!-- GUIA EDUCACIONAL E METODOLOGIA -->
    <section>
      <div class="zone-title">Guia Educacional &amp; Metodologia Técnica</div>
      <div class="card guide-cta">
        <div>
          <strong style="font-size: 0.98rem;">Quer entender como cada indicador é calculado e como interpretá-lo?</strong>
          <p>
            Acesse o guia completo com explicações acessíveis para iniciantes e fórmulas exatas com rigor quantitativo: paridade cambial de ADRs, carrego Selic (Basis), regime intraday, ATR, Eficiência de Kaufman (ER₅), estudo adaptativo de sequências (D+1), atraso das cotações Yahoo Finance e auditoria da Zona 3.
          </p>
        </div>
        <a class="btn-guide" href="guia.html">Ler Guia Completo &rarr;</a>
      </div>
    </section>

    <footer>
      <div class="legal">
        Ferramenta quantitativa de caráter exclusivamente educacional e informativo. Não constitui recomendação de compra ou venda de ativos.
      </div>
      <div>
        Atualização automatizada via GitHub Actions &bull; Dados públicos via Yahoo Finance (cotações sujeitas a atraso de até 15 min na B3 e futuros) &amp; Banco Central do Brasil
      </div>
    </footer>
  </div>

  <script>
    (function () {
      var refreshSec = {{ refresh_html_segundos }};
      var remaining = refreshSec;
      var updatedAtIso = "{{ clock.timestamp_iso_tz }}";
      var updatedAtMs = Date.parse(updatedAtIso);
      var clockEl = document.getElementById("live-brt-clock");
      var countdownEl = document.getElementById("refresh-countdown");
      var freshnessEl = document.getElementById("freshness-badge");
      var winAgeEl = document.getElementById("win-age-inline");

      function updateFreshness(now) {
        if (!updatedAtMs || isNaN(updatedAtMs)) return;
        var diffMin = Math.max(0, Math.floor((now.getTime() - updatedAtMs) / 60000));
        var label;
        if (diffMin < 1) {
          label = "agora mesmo";
        } else if (diffMin < 60) {
          label = "há " + diffMin + " min";
        } else {
          var hrs = Math.floor(diffMin / 60);
          var remM = diffMin % 60;
          label = "há " + hrs + "h " + String(remM).padStart(2, "0") + "m";
        }
        if (freshnessEl) {
          freshnessEl.textContent = label;
          freshnessEl.className = "badge " + (diffMin <= 20 ? "badge-bull" : (diffMin <= 65 ? "badge-warn" : "badge-neutral"));
        }
        if (winAgeEl) {
          winAgeEl.textContent = "calculado " + label;
        }
      }

      function updateClock() {
        var now = new Date();
        try {
          clockEl.textContent = now.toLocaleTimeString("pt-BR", {
            timeZone: "America/Sao_Paulo",
            hour12: false
          });
        } catch (e) {
          clockEl.textContent = now.toTimeString().slice(0, 8);
        }
        updateFreshness(now);
        if (remaining > 0) {
          remaining -= 1;
        }
        var mins = Math.floor(remaining / 60);
        var secs = remaining % 60;
        countdownEl.textContent = mins + "m " + String(secs).padStart(2, "0") + "s";
      }

      updateClock();
      setInterval(updateClock, 1000);
    })();
  </script>
  <script data-goatcounter="https://bens2i.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body>
</html>
"""


def render_dashboard_html(
    results: dict[str, Any],
    beta_sp500: float,
    b3_oficial: dict[str, Any] | None = None,
    confluencia_fluxo: dict[str, Any] | None = None,
    output_path: Path | str | None = None,
) -> Path:
    """Renderiza docs/index.html auto-contido via Jinja2 (UTF-8)."""
    env = Environment(autoescape=select_autoescape(["html", "xml"]))
    env.filters["fmt_num"] = _fmt_num
    env.filters["fmt_pts"] = _fmt_pts
    env.filters["fmt_pct"] = _fmt_pct
    env.filters["sign_class"] = _sign_class

    template = env.from_string(DASHBOARD_TEMPLATE)
    vix_indicator = next(
        (c for c in results["contexto"] if c["id"] == "vix"),
        None,
    )

    html = template.render(
        **results,
        beta_sp500=beta_sp500,
        vix_indicator=vix_indicator,
        b3_oficial=b3_oficial,
        confluencia_fluxo=confluencia_fluxo,
    )

    target = Path(output_path) if output_path is not None else DEFAULT_HTML_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    return target


GUIDE_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Guia &amp; Metodologia Técnica — Monitor Macro WIN (B3)</title>
  <style>
    :root {
      --bg: #0b0f17;
      --bg-card: #121826;
      --bg-card-alt: #161e2e;
      --border: #232d42;
      --text: #e6edf7;
      --text-muted: #93a3bc;
      --pos: #22c55e;
      --neg: #ef4444;
      --warn: #f59e0b;
      --info: #38bdf8;
      --info-bg: rgba(56, 189, 248, 0.14);
      --radius: 12px;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.6;
      padding: 18px 14px 48px;
    }

    .container {
      max-width: 980px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    header.topbar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 18px 22px;
      background: linear-gradient(135deg, #121a2b 0%, #0f1624 100%);
      border: 1px solid var(--border);
      border-radius: var(--radius);
    }

    header.topbar h1 {
      font-size: 1.3rem;
      font-weight: 700;
    }

    header.topbar p {
      font-size: 0.86rem;
      color: var(--text-muted);
      margin-top: 3px;
    }

    .btn-back {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 14px;
      border-radius: 8px;
      background: var(--info-bg);
      color: var(--info);
      border: 1px solid rgba(56, 189, 248, 0.4);
      text-decoration: none;
      font-size: 0.84rem;
      font-weight: 600;
    }

    .btn-back:hover {
      background: rgba(56, 189, 248, 0.24);
    }

    .toc {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 20px;
    }

    .toc h2 {
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--text-muted);
      margin-bottom: 10px;
    }

    .toc-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px 16px;
      list-style: none;
    }

    .toc-grid a {
      color: var(--info);
      text-decoration: none;
      font-size: 0.88rem;
    }

    .toc-grid a:hover { text-decoration: underline; }

    article.topic {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 20px 22px;
    }

    article.topic h2 {
      font-size: 1.08rem;
      font-weight: 700;
      margin-bottom: 10px;
      color: #f8fafc;
    }

    article.topic h3 {
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: var(--info);
      margin-top: 14px;
      margin-bottom: 6px;
    }

    article.topic p {
      font-size: 0.92rem;
      color: #d6e0f0;
      margin-bottom: 8px;
    }

    article.topic ul {
      padding-left: 20px;
      margin: 6px 0 10px;
      color: #d6e0f0;
      font-size: 0.9rem;
    }

    article.topic li { margin-bottom: 5px; }

    .formula {
      background: var(--bg-card-alt);
      border-left: 3px solid var(--info);
      border-radius: 6px;
      padding: 10px 14px;
      margin: 10px 0;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.84rem;
      color: #e2e8f0;
      overflow-x: auto;
    }

    .callout {
      background: rgba(245, 158, 11, 0.12);
      border: 1px solid rgba(245, 158, 11, 0.35);
      border-radius: 8px;
      padding: 10px 14px;
      margin-top: 10px;
      font-size: 0.86rem;
      color: #fde68a;
    }

    code {
      background: var(--bg-card-alt);
      padding: 1px 5px;
      border-radius: 4px;
      font-size: 0.85em;
    }

    footer {
      margin-top: 8px;
      padding: 16px 18px;
      border-top: 1px solid var(--border);
      text-align: center;
      font-size: 0.8rem;
      color: var(--text-muted);
    }

    footer .legal {
      color: #cbd5e1;
      font-weight: 500;
      margin-bottom: 4px;
    }

    @media (max-width: 640px) {
      .toc-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <div>
        <h1>Guia Educacional &amp; Metodologia Técnica</h1>
        <p>Explicação clara para iniciantes com rigor quantitativo sobre cada bloco do Monitor Macro WIN</p>
      </div>
      <a class="btn-back" href="index.html">&larr; Voltar ao Painel</a>
    </header>

    <nav class="toc">
      <h2>Índice de Tópicos</h2>
      <ul class="toc-grid">
        <li><a href="#win-teorico">1. WIN Abertura Teórica &amp; Paridade de ADRs</a></li>
        <li><a href="#carrego">2. Carrego Real (Basis), Selic e Dias Úteis (DU)</a></li>
        <li><a href="#regime">3. Regime de Mercado Intraday &amp; Alerta VIX</a></li>
        <li><a href="#setorial-global">4. Força Setorial &amp; Indicadores Globais</a></li>
        <li><a href="#liquidez-atr">5. Níveis de Liquidez &amp; ATR (5 e 14 Dias)</a></li>
        <li><a href="#er5">6. Direcionalidade 5D — Eficiência de Kaufman (ER₅)</a></li>
        <li><a href="#sequencias-d1">7. Estudo Estatístico Adaptativo de Sequências (D+1)</a></li>
        <li><a href="#relogio-auditoria">8. Relógio, Atraso Yahoo Finance &amp; Auditoria (Zona 3)</a></li>
      </ul>
    </nav>

    <article class="topic" id="win-teorico">
      <h2>1. WIN Abertura Teórica &amp; Paridade Cambial de ADRs</h2>
      <h3>Em linguagem simples</h3>
      <p>
        Antes de a bolsa brasileira (B3) abrir às 09h00 (futuros) e às 10h00 (ações à vista), as principais empresas brasileiras já estão sendo negociadas em Nova York na forma de <strong>ADRs</strong> (recibos de ações brasileiras negociados em dólar, como Vale, Petrobras, Itaú, Bradesco e Ambev), junto com o ETF brasileiro <code>EWZ</code> e o futuro do <code>S&amp;P 500</code> (<code>ES=F</code>). O modelo combina essas variações — convertidas para reais pelo dólar <code>USDBRL=X</code> — para estimar onde o índice tende a abrir.
      </p>
      <h3>Rigor técnico e fórmulas</h3>
      <p>
        Para ADRs e o ETF <code>EWZ</code>, a variação em dólar precisa ser composta pela variação do câmbio (efeito multiplicativo de paridade cambial). Já os índices globais (<code>ES=F</code>, <code>^STOXX50E</code> Europa e <code>^HSI</code> Ásia — já abertos/fechados antes das 08h50 BRT) recebem ajuste de sensibilidade (<code>beta = {{ "%.2f"|format(beta_sp500) }}</code>). Os pesos dos 9 componentes somam rigorosamente <code>100%</code>: EWZ (22%), S&amp;P 500 Futuro (25%), Vale (12%), Itaú (12%), Petrobras (10%), Bradesco (6%), Euro Stoxx 50 (6%), Hang Seng (4%) e Ambev (3%).
      </p>
      <div class="formula">
        &Delta;%_ativo = (Preço_Atual - Fechamento_Anterior) / Fechamento_Anterior<br>
        ADR / EWZ: &Delta;%_ajustada = (1 + &Delta;%_ativo) &times; (1 + &Delta;%_USDBRL) - 1<br>
        S&amp;P 500 (ES=F): &Delta;%_ajustada = &Delta;%_ativo &times; &beta;  (&beta; = {{ "%.2f"|format(beta_sp500) }})<br>
        &Delta;%_IBOV_teorico = &Sigma; (peso_i &times; &Delta;%_ajustada_i)<br>
        IBOV_teorico = IBOV_fechamento &times; (1 + &Delta;%_IBOV_teorico)
      </div>
      <p>
        Quando o pré-mercado americano está ativo (<code>marketState == "PRE"</code>), o painel utiliza automaticamente o <code>preMarketPrice</code> e exibe o selo <code>PRE</code> ao lado do ativo. No topo da Zona 1, a <strong>Saída do Modelo</strong> sintetiza o Gap Teórico em 4 níveis de intensidade alinhados ao backtest de 5 anos: <strong>Fraca / Ruído</strong> (<code>&lt; 0,25%</code>), <strong>Moderada</strong> (<code>0,25%–0,50%</code>), <strong>Forte</strong> (<code>0,50%–1,00%</code>) e <strong>Extrema</strong> (<code>&ge; 1,00%</code>), além de mostrar o tamanho do gap em % do <code>ATR₁₄</code> diário.
      </p>
    </article>

    <article class="topic" id="carrego">
      <h2>2. Carrego Real (Basis), Taxa Selic e Dias Úteis (DU)</h2>
      <h3>Em linguagem simples</h3>
      <p>
        Quem compra o contrato futuro do Ibovespa (<code>WIN</code>) não precisa desembolsar todo o dinheiro à vista na hora — o capital pode ficar rendendo a taxa de juros (Selic/CDI) até o vencimento do contrato. Por arbitragem, o índice futuro negocia acima do Ibovespa à vista por essa diferença de juros, chamada de <strong>carrego</strong> ou <strong>Basis</strong>. Quanto mais perto do vencimento, menor o carrego, até zerar no dia do vencimento.
      </p>
      <h3>Rigor técnico e fórmulas</h3>
      <p>
        Os contratos de <code>WIN</code> vencem na <strong>quarta-feira mais próxima do dia 15 dos meses pares</strong> (Fev/G, Abr/J, Jun/M, Ago/Q, Out/V, Dez/Z), recuando para o dia útil anterior em caso de feriado nacional. A taxa Selic meta é obtida em tempo real via API oficial do Banco Central (SGS série 432, com fallback seguro de 14,75% a.a.) e capitalizada por <code>DU / 252</code> dias úteis:
      </p>
      <div class="formula">
        Fator_Carrego = (1 + Selic_anual / 100) ^ (DU / 252)<br>
        WIN_teorico = IBOV_teorico &times; Fator_Carrego<br>
        Basis_Pontos = IBOV_fechamento &times; (Fator_Carrego - 1)<br>
        Gap_Teorico_Pontos = WIN_teorico - (IBOV_fechamento + Basis_Pontos)
      </div>
      <p>
        O <strong>Gap Teórico</strong> isola exatamente o movimento direcional esperado acima ou abaixo do ponto de equilíbrio teórico de fechamento do futuro (<code>IBOV_fechamento + Basis</code>). A soma dos impactos em pontos de cada ativo da tabela fecha exatamente no Gap Teórico (validação automática de consistência &le; 0,10 pt).
      </p>
    </article>

    <article class="topic" id="regime">
      <h2>3. Regime de Mercado Intraday &amp; Alerta VIX</h2>
      <h3>Em linguagem simples</h3>
      <p>
        Nem todo dia de alta ou baixa tem a mesma qualidade. Às vezes o mundo inteiro empurra o mercado na mesma direção (tendência limpa); em outros dias, minério/petróleo sobem enquanto bancos caem (cabo de guerra), gerando movimentos mais travados e com mais ruído. O selo de Regime resume esse ambiente logo no topo do painel.
      </p>
      <h3>Regras fechadas de classificação (em ordem de prioridade)</h3>
      <ul>
        <li><strong>ALERTA VOLATILIDADE (VIX):</strong> prioridade máxima quando o índice de medo de Wall Street (<code>^VIX</code>) salta <code>&ge; +8,0%</code> no dia — sinal de estresse agudo e risco elevado de reversões bruscas.</li>
        <li><strong>TENDÊNCIA ALTA LIMPA:</strong> Gap Teórico <code>&gt; +250 pts</code>, S&amp;P 500 futuro <code>&gt; +0,20%</code> e Índice Dólar global (<code>DXY</code>) em queda (<code>&lt; 0%</code> — apetite a risco global).</li>
        <li><strong>TENDÊNCIA BAIXA LIMPA:</strong> Gap Teórico <code>&lt; -250 pts</code>, S&amp;P 500 futuro <code>&lt; -0,20%</code> e <code>DXY</code> em alta (<code>&gt; 0%</code> — fuga para segurança).</li>
        <li><strong>CABO DE GUERRA / DIVERGÊNCIA:</strong> Gap em módulo <code>&gt; 200 pts</code>, mas <strong>Commodities</strong> e <strong>Bancos</strong> operam em sinais opostos com diferença superior a <code>1,0%</code>.</li>
        <li><strong>NEUTRO / LATERAL:</strong> demais cenários sem alinhamento extremo.</li>
      </ul>
    </article>

    <article class="topic" id="setorial-global">
      <h2>4. Força Relativa Setorial &amp; Indicadores Globais</h2>
      <h3>Em linguagem simples</h3>
      <p>
        O Ibovespa é fortemente concentrado em dois grandes motores domésticos — <strong>Commodities</strong> (Vale e Petrobras) e <strong>Bancos</strong> (Itaú e Bradesco) — além do fluxo <strong>Externo</strong> (EWZ e S&amp;P 500). Os cards setoriais mostram a média ponderada de cada bloco já ajustada pelo câmbio/beta.
      </p>
      <h3>Por que acompanhar os Indicadores Globais de Contexto?</h3>
      <ul>
        <li><strong>Nasdaq 100 (<code>NQ=F</code>):</strong> termômetro de apetite a risco e sensibilidade a juros americanos.</li>
        <li><strong>Índice Dólar (<code>DX-Y.NYB</code>):</strong> força global do dólar frente a moedas fortes; DXY subindo tende a pressionar emergentes e commodities.</li>
        <li><strong>Volatilidade VIX (<code>^VIX</code>):</strong> volatilidade implícita das opções do S&amp;P 500 nos próximos 30 dias.</li>
        <li><strong>Petróleo Brent (<code>BZ=F</code>), Cobre Futuro (<code>HG=F</code>) e Rio Tinto (<code>RIO</code>):</strong> referências de energia e metais industriais ligadas a Petrobras e Vale (o Yahoo Finance não disponibiliza feed gratuito confiável do minério de ferro de Dalian/SGX, por isso usamos Cobre 24h e Rio Tinto como proxies líquidas de mineração).</li>
        <li><strong>Ouro Futuro (<code>GC=F</code>) e Bitcoin (<code>BTC-USD</code>):</strong> termômetros 24/7 de aversão a risco (Ouro como refúgio) e apetite global a risco (Bitcoin, com correlação histórica positiva com mercados emergentes).</li>
        <li><strong>Dados Oficiais do BDI da B3 (<code>D-1</code>):</strong> o painel consulta diretamente a API pública do Boletim Diário da B3 (sem chave privada) para exibir os <strong>Contratos em Aberto</strong> consolidados da tríade <code>IND+WIN</code> (1 IND = 5 WIN), <code>DOL+WDO</code> (1 DOL = 5 WDO) e <code>DI1</code> (com variação <code>&Delta; vs D-2</code>), o <strong>Ajuste Oficial B3</strong> do contrato <code>WIN</code> vigente e a curva de <strong>Juros Futuro (<code>DI1</code>)</strong> nos vértices curto, médio e longo.</li>
      </ul>
      <h3>Confluência B3 (Open Interest + DI1 no 1º Card da Zona 1)</h3>
      <p>
        Acoplada ao card de <em>Expectativa de Abertura</em>, a <strong>Confluência B3</strong> cruza o Gap Teórico de hoje com a variação de contratos em aberto (<em>Open Interest</em>) e a curva de juros (<code>DI1</code>) de <code>D-1</code>:
      </p>
      <ul>
        <li><strong>Leitura Preço &times; Open Interest (IND+WIN):</strong> Preço &uarr; + OI &uarr; (entrada de novas compras); Preço &uarr; + OI &darr; (cobertura de vendidos); Preço &darr; + OI &uarr; (entrada de novas vendas); Preço &darr; + OI &darr; (realização/desmonte de comprados).</li>
        <li><strong>6 Cenários de Microestrutura:</strong> <em>Confluência Compradora</em>, <em>Confluência Vendedora</em>, <em>Risco de Short Squeeze</em> (novas vendas de D-1 no contrapé com gap de alta forte), <em>Risco de Long Squeeze</em> (novas compras de D-1 no contrapé com gap de baixa forte), <em>Pressão de Juros &amp; Vendas em D-1</em> (DI1 subindo com novas vendas no índice) e <em>Posicionamento Neutro</em>.</li>
      </ul>
      <div class="callout">
        <strong>Nota de rigor:</strong> diferentemente das matrizes de 10 anos do <code>^BVSP</code> e do backtest de 5 anos, as regras de Confluência B3 são <strong>heurísticas educacionais de microestrutura</strong>. Elas não alteram o cálculo matemático do <code>WIN Teórico</code>, cujo viés e intensidade se atualizam dinamicamente conforme os 9 ativos do modelo se movimentam.
      </div>
    </article>

    <article class="topic" id="liquidez-atr">
      <h2>5. Níveis de Liquidez &amp; ATR (5 e 14 Dias)</h2>
      <h3>Em linguagem simples</h3>
      <p>
        Máximas e mínimas da <strong>sessão atual (overnight 24h)</strong> e do <strong>dia anterior</strong> são regiões onde costumam se concentrar ordens institucionais e stops. Já o <strong>ATR (Average True Range)</strong> funciona como uma "régua" de quanto o ativo costuma oscilar em um pregão típico.
      </p>
      <h3>Rigor técnico e fórmulas</h3>
      <p>
        O <em>True Range</em> (TR) mede a amplitude real do dia incorporando eventuais gaps de abertura em relação ao fechamento anterior. O <code>ATR 5D</code> captura a volatilidade recente (curto prazo) e o <code>ATR 14D</code> a volatilidade estrutural (médio prazo). Quando <code>ATR 5D &gt; ATR 14D</code>, o mercado está em expansão de volatilidade; quando menor, em compressão.
      </p>
      <div class="formula">
        TR_t = max(High_t - Low_t, |High_t - Close_{t-1}|, |Low_t - Close_{t-1}|)<br>
        ATR_N = média simples dos últimos N pregões fechados (N = 5 e N = 14)
      </div>
    </article>

    <article class="topic" id="er5">
      <h2>6. Direcionalidade 5D — Razão de Eficiência de Kaufman (ER₅)</h2>
      <h3>Em linguagem simples</h3>
      <p>
        Imagine caminhar 1 km em linha reta versus andar 1 km indo e voltando no mesmo quarteirão. A <strong>Razão de Eficiência de Kaufman (ER₅)</strong> mede exatamente isso nos últimos 5 pregões fechados do Ibovespa: quanto do caminho percorrido virou deslocamento líquido de verdade (perto de <code>1,00</code> = tendência limpa; perto de <code>0,00</code> = zigue-zague lateral).
      </p>
      <h3>Rigor técnico e classificação</h3>
      <div class="formula">
        ER_5 = |Close_t - Close_{t-5}| / &Sigma;_{k=0..4} |Close_{t-k} - Close_{t-k-1}|
      </div>
      <ul>
        <li><strong>MUITO DIRECIONAL:</strong> <code>ER₅ &ge; 0,65</code> (deslocamento consistente em uma direção).</li>
        <li><strong>MODERADO:</strong> <code>0,35 &le; ER₅ &lt; 0,65</code> (tendência com correções intermediárias).</li>
        <li><strong>LATERAL:</strong> <code>ER₅ &lt; 0,35</code> (mercado congestionado, alta taxa de sobreposição).</li>
      </ul>
      <p>
        O painel complementa o <code>ER₅</code> com o placar de dias (altas vs baixas), a amplitude do range dos últimos 5 dias e a <strong>posição percentual do fechamento dentro desse range</strong> (perto de 100% indica fechamento próximo da máxima da semana; perto de 0%, próximo da mínima).
      </p>
    </article>

    <article class="topic" id="sequencias-d1">
      <h2>7. Estudo Estatístico Adaptativo de Sequências (D+1 em 10 Anos)</h2>
      <h3>Em linguagem simples — e por que é sempre D+1?</h3>
      <p>
        O alvo da previsão é <strong>sempre o próximo pregão (D+1)</strong>, pois o propósito do monitor é contextualizar a estatística histórica para o pregão que vai abrir. O que muda dinamicamente todos os dias é o <strong>tamanho da sequência atual (perna vigente)</strong> usada como filtro no histórico de 10 anos do Ibovespa:
      </p>
      <ul>
        <li>Se o Ibovespa fechou <strong>1 dia Lateral</strong>, o estudo analisa todas as vezes em 10 anos que houve 1 dia Lateral e mede o que aconteceu no dia seguinte (<code>D+1</code>).</li>
        <li>Se o Ibovespa engata <strong>4 dias consecutivos de Alta</strong>, o estudo automaticamente passa a filtrar todas as sequências históricas de 4 altas seguidas e mostra a frequência de continuação, lateralização ou correção no <code>D+1</code>.</li>
      </ul>
      <h3>Rigor técnico: normalização por ATR e backoff de amostra mínima</h3>
      <p>
        Para comparar períodos com níveis de preço e volatilidade muito diferentes ao longo de 10 anos (ex.: Ibovespa a 60 mil pts vs 170 mil pts), cada pregão fechado é classificado em múltiplos do <code>ATR₁₄</code> vigente <em>no dia anterior</em> (eliminando qualquer <em>look-ahead bias</em>):
      </p>
      <div class="formula">
        ALTA_FORTE:      &Delta;Close_t &gt; +0,80 &times; ATR14_{t-1}<br>
        ALTA_MODERADA:   +0,25 &times; ATR14_{t-1} &lt; &Delta;Close_t &le; +0,80 &times; ATR14_{t-1}<br>
        LATERAL:         |&Delta;Close_t| &le; 0,25 &times; ATR14_{t-1}<br>
        QUEDA_MODERADA:  -0,80 &times; ATR14_{t-1} &le; &Delta;Close_t &lt; -0,25 &times; ATR14_{t-1}<br>
        QUEDA_FORTE:     &Delta;Close_t &lt; -0,80 &times; ATR14_{t-1}
      </div>
      <p>
        <strong>Proteção contra amostra pequena (Backoff):</strong> sequências muito longas (ex.: 5 dias seguidos de queda) podem ocorrer poucas vezes em 10 anos. Se o padrão atual tiver menos de <code>20 ocorrências</code> históricas, o algoritmo recua automaticamente a janela (<code>N &rarr; N - 1</code>) até atingir pelo menos 20 amostras e avisa explicitamente no card qual janela foi utilizada.
      </p>
    </article>

    <article class="topic" id="relogio-auditoria">
      <h2>8. Relógio Operacional, Atraso das Cotações &amp; Auditoria (Zona 3)</h2>
      <h3>Relógio Operacional e abertura dinâmica da NYSE</h3>
      <p>
        O relógio acompanha os marcos críticos em horário de Brasília (<code>America/Sao_Paulo</code>): <strong>09h00</strong> (abertura dos futuros WIN/WDO), <strong>09h30</strong> (janela típica de indicadores macro dos EUA), <strong>10h00</strong> (abertura das ações à vista na B3) e a <strong>abertura da NYSE</strong>, calculada dinamicamente a partir das <code>09h30</code> em <code>America/New_York</code> — ajustando-se sozinha entre <code>10h30 BRT</code> (horário de verão nos EUA) e <code>11h30 BRT</code> (horário padrão). Em fins de semana e feriados nacionais brasileiros, o painel sinaliza <strong>Mercado B3 Fechado</strong> e informa a data do próximo pregão útil.
      </p>
      <h3>Atraso das cotações (Yahoo Finance)</h3>
      <div class="callout">
        <strong>Importante sobre latência:</strong> todas as cotações de mercado vêm de feeds públicos do Yahoo Finance (sem APIs pagas). Ações e índices da B3 (<code>^BVSP</code>) possuem <strong>atraso típico de 15 minutos</strong>, e futuros internacionais (<code>ES=F</code>, <code>NQ=F</code>, <code>BZ=F</code>, <code>HG=F</code>) costumam ter atraso de 10 a 15 minutos. Além disso, o GitHub Actions atualiza o HTML a cada 5 min (08h00–10h55 BRT) e 15 min (11h00–17h45 BRT). Portanto, o painel serve para leitura de contexto macro e pré-abertura, e <strong>não</strong> substitui uma plataforma de negociação em tempo real.
      </div>
      <h3>Por que a Zona 3 audita o IBOV (<code>^BVSP</code>) e como funciona o Backtest?</h3>
      <p>
        O Yahoo Finance não disponibiliza séries históricas nem cotações gratuitas dos contratos futuros <code>WIN</code> da B3 (como <code>WINZ26</code>) — apenas do índice à vista <code>^BVSP</code>, que é o ativo-objeto do mini-índice. Como o <code>WIN</code> equivale a <code>IBOV &times; Fator_Carrego</code>, auditar o <code>IBOV Teórico</code> contra a abertura real do <code>^BVSP</code> mede com fidelidade o erro direcional e percentual do modelo.
      </p>
      <ul>
        <li><strong>Auditoria AO VIVO (Zona 3):</strong> compara o snapshot gravado automaticamente na janela crítica <code>08h50–08h59 BRT</code> com a abertura real do <code>^BVSP</code> capturada após as 10h15 BRT em <code>data/snapshots.csv</code>, dia a dia.</li>
        <li><strong>Backtest Estático de 5 Anos:</strong> exibido em resumo na Zona 3 e detalhado por faixa de gap e ano a ano em <a href="estatisticas.html#backtest" style="color: var(--info);">Estatísticas 10 Anos &amp; Backtest</a>. Avalia o modelo contra o retorno real diário (<code>Close(t)</code>) do <code>^BVSP</code>, pois em ~93% dos pregões o <code>Open(t)</code> do índice à vista no Yahoo Finance repete o fechamento anterior.</li>
        <li><strong>O que é MAE (Erro Médio Absoluto)?</strong> É a distância média, em módulo (sem sinal), entre o que o modelo projetou e o que o índice realizou — evita que erros positivos e negativos se cancelem na média. Quanto menor o MAE, mais preciso o modelo.</li>
        <li><strong>O que é Acerto em Liquidez Plena (Pregão Aberto)?</strong> Enquanto o <em>Acerto de Abertura</em> mede o cenário mais difícil (antes de todos os mercados terem liquidez total), a <em>Liquidez Plena</em> mede o acerto direcional da cesta quando B3, NYSE e futuros globais operam simultaneamente durante o pregão.</li>
      </ul>
    </article>

    <div style="text-align: center; margin-top: 4px;">
      <a class="btn-back" href="index.html">&larr; Voltar ao Monitor Macro WIN</a>
    </div>

    <footer>
      <div class="legal">
        Ferramenta quantitativa de caráter exclusivamente educacional e informativo. Não constitui recomendação de compra ou venda de ativos.
      </div>
      <div>
        Monitor Macro WIN &bull; Documentação técnica pública &bull; Dados via Yahoo Finance (atraso de até 15 min na B3/futuros) &amp; Banco Central do Brasil
      </div>
    </footer>
  </div>
  <script data-goatcounter="https://bens2i.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body>
</html>
"""


def render_guide_html(
    beta_sp500: float = 0.80,
    output_path: Path | str | None = None,
) -> Path:
    """Renderiza docs/guia.html com explicação didática e rigorosa da metodologia."""
    env = Environment(autoescape=select_autoescape(["html", "xml"]))
    template = env.from_string(GUIDE_TEMPLATE)
    html = template.render(beta_sp500=beta_sp500)

    target = Path(output_path) if output_path is not None else DEFAULT_GUIDE_HTML_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    return target


STATISTICS_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Estatísticas 10 Anos &amp; Backtest 5 Anos — Monitor Macro WIN (B3)</title>
  <style>
    :root {
      --bg: #0b0f17;
      --bg-card: #121826;
      --bg-card-alt: #161e2e;
      --border: #232d42;
      --text: #e6edf7;
      --text-muted: #93a3bc;
      --pos: #22c55e;
      --pos-bg: rgba(34, 197, 94, 0.14);
      --neg: #ef4444;
      --neg-bg: rgba(239, 68, 68, 0.14);
      --warn: #f59e0b;
      --warn-bg: rgba(245, 158, 11, 0.15);
      --info: #38bdf8;
      --info-bg: rgba(56, 189, 248, 0.14);
      --radius: 12px;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      font-variant-numeric: tabular-nums;
      padding: 18px 14px 48px;
    }

    .container {
      max-width: 1180px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    header.topbar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 18px 22px;
      background: linear-gradient(135deg, #121a2b 0%, #0f1624 100%);
      border: 1px solid var(--border);
      border-radius: var(--radius);
    }

    header.topbar h1 { font-size: 1.28rem; font-weight: 700; }
    header.topbar p { font-size: 0.85rem; color: var(--text-muted); margin-top: 3px; }

    .btn-nav {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 14px;
      border-radius: 8px;
      background: var(--info-bg);
      color: var(--info);
      border: 1px solid rgba(56, 189, 248, 0.4);
      text-decoration: none;
      font-size: 0.84rem;
      font-weight: 600;
    }

    .btn-nav:hover { background: rgba(56, 189, 248, 0.24); }

    .anchor-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      padding: 12px 16px;
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
    }

    .anchor-bar a {
      padding: 5px 11px;
      border-radius: 999px;
      background: var(--bg-card-alt);
      border: 1px solid var(--border);
      color: var(--text);
      text-decoration: none;
      font-size: 0.8rem;
      font-weight: 600;
    }

    .anchor-bar a:hover { border-color: var(--info); color: var(--info); }

    .card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px 20px;
    }

    .card h2 {
      font-size: 1.02rem;
      font-weight: 700;
      margin-bottom: 4px;
    }

    .subtitle {
      font-size: 0.84rem;
      color: var(--text-muted);
      margin-bottom: 12px;
    }

    .grid-4 {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 14px;
    }

    .kpi-mini {
      background: var(--bg-card-alt);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
    }

    .kpi-mini .lbl {
      font-size: 0.72rem;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--text-muted);
      font-weight: 600;
    }

    .kpi-mini .val {
      font-size: 1.45rem;
      font-weight: 700;
      margin-top: 4px;
    }

    .kpi-mini .sub {
      font-size: 0.78rem;
      color: var(--text-muted);
      margin-top: 3px;
    }

    .table-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.86rem;
      min-width: 640px;
    }

    th, td {
      padding: 10px 10px;
      text-align: right;
      border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }

    th {
      font-size: 0.73rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--text-muted);
      font-weight: 600;
      background: var(--bg-card-alt);
    }

    th:first-child, td:first-child { text-align: left; }

    tr.row-current {
      background: rgba(56, 189, 248, 0.12);
    }

    tr.row-current td:first-child {
      border-left: 3px solid var(--info);
    }

    .badge {
      display: inline-flex;
      align-items: center;
      padding: 2px 7px;
      border-radius: 999px;
      font-size: 0.68rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      margin-left: 6px;
    }

    .badge-info { background: var(--info-bg); color: var(--info); border: 1px solid rgba(56, 189, 248, 0.45); }
    .badge-warn { background: var(--warn-bg); color: var(--warn); border: 1px solid rgba(245, 158, 11, 0.4); }

    .pos { color: var(--pos); }
    .neg { color: var(--neg); }
    .flat, .muted { color: var(--text-muted); }

    .callout {
      background: rgba(245, 158, 11, 0.11);
      border: 1px solid rgba(245, 158, 11, 0.35);
      border-radius: 8px;
      padding: 10px 14px;
      margin-bottom: 14px;
      font-size: 0.84rem;
      color: #fde68a;
    }

    footer {
      margin-top: 8px;
      padding: 16px 18px;
      border-top: 1px solid var(--border);
      text-align: center;
      font-size: 0.8rem;
      color: var(--text-muted);
    }

    footer .legal { color: #cbd5e1; font-weight: 500; margin-bottom: 4px; }

    @media (max-width: 900px) {
      .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }

    @media (max-width: 580px) {
      .grid-4 { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <div>
        <h1>Estatísticas Históricas (10 Anos ^BVSP) &amp; Backtest do Modelo (5 Anos)</h1>
        <p>
          Base ^BVSP: <strong>{{ estudo_sequencias.total_pregoes_analisados }} pregões</strong> até {{ estudo_sequencias.data_referencia }} &bull;
          Destaque azul indica a faixa vigente do pregão atual
        </p>
      </div>
      <div style="display: flex; gap: 8px; flex-wrap: wrap;">
        <a class="btn-nav" href="index.html">&larr; Voltar ao Painel</a>
        <a class="btn-nav" href="guia.html">Guia &amp; Metodologia</a>
      </div>
    </header>

    <nav class="anchor-bar">
      <a href="#er5">1. Regime ER₅ &times; Direção</a>
      <a href="#range5d">2. Posição no Range 5D</a>
      <a href="#placar5d">3. Placar 5 Pregões</a>
      <a href="#sequencias">4. Matriz de Sequências (1x–5x)</a>
      <a href="#backtest">5. Backtest Completo 5 Anos</a>
    </nav>

    {% if estudo_sequencias.matrizes_5d %}
      {% set m5 = estudo_sequencias.matrizes_5d %}

      <section class="card" id="er5">
        <h2>1. Regime de Eficiência de Kaufman (ER₅) &times; Direção 5D &rarr; D+1, D+3 e D+5</h2>
        <p class="subtitle">
          Avalia como o Ibovespa se comportou nos próximos 1, 3 e 5 pregões após 5 dias muito direcionais, moderados ou laterais. Amplitude expressa o range (Máx &minus; Mín) de <code>D+1</code> como % do <code>ATR₁₄</code> vigente.
        </p>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Regime 5D</th>
                <th>Amostra (N)</th>
                <th>Alta D+1</th>
                <th>Lateral D+1</th>
                <th>Queda D+1</th>
                <th>Ret. D+1</th>
                <th>Ret. D+3</th>
                <th>Ret. D+5</th>
                <th>Ampl. D+1 (% ATR)</th>
              </tr>
            </thead>
            <tbody>
              {% for r in m5.matriz_er5_direcao %}
                <tr class="{{ 'row-current' if r.atual else '' }}">
                  <td>
                    <strong>{{ r.faixa }}</strong>
                    {% if r.atual %}<span class="badge badge-info">ATUAL</span>{% endif %}
                    {% if r.amostra_baixa %}<span class="badge badge-warn">N&lt;20</span>{% endif %}
                  </td>
                  <td>{{ r.amostra }}</td>
                  <td class="pos">{{ r.prob_alta_pct | fmt_num(1) }}%</td>
                  <td style="color: var(--warn);">{{ r.prob_lateral_pct | fmt_num(1) }}%</td>
                  <td class="neg">{{ r.prob_queda_pct | fmt_num(1) }}%</td>
                  <td class="{{ r.retorno_medio_d1_pct | sign_class }}"><strong>{{ r.retorno_medio_d1_pct | fmt_pct(2) }}</strong></td>
                  <td class="{{ r.retorno_medio_d3_pct | sign_class }}"><strong>{{ r.retorno_medio_d3_pct | fmt_pct(2) }}</strong></td>
                  <td class="{{ r.retorno_medio_d5_pct | sign_class }}"><strong>{{ r.retorno_medio_d5_pct | fmt_pct(2) }}</strong></td>
                  <td>{{ r.amplitude_atr_pct | fmt_num(1) }}%</td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>

      <section class="card" id="range5d">
        <h2>2. Posição do Fechamento no Range de 5 Dias &rarr; D+1, D+3 e D+5</h2>
        <p class="subtitle">
          Testa reversão à média vs. rompimento nos extremos semanais (fechamento próximo da mínima <code>0–20%</code> ou máxima <code>80–100%</code> dos últimos 5 pregões).
        </p>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Posição no Range 5D</th>
                <th>Amostra (N)</th>
                <th>Alta D+1</th>
                <th>Lateral D+1</th>
                <th>Queda D+1</th>
                <th>Ret. D+1</th>
                <th>Ret. D+3</th>
                <th>Ret. D+5</th>
                <th>Ampl. D+1 (% ATR)</th>
              </tr>
            </thead>
            <tbody>
              {% for r in m5.matriz_posicao_range %}
                <tr class="{{ 'row-current' if r.atual else '' }}">
                  <td>
                    <strong>{{ r.faixa }}</strong>
                    {% if r.atual %}<span class="badge badge-info">ATUAL</span>{% endif %}
                    {% if r.amostra_baixa %}<span class="badge badge-warn">N&lt;20</span>{% endif %}
                  </td>
                  <td>{{ r.amostra }}</td>
                  <td class="pos">{{ r.prob_alta_pct | fmt_num(1) }}%</td>
                  <td style="color: var(--warn);">{{ r.prob_lateral_pct | fmt_num(1) }}%</td>
                  <td class="neg">{{ r.prob_queda_pct | fmt_num(1) }}%</td>
                  <td class="{{ r.retorno_medio_d1_pct | sign_class }}"><strong>{{ r.retorno_medio_d1_pct | fmt_pct(2) }}</strong></td>
                  <td class="{{ r.retorno_medio_d3_pct | sign_class }}"><strong>{{ r.retorno_medio_d3_pct | fmt_pct(2) }}</strong></td>
                  <td class="{{ r.retorno_medio_d5_pct | sign_class }}"><strong>{{ r.retorno_medio_d5_pct | fmt_pct(2) }}</strong></td>
                  <td>{{ r.amplitude_atr_pct | fmt_num(1) }}%</td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>

      <section class="card" id="placar5d">
        <h2>3. Placar dos Últimos 5 Pregões (Altas vs. Baixas) &rarr; D+1, D+3 e D+5</h2>
        <p class="subtitle">
          Distribuição histórica condicionada apenas à contagem de dias positivos/negativos na semana (sem ponderar intensidade — por isso costuma ser mais neutra que a Posição no Range 5D).
        </p>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Placar 5D</th>
                <th>Amostra (N)</th>
                <th>Alta D+1</th>
                <th>Lateral D+1</th>
                <th>Queda D+1</th>
                <th>Ret. D+1</th>
                <th>Ret. D+3</th>
                <th>Ret. D+5</th>
                <th>Ampl. D+1 (% ATR)</th>
              </tr>
            </thead>
            <tbody>
              {% for r in m5.matriz_placar_5d %}
                <tr class="{{ 'row-current' if r.atual else '' }}">
                  <td>
                    <strong>{{ r.faixa }}</strong>
                    {% if r.atual %}<span class="badge badge-info">ATUAL</span>{% endif %}
                    {% if r.amostra_baixa %}<span class="badge badge-warn">N&lt;20</span>{% endif %}
                  </td>
                  <td>{{ r.amostra }}</td>
                  <td class="pos">{{ r.prob_alta_pct | fmt_num(1) }}%</td>
                  <td style="color: var(--warn);">{{ r.prob_lateral_pct | fmt_num(1) }}%</td>
                  <td class="neg">{{ r.prob_queda_pct | fmt_num(1) }}%</td>
                  <td class="{{ r.retorno_medio_d1_pct | sign_class }}"><strong>{{ r.retorno_medio_d1_pct | fmt_pct(2) }}</strong></td>
                  <td class="{{ r.retorno_medio_d3_pct | sign_class }}"><strong>{{ r.retorno_medio_d3_pct | fmt_pct(2) }}</strong></td>
                  <td class="{{ r.retorno_medio_d5_pct | sign_class }}"><strong>{{ r.retorno_medio_d5_pct | fmt_pct(2) }}</strong></td>
                  <td>{{ r.amplitude_atr_pct | fmt_num(1) }}%</td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>

      <section class="card" id="sequencias">
        <h2>4. Matriz Completa de Sequências Consecutivas (1x a 5x) &rarr; D+1, D+3 e D+5</h2>
        <p class="subtitle">
          Escada completa de sequências normalizadas por <code>ATR₁₄</code> (sem <em>look-ahead</em>). Linhas marcadas com <code>N&lt;20</code> têm amostra reduzida — no painel principal o modelo aplica <em>backoff</em> automático.
        </p>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Sequência (Run-Length)</th>
                <th>Amostra (N)</th>
                <th>Alta D+1</th>
                <th>Lateral D+1</th>
                <th>Queda D+1</th>
                <th>Ret. D+1</th>
                <th>Ret. D+3</th>
                <th>Ret. D+5</th>
                <th>Ampl. D+1 (% ATR)</th>
              </tr>
            </thead>
            <tbody>
              {% for r in m5.matriz_sequencias_completa %}
                <tr class="{{ 'row-current' if r.atual else '' }}">
                  <td>
                    <strong>{{ r.faixa }}</strong>
                    {% if r.atual %}<span class="badge badge-info">ATUAL</span>{% endif %}
                    {% if r.amostra_baixa %}<span class="badge badge-warn">N&lt;20</span>{% endif %}
                  </td>
                  <td>{{ r.amostra }}</td>
                  <td class="pos">{{ r.prob_alta_pct | fmt_num(1) }}%</td>
                  <td style="color: var(--warn);">{{ r.prob_lateral_pct | fmt_num(1) }}%</td>
                  <td class="neg">{{ r.prob_queda_pct | fmt_num(1) }}%</td>
                  <td class="{{ r.retorno_medio_d1_pct | sign_class }}"><strong>{{ r.retorno_medio_d1_pct | fmt_pct(2) }}</strong></td>
                  <td class="{{ r.retorno_medio_d3_pct | sign_class }}"><strong>{{ r.retorno_medio_d3_pct | fmt_pct(2) }}</strong></td>
                  <td class="{{ r.retorno_medio_d5_pct | sign_class }}"><strong>{{ r.retorno_medio_d5_pct | fmt_pct(2) }}</strong></td>
                  <td>{{ r.amplitude_atr_pct | fmt_num(1) }}%</td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>
    {% endif %}

    {% if backtest_estatico %}
      {% set b_ab = backtest_estatico.resumo_abertura %}
      {% set b_in = backtest_estatico.resumo_intraday %}
      <section class="card" id="backtest">
        <h2>5. Backtest Estático Completo do Modelo Teórico (5 Anos — {{ backtest_estatico.total_pregoes }} Pregões)</h2>
        <p class="subtitle">
          Período: <strong>{{ backtest_estatico.periodo_inicio }} a {{ backtest_estatico.periodo_fim }}</strong> &bull;
          Pesos avaliados: <code>{{ backtest_estatico.assinatura_modelo }}</code> &bull;
          Calculado em {{ backtest_estatico.data_calculo }}
        </p>

        <div class="callout">
          <strong>Glossário &amp; transparência metodológica:</strong><br>
          &bull; <strong>MAE (Mean Absolute Error / Erro Médio Absoluto):</strong> distância média, em módulo (sem sinal), entre o retorno projetado e o realizado — quanto menor, mais preciso.<br>
          &bull; <strong>Abertura (Proxy):</strong> usa <code>Close(t)</code> da Ásia (já fechada antes das 08h50) e <code>Open(t)</code> de Europa, futuros e ADRs/EWZ contra o retorno diário <code>Close(t)</code> do <code>^BVSP</code> (pois o <code>Open(t)</code> do <code>^BVSP</code> no Yahoo repete o fechamento anterior em ~93% dos dias).<br>
          &bull; <strong>Liquidez Plena (Pregão Aberto):</strong> mede o acerto direcional da cesta quando B3, NYSE e futuros globais estão abertos simultaneamente (<code>Close-to-Close</code>).
        </div>

        <div class="grid-4">
          <div class="kpi-mini">
            <div class="lbl">Acerto Direcional (Abertura)</div>
            <div class="val pos">{{ b_ab.acerto_direcional_geral_pct | fmt_num(1) }}%</div>
            <div class="sub">Corr: {{ b_ab.correlacao | fmt_num(3) }} &bull; MAE: {{ b_ab.mae_pct | fmt_num(2) }}%</div>
          </div>
          <div class="kpi-mini">
            <div class="lbl">Gaps Relevantes (&ge; 0,50%)</div>
            <div class="val pos">{{ b_ab.acerto_gaps_relevantes_pct | fmt_num(1) }}%</div>
            <div class="sub">{{ b_ab.n_gaps_relevantes }} pregões com sinal forte</div>
          </div>
          <div class="kpi-mini">
            <div class="lbl">Liquidez Plena (Intraday)</div>
            <div class="val pos">{{ b_in.acerto_direcional_geral_pct | fmt_num(1) }}%</div>
            <div class="sub">Corr: {{ b_in.correlacao | fmt_num(3) }} &bull; MAE: {{ b_in.mae_pct | fmt_num(2) }}%</div>
          </div>
          <div class="kpi-mini">
            <div class="lbl">Intraday em Gaps &ge; 0,50%</div>
            <div class="val pos">{{ b_in.acerto_gaps_relevantes_pct | fmt_num(1) }}%</div>
            <div class="sub">{{ b_in.n_gaps_relevantes }} pregões</div>
          </div>
        </div>

        <h3 style="font-size: 0.82rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--info); margin: 14px 0 8px;">Desempenho por Intensidade do Gap Teórico</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Faixa de |Gap Teórico|</th>
                <th>Pregões (N)</th>
                <th>Acerto Direcional (Abertura)</th>
                <th>MAE (Abertura)</th>
                <th>Acerto Liquidez Plena</th>
              </tr>
            </thead>
            <tbody>
              {% for f in backtest_estatico.por_faixa_gap %}
                <tr>
                  <td><strong>{{ f.faixa }}</strong></td>
                  <td>{{ f.amostra }}</td>
                  <td class="pos"><strong>{{ f.acerto_direcional_pct | fmt_num(1) }}%</strong></td>
                  <td>{{ f.mae_pct | fmt_num(3) }}%</td>
                  <td>{{ f.acerto_intraday_pct | fmt_num(1) }}%</td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>

        <h3 style="font-size: 0.82rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--info); margin: 18px 0 8px;">Consistência Ano a Ano</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ano</th>
                <th>Pregões (N)</th>
                <th>Acerto Geral (Abertura)</th>
                <th>Gaps &ge; 0,50% (Abertura)</th>
                <th>MAE (Abertura)</th>
                <th>Acerto Liquidez Plena</th>
              </tr>
            </thead>
            <tbody>
              {% for y in backtest_estatico.por_ano %}
                <tr>
                  <td><strong>{{ y.ano }}</strong></td>
                  <td>{{ y.amostra }}</td>
                  <td class="pos"><strong>{{ y.acerto_abertura_pct | fmt_num(1) }}%</strong></td>
                  <td><strong>{{ y.acerto_gaps_relevantes_pct | fmt_num(1) }}%</strong> <span class="muted">(n={{ y.n_gaps_relevantes }})</span></td>
                  <td>{{ y.mae_abertura_pct | fmt_num(3) }}%</td>
                  <td>{{ y.acerto_intraday_pct | fmt_num(1) }}%</td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>
    {% endif %}

    <div style="text-align: center; margin-top: 4px;">
      <a class="btn-nav" href="index.html">&larr; Voltar ao Monitor Macro WIN</a>
    </div>

    <footer>
      <div class="legal">
        Ferramenta quantitativa de caráter exclusivamente educacional e informativo. Não constitui recomendação de compra ou venda de ativos.
      </div>
      <div>
        Monitor Macro WIN &bull; Estudo estatístico de 10 anos (^BVSP) &amp; Backtest estático de 5 anos &bull; Dados via Yahoo Finance
      </div>
    </footer>
  </div>
  <script data-goatcounter="https://bens2i.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body>
</html>
"""


def render_statistics_html(
    estudo_sequencias: dict[str, Any],
    backtest_estatico: dict[str, Any] | None = None,
    output_path: Path | str | None = None,
) -> Path:
    """Renderiza docs/estatisticas.html com as matrizes 10 anos e backtest 5 anos."""
    env = Environment(autoescape=select_autoescape(["html", "xml"]))
    env.filters["fmt_num"] = _fmt_num
    env.filters["fmt_pts"] = _fmt_pts
    env.filters["fmt_pct"] = _fmt_pct
    env.filters["sign_class"] = _sign_class

    template = env.from_string(STATISTICS_TEMPLATE)
    html = template.render(
        estudo_sequencias=estudo_sequencias,
        backtest_estatico=backtest_estatico,
    )

    target = Path(output_path) if output_path is not None else DEFAULT_STATS_HTML_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    return target
