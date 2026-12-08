"""Diagnostics for the ISG Portal integration."""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .coordinator import IsgPortalConfigEntry

TO_REDACT = {
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    "unique_id",
    "connections",
    "identifiers",
    "configuration_url",
}


def _jsonable(value: Any) -> Any:
    """Make parsed data JSON serializable (Decimal -> str, sets/tuples -> lists)."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    return value


def _coordinator_info(coordinator: Any) -> dict[str, Any]:
    return {
        "last_update_success": coordinator.last_update_success,
        "update_interval": str(coordinator.update_interval),
        "last_exception": repr(coordinator.last_exception) if coordinator.last_exception else None,
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: IsgPortalConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry: parsed portal data, credentials redacted."""
    data = entry.runtime_data
    live = data.live.data
    settings = data.settings.data
    return async_redact_data(
        _jsonable(
            {
                "entry": {
                    "data": dict(entry.data),
                    "options": dict(entry.options),
                    "unique_id": entry.unique_id,
                },
                "device_info": dict(data.device_info),
                "live": {
                    **_coordinator_info(data.live),
                    "pages": {page: asdict(info) for page, info in live.pages.items()} if live else None,
                    "totals": {k: str(v) for k, v in live.totals.items()} if live else None,
                },
                "settings": {
                    **_coordinator_info(data.settings),
                    "brand": settings.brand if settings else None,
                    "versions": asdict(settings.versions) if settings else None,
                    "pages": {
                        page: {key: asdict(s) for key, s in parsed.settings.items()}
                        for page, parsed in settings.pages.items()
                    }
                    if settings
                    else None,
                },
            }
        ),
        TO_REDACT,
    )
