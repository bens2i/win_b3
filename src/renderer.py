"""Renderização do dashboard HTML mobile-first (Jinja2) e persistência em CSV/JSON."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, select_autoescape

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HTML_PATH = PROJECT_ROOT / "docs" / "index.html"
DEFAULT_CSV_PATH = PROJECT_ROOT / "data" / "snapshots.csv"
DEFAULT_AMPLITUDE_JSON_PATH = PROJECT_ROOT / "data" / "estatistica_amplitude.json"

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
    "gap_pct_atr",
    "regime_amplitude",
    "placar_amplitude",
    "amplitude_p25_pts",
    "amplitude_p75_pts",
]


def load_amplitude_cache(path: Path | str | None = None) -> dict[str, Any] | None:
    """Lê o cache diário data/estatistica_amplitude.json se existir e for válido."""
    target = Path(path) if path is not None else DEFAULT_AMPLITUDE_JSON_PATH
    if not target.is_file():
        return None
    try:
        with target.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and data.get("data_referencia") and isinstance(data.get("perfis"), dict):
            return data
    except (OSError, json.JSONDecodeError):
        return None
    return None


def save_amplitude_cache(
    estudo_amplitude: dict[str, Any],
    path: Path | str | None = None,
) -> Path:
    """Salva o estudo histórico de amplitude (10 anos) em data/estatistica_amplitude.json."""
    target = Path(path) if path is not None else DEFAULT_AMPLITUDE_JSON_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(estudo_amplitude, fh, ensure_ascii=False, indent=2)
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
    """Faz append seguro em data/snapshots.csv, migrando cabeçalho antigo sem perder histórico."""
    target = Path(path) if path is not None else DEFAULT_CSV_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    ordered_row = {col: snapshot_row.get(col, "") for col in SNAPSHOT_COLUMNS}

    if target.is_file() and target.stat().st_size > 0:
        with target.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            existing_fields = list(reader.fieldnames or [])
            if existing_fields != SNAPSHOT_COLUMNS:
                old_rows = list(reader)
                migrated: list[dict[str, Any]] = []
                for old in old_rows:
                    row_new = {col: old.get(col, "") for col in SNAPSHOT_COLUMNS}
                    if not row_new["regime_amplitude"] and old.get("regime_mercado"):
                        row_new["regime_amplitude"] = old["regime_mercado"]
                    migrated.append(row_new)
                migrated.append(ordered_row)
                with target.open("w", encoding="utf-8", newline="") as out_fh:
                    writer = csv.DictWriter(out_fh, fieldnames=SNAPSHOT_COLUMNS)
                    writer.writeheader()
                    writer.writerows(migrated)
                return target

        with target.open("a", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=SNAPSHOT_COLUMNS)
            writer.writerow(ordered_row)
        return target

    with target.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SNAPSHOT_COLUMNS)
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
  <title>Monitor Macro WIN — Regime de Amplitude &amp; Abertura Teórica B3</title>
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
      --warn-bg: rgba(245, 158, 11, 0.16);
      --info: #38bdf8;
      --info-bg: rgba(56, 189, 248, 0.14);
      --neutral: #94a3b8;
      --neutral-bg: rgba(148, 163, 184, 0.14);
      --radius: 12px;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    html, body {
      overflow-x: hidden;
      max-width: 100%;
    }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.45;
      font-variant-numeric: tabular-nums;
      padding: 14px 12px 36px;
    }

    .container {
      max-width: 1280px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }

    header.topbar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 16px 18px;
      background: linear-gradient(135deg, #121a2b 0%, #0f1624 100%);
      border: 1px solid var(--border);
      border-radius: var(--radius);
    }

    .brand h1 {
      font-size: 1.2rem;
      font-weight: 700;
      letter-spacing: -0.01em;
    }

    .brand p {
      font-size: 0.82rem;
      color: var(--text-muted);
      margin-top: 2px;
    }

    .meta-clock {
      text-align: right;
      font-size: 0.82rem;
      color: var(--text-muted);
    }

    .meta-clock strong { color: var(--text); }

    .zone-title {
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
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
      gap: 12px;
    }

    .grid-3 {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
    }

    .grid-2 {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }

    .card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 15px 16px;
      min-width: 0;
    }

    .card-label {
      font-size: 0.74rem;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--text-muted);
      font-weight: 600;
    }

    .kpi-value {
      font-size: 1.6rem;
      font-weight: 700;
      margin-top: 6px;
      letter-spacing: -0.02em;
    }

    .kpi-sub {
      font-size: 0.81rem;
      color: var(--text-muted);
      margin-top: 6px;
    }

    .pos { color: var(--pos); }
    .neg { color: var(--neg); }
    .warn { color: var(--warn); }
    .info { color: var(--info); }
    .flat, .muted { color: var(--text-muted); }

    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 0.75rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      white-space: nowrap;
    }

    .badge-pos { background: var(--pos-bg); color: var(--pos); border: 1px solid rgba(34, 197, 94, 0.35); }
    .badge-danger { background: var(--neg-bg); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.5); }
    .badge-warn { background: var(--warn-bg); color: var(--warn); border: 1px solid rgba(245, 158, 11, 0.45); }
    .badge-info { background: var(--info-bg); color: var(--info); border: 1px solid rgba(56, 189, 248, 0.4); }
    .badge-neutral { background: var(--neutral-bg); color: var(--neutral); border: 1px solid rgba(148, 163, 184, 0.35); }
    .badge-pre { background: var(--info-bg); color: var(--info); border: 1px solid rgba(56, 189, 248, 0.4); font-size: 0.68rem; padding: 2px 6px; }

    .hero-regime {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 14px;
      padding: 16px 18px;
      border-radius: var(--radius);
      border: 1px solid var(--border);
      background: linear-gradient(135deg, #141c2f 0%, #101726 100%);
      margin-bottom: 12px;
    }

    .hero-regime.hero-danger { border-left: 4px solid var(--neg); }
    .hero-regime.hero-warn { border-left: 4px solid var(--warn); }
    .hero-regime.hero-info { border-left: 4px solid var(--info); }
    .hero-regime.hero-neutral { border-left: 4px solid var(--neutral); }

    .hero-title {
      font-size: 1.35rem;
      font-weight: 800;
      margin-top: 4px;
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
    }

    .band-box {
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
      align-items: stretch;
    }

    .band-pill {
      background: var(--bg-card-alt);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 8px 14px;
      text-align: center;
      min-width: 104px;
    }

    .band-pill.highlight {
      border-color: rgba(56, 189, 248, 0.55);
      background: rgba(56, 189, 248, 0.08);
    }

    .band-pill .lbl {
      font-size: 0.7rem;
      text-transform: uppercase;
      color: var(--text-muted);
    }

    .band-pill .val {
      font-size: 1.15rem;
      font-weight: 700;
      margin-top: 2px;
    }

    .alert-box {
      margin-top: 8px;
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--warn-bg);
      border: 1px solid rgba(245, 158, 11, 0.45);
      color: #fcd34d;
      font-size: 0.79rem;
      font-weight: 600;
    }

    .closed-banner {
      margin-top: 10px;
      padding: 10px 12px;
      border-radius: 8px;
      background: var(--warn-bg);
      border: 1px solid rgba(245, 158, 11, 0.4);
      color: #fcd34d;
      font-size: 0.82rem;
    }

    .pilares-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
      margin-top: 10px;
    }

    .pilar-item {
      background: var(--bg-card-alt);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }

    .pilar-item.ativo {
      border-color: rgba(245, 158, 11, 0.55);
      background: rgba(245, 158, 11, 0.08);
    }

    .pilar-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 6px;
      font-size: 0.82rem;
      font-weight: 700;
    }

    .pilar-detalhe {
      font-size: 0.77rem;
      color: var(--text-muted);
    }

    .milestones-list {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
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

    .milestone-name { font-size: 0.82rem; font-weight: 600; }
    .milestone-time { font-size: 0.76rem; color: var(--text-muted); }
    .milestone-status { font-size: 0.75rem; font-weight: 600; text-align: right; }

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
      padding: 9px 11px;
      background: var(--bg-card-alt);
      border-radius: 8px;
      border-left: 3px solid var(--warn);
      font-size: 0.82rem;
    }

    .cal-item.high { border-left-color: var(--neg); }

    .cal-empty {
      margin-top: 10px;
      padding: 11px;
      border-radius: 8px;
      background: var(--bg-card-alt);
      color: var(--text-muted);
      font-size: 0.82rem;
    }

    .stat-row {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      padding: 7px 0;
      border-bottom: 1px solid rgba(35, 45, 66, 0.7);
      font-size: 0.85rem;
      gap: 8px;
    }

    .stat-row:last-child { border-bottom: none; }

    .table-wrap {
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      margin-top: 10px;
      width: 100%;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.83rem;
      min-width: 640px;
    }

    th, td {
      padding: 9px 10px;
      text-align: right;
      border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }

    th {
      font-size: 0.72rem;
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
      font-size: 0.72rem;
      color: var(--text-muted);
    }

    button, a.btn {
      min-height: 44px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      padding: 0 14px;
      border-radius: 8px;
      cursor: pointer;
    }

    footer {
      margin-top: 8px;
      padding: 16px 14px;
      border-top: 1px solid var(--border);
      text-align: center;
      font-size: 0.79rem;
      color: var(--text-muted);
    }

    footer .legal {
      color: #cbd5e1;
      font-weight: 500;
      margin-bottom: 4px;
    }

    @media (max-width: 1024px) {
      .grid-4, .pilares-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .grid-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }

    @media (max-width: 767px) {
      body { padding: 10px 10px 28px; }
      .grid-4, .grid-3, .grid-2, .pilares-grid, .milestones-list {
        grid-template-columns: 1fr;
      }
      .meta-clock { text-align: left; }
      .kpi-value { font-size: 1.45rem; }
      .hero-title { font-size: 1.15rem; }
      .band-box { width: 100%; }
      .band-pill { flex: 1; min-width: 90px; }
    }
  </style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <div class="brand">
        <h1>Monitor Macro WIN — Regime de Amplitude &amp; Abertura Teórica ({{ vencimento.contrato }})</h1>
        <p>Volatilidade, Faixa Esperada 10 Anos (P25–P75), Paridade ADR/EWZ &amp; Gestão de Risco Intraday</p>
      </div>
      <div class="meta-clock">
        <div>Última atualização (BRT): <strong>{{ clock.timestamp_brt_str }}</strong></div>
        <div>Próxima prevista: <strong class="info">{{ clock.proxima_atualizacao_str }}</strong></div>
        <div>Relógio local: <strong id="live-brt-clock">--:--:--</strong> &bull; Recarrega em <span id="refresh-countdown">{{ refresh_html_segundos }}s</span></div>
      </div>
    </header>

    <!-- ZONA 1: DECISÃO RÁPIDA -->
    <section>
      <div class="zone-title">Zona 1 — Decisão Rápida, Regime de Amplitude &amp; Agenda</div>

      <div class="hero-regime hero-{{ regime_amplitude.cor }}">
        <div style="flex: 1; min-width: 240px;">
          <div class="card-label">Regime de Amplitude Esperada ({{ vencimento.contrato }})</div>
          <div class="hero-title">
            <span class="badge badge-{{ regime_amplitude.cor }}" style="font-size: 0.9rem; padding: 6px 14px;">
              {{ regime_amplitude.regime_amplitude }}
            </span>
            <span class="badge badge-neutral">Placar: {{ regime_amplitude.placar_amplitude }}/4</span>
            {% if vencimentos_b3.dia_vencimento_b3 %}
              <span class="badge badge-warn">{{ vencimentos_b3.vencimentos_hoje | join(" + ") }}</span>
            {% endif %}
          </div>
          <div class="kpi-sub">{{ regime_amplitude.motivo }}</div>
          <div class="kpi-sub" style="font-size: 0.76rem;">
            Perfil histórico aplicado: <strong>{{ faixa_amplitude.perfil_usado }}</strong> ({{ faixa_amplitude.amostra_perfil }} pregões em 10 anos de ^BVSP)
          </div>
        </div>

        <div class="band-box">
          <div class="band-pill">
            <div class="lbl">P25 (Contido)</div>
            <div class="val">{{ faixa_amplitude.amplitude_p25_pts | fmt_pts }} pts</div>
          </div>
          <div class="band-pill highlight">
            <div class="lbl">Mediana (P50)</div>
            <div class="val info">{{ faixa_amplitude.amplitude_p50_pts | fmt_pts }} pts</div>
          </div>
          <div class="band-pill">
            <div class="lbl">P75 (Expandido)</div>
            <div class="val">{{ faixa_amplitude.amplitude_p75_pts | fmt_pts }} pts</div>
          </div>
        </div>
      </div>

      <div class="grid-4" style="margin-bottom: 12px;">
        <div class="card">
          <div class="card-label">WIN Abertura Teórica ({{ vencimento.contrato }})</div>
          <div class="kpi-value">{{ win.win_teorico_pontos | fmt_pts }} pts</div>
          <div class="kpi-sub">
            IBOV Teórico: <strong>{{ win.ibov_teorico_pontos | fmt_pts }}</strong> ({{ win.ibov_teorico_var_pct | fmt_pct }})<br>
            Fech. IBOV: {{ win.ibov_fechamento | fmt_pts }} pts
          </div>
        </div>

        <div class="card">
          <div class="card-label">Gap Teórico &amp; Exaustão ATR(14)</div>
          <div class="kpi-value {{ win.gap_teorico_pontos | sign_class }}">
            {{ win.gap_teorico_pontos | fmt_pts(True) }} pts
          </div>
          <div class="kpi-sub">
            Gap %: <strong class="{{ win.gap_teorico_pct | sign_class }}">{{ win.gap_teorico_pct | fmt_pct }}</strong> &bull;
            Consumo ATR(14): <strong>{{ faixa_amplitude.gap_pct_atr_100 | fmt_num(1) }}%</strong>
          </div>
          {% if faixa_amplitude.alerta_exaustao_gap %}
            <div class="alert-box">
              Alerta de Exaustão: Gap consome ≥ {{ faixa_amplitude.limiar_exaustao_pct | fmt_num(0) }}% do ATR(14) — atenção a retorno à média.
            </div>
          {% endif %}
        </div>

        <div class="card">
          <div class="card-label">Carrego (Basis + Selic + DU)</div>
          <div class="kpi-value">+{{ win.basis_pontos | fmt_pts }} pts</div>
          <div class="kpi-sub">
            Selic: <strong>{{ selic_anual_pct | fmt_num(2) }}% a.a.</strong> ({{ selic_fonte }})<br>
            DU até {{ vencimento.data_vencimento or "venc." }}: <strong>{{ vencimento.dias_uteis }} DU</strong>
          </div>
        </div>

        <div class="card">
          <div class="card-label">Câmbio USD/BRL</div>
          <div class="kpi-value {{ win.usd_brl_var_pct | sign_class }}">
            R$ {{ win.usd_brl_atual | fmt_num(4) }}
          </div>
          <div class="kpi-sub">
            Variação: <strong class="{{ win.usd_brl_var_pct | sign_class }}">{{ win.usd_brl_var_pct | fmt_pct }}</strong><br>
            Fech. Anterior: R$ {{ win.usd_brl_fechamento | fmt_num(4) }}
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-label">Relógio Operacional (BRT) &amp; Abertura NYSE ({{ clock.nyse_abertura_brt }})</div>
          {% if clock.mercado_fechado %}
            <div class="closed-banner">
              <strong>Mercado B3 fechado ({{ clock.motivo_fechamento }})</strong> — Próximo pregão: {{ clock.proximo_pregao_str }}.
            </div>
          {% endif %}
          <div class="milestones-list">
            {% for m in clock.marcos %}
              <div class="milestone-item">
                <div>
                  <div class="milestone-name">{{ m.nome }}</div>
                  <div class="milestone-time">{{ m.hora_brt }} BRT</div>
                </div>
                <div class="milestone-status {{ 'info' if m.status == 'AGUARDANDO' else 'muted' }}">
                  {{ m.contagem }}
                </div>
              </div>
            {% endfor %}
          </div>
        </div>

        <div class="card">
          <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;">
            <div class="card-label">Calendário Econômico (USD / BRL) &amp; Vencimentos B3</div>
            {% if calendario.feriado_eua %}
              <span class="badge badge-warn">Feriado EUA (NYSE)</span>
            {% elif calendario.calendario_disponivel %}
              <span class="badge badge-info">JSON ({{ calendario.fonte }})</span>
            {% else %}
              <span class="badge badge-neutral">Indisponível</span>
            {% endif %}
          </div>

          {% if vencimentos_b3.dia_vencimento_b3 %}
            <div class="alert-box">
              Vencimento B3 hoje: {{ vencimentos_b3.vencimentos_hoje | join(" • ") }}
            </div>
          {% endif %}

          {% if calendario.eventos %}
            <div class="calendar-list">
              {% for ev in calendario.eventos %}
                <div class="cal-item {{ 'high' if ev.impacto_en == 'High' else '' }}">
                  <div>
                    <strong>{{ ev.hora_brt }}</strong> &bull; {{ ev.pais }} — {{ ev.evento }}
                    <span class="ticker-sub">Prev.: {{ ev.previsao }} | Ant.: {{ ev.anterior }}</span>
                  </div>
                  <span class="badge {{ 'badge-danger' if ev.impacto_en == 'High' else 'badge-warn' }}">
                    {{ ev.impacto }}
                  </span>
                </div>
              {% endfor %}
            </div>
          {% else %}
            <div class="cal-empty">{{ calendario.mensagem }}</div>
          {% endif %}
        </div>
      </div>
    </section>

    <!-- ZONA 2: CONTEXTO DE VOLATILIDADE, SETORES & NÍVEIS -->
    <section>
      <div class="zone-title">Zona 2 — Contexto de Volatilidade, Setores &amp; Níveis Críticos</div>

      <div class="card" style="margin-bottom: 12px;">
        <div class="card-label">Breakdown do Placar de Amplitude ({{ regime_amplitude.placar_amplitude }}/4)</div>
        <div class="pilares-grid">
          {% for p in regime_amplitude.pilares %}
            <div class="pilar-item {{ 'ativo' if p.ativo else '' }}">
              <div class="pilar-header">
                <span>{{ p.nome }}</span>
                <span class="badge {{ 'badge-warn' if p.ativo else 'badge-neutral' }}">
                  {{ '+1 ATIVO' if p.ativo else '0' }}
                </span>
              </div>
              <div class="pilar-detalhe">{{ p.detalhe }}</div>
            </div>
          {% endfor %}
        </div>
      </div>

      <div class="grid-3" style="margin-bottom: 12px;">
        {% for nome_setor in ['Commodities', 'Bancos', 'Externo'] %}
          {% set s = setores[nome_setor] %}
          <div class="card">
            <div class="card-label">Setor: {{ s.setor }} (Peso {{ s.peso_total_pct | fmt_num(0) }}%)</div>
            <div class="kpi-value {{ s.var_ponderada_pct | sign_class }}">
              {{ s.var_ponderada_pct | fmt_pct }}
            </div>
            <div class="kpi-sub">
              Impacto WIN: <strong class="{{ s.impacto_pontos | sign_class }}">{{ s.impacto_pontos | fmt_pts(True) }} pts</strong><br>
              Ativos: {{ s.ativos | join(", ") }}
            </div>
          </div>
        {% endfor %}
      </div>

      <div class="grid-2" style="margin-bottom: 12px;">
        <div class="card">
          <div class="card-label">Referências de Volatilidade — ^BVSP</div>
          <div class="stat-row"><span>ATR(5) / ATR(14)</span><strong>{{ atr_ibov.atr_5 | fmt_pts }} / {{ atr_ibov.atr_14 | fmt_pts }} pts</strong></div>
          <div class="stat-row"><span>Razão ATR(5) / ATR(14)</span><strong>{{ atr_ibov.atr_ratio | fmt_num(2) }}</strong></div>
          <div class="stat-row"><span>ATR(14) Ajustado WIN</span><strong>{{ faixa_amplitude.atr_14_win_pontos | fmt_pts }} pts</strong></div>
          <div class="stat-row"><span>Compressão Prévia</span><strong>{{ 'Inside Day' if compressao.inside_day else '' }}{{ ' + ' if (compressao.inside_day and compressao.nr7) else '' }}{{ 'NR7' if compressao.nr7 else '' }}{{ 'Nenhuma' if not compressao.comprimido else '' }}</strong></div>
          <div class="stat-row"><span>Último Fech. / Máx / Mín</span><strong>{{ atr_ibov.ultimo_fechamento | fmt_pts }} / {{ atr_ibov.ultima_maxima | fmt_pts }} / {{ atr_ibov.ultima_minima | fmt_pts }}</strong></div>
        </div>

        <div class="card">
          <div class="card-label">Referências de Volatilidade — EWZ (USD)</div>
          <div class="stat-row"><span>ATR(5) / ATR(14)</span><strong>{{ atr_ewz.atr_5 | fmt_num(2) }} / {{ atr_ewz.atr_14 | fmt_num(2) }}</strong></div>
          <div class="stat-row"><span>ATR(5)% / ATR(14)%</span><strong>{{ atr_ewz.atr_5_pct | fmt_pct(2, False) }} / {{ atr_ewz.atr_14_pct | fmt_pct(2, False) }}</strong></div>
          <div class="stat-row"><span>Último Fechamento EWZ</span><strong>US$ {{ atr_ewz.ultimo_fechamento | fmt_num(2) }}</strong></div>
          <div class="stat-row"><span>Próximos Vencimentos B3 (Mês)</span><strong>Opções {{ vencimentos_b3.vencimento_opcoes_mes }} | WDO {{ vencimentos_b3.rolagem_wdo_mes }}</strong></div>
        </div>
      </div>

      <div class="card" style="margin-bottom: 12px;">
        <div class="card-label">Componentes do IBOV Teórico (Paridade ADR/EWZ &amp; Globais β={{ "%.2f"|format(beta_sp500) }})</div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ativo</th>
                <th>Peso</th>
                <th>Atual</th>
                <th>Var. %</th>
                <th>Ajust. %</th>
                <th>Impacto WIN</th>
                <th>Sessão 24h (Mín–Máx)</th>
                <th>Dia Ant. (Mín–Máx)</th>
              </tr>
            </thead>
            <tbody>
              {% for a in win.resultados_ativos %}
                <tr>
                  <td>
                    <strong>{{ a.nome }}</strong>
                    {% if a.fonte_preco == 'PRE' %}<span class="badge badge-pre">PRE</span>{% endif %}
                    <span class="ticker-sub">{{ a.ticker }} &bull; {{ a.setor }}</span>
                  </td>
                  <td>{{ (a.peso * 100) | fmt_num(0) }}%</td>
                  <td>{{ a.preco_atual | fmt_num(2) }}</td>
                  <td class="{{ a.var_pct | sign_class }}">{{ a.var_pct | fmt_pct }}</td>
                  <td class="{{ a.var_ajustada_pct | sign_class }}">{{ a.var_ajustada_pct | fmt_pct }}</td>
                  <td class="{{ a.impacto_pontos | sign_class }}"><strong>{{ a.impacto_pontos | fmt_pts(True) }}</strong></td>
                  <td>{{ a.sessao_atual_min | fmt_num(2) }} – {{ a.sessao_atual_max | fmt_num(2) }}</td>
                  <td>{{ a.dia_anterior_min | fmt_num(2) }} – {{ a.dia_anterior_max | fmt_num(2) }}</td>
                </tr>
              {% endfor %}
            </tbody>
            <tfoot>
              <tr>
                <td>Total Teórico</td>
                <td>100%</td>
                <td>—</td>
                <td>—</td>
                <td class="{{ win.ibov_teorico_var_pct | sign_class }}">{{ win.ibov_teorico_var_pct | fmt_pct }}</td>
                <td class="{{ win.gap_teorico_pontos | sign_class }}">{{ win.gap_teorico_pontos | fmt_pts(True) }} pts</td>
                <td colspan="2">—</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-label">Indicadores de Contexto Macro &amp; Futuros 24h</div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Indicador</th>
                <th>Setor</th>
                <th>Atual</th>
                <th>Var. %</th>
                <th>Sessão 24h (Mín–Máx)</th>
                <th>Dia Ant. (Mín–Máx)</th>
              </tr>
            </thead>
            <tbody>
              {% for c in contexto %}
                <tr>
                  <td><strong>{{ c.nome }}</strong><span class="ticker-sub">{{ c.ticker }}</span></td>
                  <td>{{ c.setor }}</td>
                  <td>{{ c.preco_atual | fmt_num(2) }}</td>
                  <td class="{{ c.var_pct | sign_class }}">{{ c.var_pct | fmt_pct }}</td>
                  <td>{{ c.sessao_atual_min | fmt_num(2) }} – {{ c.sessao_atual_max | fmt_num(2) }}</td>
                  <td>{{ c.dia_anterior_min | fmt_num(2) }} – {{ c.dia_anterior_max | fmt_num(2) }}</td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ZONA 3: AUDITORIA RECENTE -->
    <section>
      <div class="zone-title">Zona 3 — Auditoria Recente (Últimos 5 Pregões)</div>
      <div class="card">
        {% if auditoria.registros %}
          <div class="kpi-sub" style="margin-top: 0; margin-bottom: 8px;">
            Pregões auditados: <strong>{{ auditoria.total_auditado }}</strong> &bull;
            Erro médio absoluto (abertura): <strong>{{ auditoria.erro_medio_abs_pontos | fmt_pts }} pts</strong>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Pregão</th>
                  <th>Hora Proj.</th>
                  <th>Regime</th>
                  <th>IBOV Teórico</th>
                  <th>Abertura Real</th>
                  <th>Erro (pts)</th>
                  <th>Faixa P25–P75</th>
                  <th>Amplitude Real</th>
                </tr>
              </thead>
              <tbody>
                {% for r in auditoria.registros %}
                  <tr>
                    <td><strong>{{ r.data_pregao }}</strong></td>
                    <td>{{ r.hora_projecao }}</td>
                    <td>{{ r.regime_amplitude }}</td>
                    <td>{{ r.ibov_teorico | fmt_pts }}</td>
                    <td>{{ r.ibov_abertura_real | fmt_pts }}</td>
                    <td class="{{ r.erro_pontos | sign_class }}">{{ r.erro_pontos | fmt_pts(True) }}</td>
                    <td>
                      {% if r.amplitude_p25_pts is not none and r.amplitude_p75_pts is not none %}
                        {{ r.amplitude_p25_pts | fmt_pts }} – {{ r.amplitude_p75_pts | fmt_pts }}
                      {% else %}
                        —
                      {% endif %}
                    </td>
                    <td>{{ r.amplitude_real_pts | fmt_pts }} pts</td>
                  </tr>
                {% endfor %}
              </tbody>
            </table>
          </div>
        {% else %}
          <div class="cal-empty">
            Ainda não há pregões completos com projeção (08h50–08h59 BRT) e abertura real registrados em <code>data/snapshots.csv</code>.
          </div>
        {% endif %}
      </div>
    </section>

    <footer>
      <div class="legal">Ferramenta quantitativa de caráter exclusivamente educacional e informativo. Não constitui recomendação de compra ou venda de ativos.</div>
      <div>Dados públicos: Yahoo Finance, Banco Central do Brasil (Selic SGS 432) e ForexFactory JSON.</div>
    </footer>
  </div>

  <script>
    (function () {
      var refreshSec = {{ refresh_html_segundos }};
      var cdEl = document.getElementById("refresh-countdown");
      var clockEl = document.getElementById("live-brt-clock");

      function updateClock() {
        var now = new Date();
        if (clockEl) {
          clockEl.textContent = now.toLocaleTimeString("pt-BR", { timeZone: "America/Sao_Paulo" });
        }
        if (cdEl && refreshSec > 0) {
          refreshSec -= 1;
          cdEl.textContent = refreshSec + "s";
        }
      }
      updateClock();
      setInterval(updateClock, 1000);
    })();
  </script>
</body>
</html>
"""


def render_dashboard_html(
    results: dict[str, Any],
    beta_sp500: float,
    output_path: Path | str | None = None,
) -> Path:
    """Renderiza docs/index.html a partir do dicionário de resultados calculados."""
    target = Path(output_path) if output_path is not None else DEFAULT_HTML_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    env = Environment(autoescape=select_autoescape(["html", "xml"]))
    env.filters["fmt_num"] = _fmt_num
    env.filters["fmt_pts"] = _fmt_pts
    env.filters["fmt_pct"] = _fmt_pct
    env.filters["sign_class"] = _sign_class

    template = env.from_string(DASHBOARD_TEMPLATE)
    html = template.render(beta_sp500=beta_sp500, **results)

    with target.open("w", encoding="utf-8") as fh:
        fh.write(html)
    return target
