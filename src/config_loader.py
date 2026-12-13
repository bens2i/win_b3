"""Carregamento e validação de configuração do Monitor Macro WIN."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "ativos_pesos.json"

VALID_COMPONENT_TYPES = {"adr", "etf_brl", "indice_global"}

REQUIRED_TOP_KEYS = (
    "referencia_b3",
    "parametros_amplitude",
    "componentes_ibov",
    "indicadores_contexto",
)

REQUIRED_REF_KEYS = (
    "ticker_ibov",
    "ticker_dolar",
    "beta_sp500",
    "refresh_html_segundos",
    "dias_uteis_vencimento_fallback",
)

REQUIRED_AMPLITUDE_KEYS = (
    "anos_historico_ibov",
    "limiar_atr_ratio",
    "limiar_es_var_pct",
    "limiar_dxy_var_pct",
    "limiar_vix_nivel",
    "limiar_vix_var_pct",
    "limiar_gap_exaustao_atr_pct",
)


def validate_config(config: dict[str, Any]) -> dict[str, Any]:
    """Valida a estrutura da configuração e garante soma de pesos == 1.0."""
    if not isinstance(config, dict):
        raise ValueError("Configuração inválida: esperado objeto JSON no nível raiz.")

    for key in REQUIRED_TOP_KEYS:
        if key not in config:
            raise ValueError(f"Chave obrigatória ausente na configuração: '{key}'.")

    ref = config["referencia_b3"]
    if not isinstance(ref, dict):
        raise ValueError("'referencia_b3' deve ser um objeto JSON.")
    for key in REQUIRED_REF_KEYS:
        if key not in ref:
            raise ValueError(f"Chave obrigatória ausente em 'referencia_b3': '{key}'.")

    amp = config["parametros_amplitude"]
    if not isinstance(amp, dict):
        raise ValueError("'parametros_amplitude' deve ser um objeto JSON.")
    for key in REQUIRED_AMPLITUDE_KEYS:
        if key not in amp:
            raise ValueError(
                f"Chave obrigatória ausente em 'parametros_amplitude': '{key}'."
            )

    componentes = config["componentes_ibov"]
    if not isinstance(componentes, list) or not componentes:
        raise ValueError("'componentes_ibov' deve ser uma lista não vazia.")

    required_comp_keys = ("id", "nome", "ticker", "tipo", "setor", "peso")
    seen_ids: set[str] = set()
    for idx, item in enumerate(componentes):
        if not isinstance(item, dict):
            raise ValueError(f"Item {idx} de 'componentes_ibov' deve ser um objeto.")
        for key in required_comp_keys:
            if key not in item:
                raise ValueError(
                    f"Chave '{key}' ausente no componente índice {idx} de 'componentes_ibov'."
                )
        if item["id"] in seen_ids:
            raise ValueError(f"ID duplicado em 'componentes_ibov': '{item['id']}'.")
        seen_ids.add(item["id"])

        if item["tipo"] not in VALID_COMPONENT_TYPES:
            raise ValueError(
                f"Tipo inválido '{item['tipo']}' para componente '{item['id']}'. "
                f"Permitidos: {sorted(VALID_COMPONENT_TYPES)}."
            )
        peso = float(item["peso"])
        if peso <= 0:
            raise ValueError(
                f"Peso deve ser positivo para componente '{item['id']}', recebido {peso}."
            )

    soma_pesos = sum(float(item["peso"]) for item in componentes)
    if abs(soma_pesos - 1.0) >= 1e-6:
        raise ValueError(
            f"Soma dos pesos de 'componentes_ibov' deve ser 1.00 (obtido: {soma_pesos:.8f})."
        )

    indicadores = config["indicadores_contexto"]
    if not isinstance(indicadores, list):
        raise ValueError("'indicadores_contexto' deve ser uma lista.")
    required_ind_keys = ("id", "nome", "ticker", "setor", "futuro_24h")
    for idx, item in enumerate(indicadores):
        if not isinstance(item, dict):
            raise ValueError(
                f"Item {idx} de 'indicadores_contexto' deve ser um objeto."
            )
        for key in required_ind_keys:
            if key not in item:
                raise ValueError(
                    f"Chave '{key}' ausente no indicador índice {idx} de 'indicadores_contexto'."
                )

    return config


def load_config(config_path: Path | str | None = None) -> dict[str, Any]:
    """Carrega e valida o arquivo JSON de ativos e pesos."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo de configuração não encontrado: {path}")

    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)

    return validate_config(data)
