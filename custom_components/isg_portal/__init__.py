"""The ISG Portal integration: read-only values from the Tecalor / Stiebel Eltron ISG web portal."""

from __future__ import annotations

from datetime import timedelta

import aiohttp
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import IsgPortalClient
from .const import (
    CONF_LIVE_INTERVAL,
    CONF_SETTINGS_INTERVAL,
    DEFAULT_LIVE_INTERVAL,
    DEFAULT_SETTINGS_INTERVAL,
    REQUEST_TIMEOUT,
)
from .coordinator import IsgLiveCoordinator, IsgPortalConfigEntry, IsgPortalData, IsgSettingsCoordinator
from .entity import build_device_info

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: IsgPortalConfigEntry) -> bool:
    """Set up ISG Portal from a config entry."""
    # Own session with its own cookie jar; unsafe=True because the ISG is addressed by IP,
    # and aiohttp ignores cookies from IP hosts otherwise. The session is closed on unload.
    session = async_create_clientsession(hass, cookie_jar=aiohttp.CookieJar(unsafe=True))
    client = IsgPortalClient(
        session,
        entry.data[CONF_HOST],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        timeout=REQUEST_TIMEOUT.total_seconds(),
    )
    live = IsgLiveCoordinator(
        hass,
        entry,
        client,
        timedelta(seconds=entry.options.get(CONF_LIVE_INTERVAL, DEFAULT_LIVE_INTERVAL)),
    )
    settings = IsgSettingsCoordinator(
        hass,
        entry,
        client,
        timedelta(seconds=entry.options.get(CONF_SETTINGS_INTERVAL, DEFAULT_SETTINGS_INTERVAL)),
    )
    # Settings first: the version page provides the device information.
    await settings.async_config_entry_first_refresh()
    await live.async_config_entry_first_refresh()

    mac = entry.unique_id
    assert mac is not None  # set by the config flow
    entry.runtime_data = IsgPortalData(
        client=client,
        mac=mac,
        live=live,
        settings=settings,
        device_info=build_device_info(mac, client.base_url, settings.data),
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: IsgPortalConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
