"""Data update coordinators for the ISG Portal integration.

Two coordinators share one client (and with it one lock, so pages are fetched strictly
one after another):

* ``IsgLiveCoordinator`` reads the status and info pages about once a minute.
* ``IsgSettingsCoordinator`` reads the version page and the settings pages about once an
  hour. After the first refresh it only fetches settings pages that have at least one
  enabled entity (entities register their page as coordinator context).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import IsgAuthError, IsgError, IsgPortalClient
from .const import DOMAIN, LIVE_PAGES, PAGE_HEAT_PUMP, PAGE_VERSIONS, SETTINGS_PAGES
from .parser import (
    InfoPage,
    ParseError,
    SettingsPage,
    parse_brand,
    parse_info_page,
    parse_settings_page,
    to_kwh,
)
from .totals import MonotonicTotal

_LOGGER = logging.getLogger(__name__)

# key -> (table, sum label, day label) on page 1,1
TOTALS: dict[str, tuple[str, str, str]] = {
    "heat_heating_total": ("WÄRMEMENGE", "WM HEIZEN SUMME", "WM HEIZEN TAG"),
    "heat_dhw_total": ("WÄRMEMENGE", "WM WW SUMME", "WM WW TAG"),
    "heat_recovery_total": ("WÄRMEMENGE", "WM WRG SUMME", "WM WRG TAG"),
    "consumed_heating_total": ("LEISTUNGSAUFNAHME", "P HEIZUNG SUMME", "P HEIZUNG TAG"),
    "consumed_dhw_total": ("LEISTUNGSAUFNAHME", "P WW SUMME", "P WW TAG"),
}


@dataclass
class LiveData:
    """Parsed live pages and the filtered energy totals."""

    pages: dict[str, InfoPage]
    totals: dict[str, Decimal] = field(default_factory=dict)


@dataclass
class SettingsData:
    """Parsed version page and settings pages (only the pages that were fetched)."""

    versions: InfoPage
    brand: str | None = None
    pages: dict[str, SettingsPage] = field(default_factory=dict)


@dataclass
class IsgPortalData:
    """Runtime data of a config entry."""

    client: IsgPortalClient
    mac: str
    live: IsgLiveCoordinator
    settings: IsgSettingsCoordinator
    device_info: DeviceInfo


type IsgPortalConfigEntry = ConfigEntry[IsgPortalData]


class IsgLiveCoordinator(DataUpdateCoordinator[LiveData]):
    """Read the status and info pages."""

    config_entry: IsgPortalConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: IsgPortalConfigEntry,
        client: IsgPortalClient,
        update_interval: timedelta,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} live",
            update_interval=update_interval,
        )
        self.client = client
        self._totals = {key: MonotonicTotal() for key in TOTALS}

    async def _async_update_data(self) -> LiveData:
        try:
            html = await self.client.async_get_pages(LIVE_PAGES)
        except IsgAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except IsgError as err:
            raise UpdateFailed(str(err)) from err
        pages = {page: parse_info_page(text) for page, text in html.items()}
        for page, info in pages.items():
            if not info.tables:
                raise UpdateFailed(f"page {page} has no info tables")
        return LiveData(pages, self._update_totals(pages[PAGE_HEAT_PUMP]))

    def _update_totals(self, info: InfoPage) -> dict[str, Decimal]:
        totals: dict[str, Decimal] = {}
        for key, (table, sum_label, day_label) in TOTALS.items():
            try:
                reading = to_kwh(info.quantity(table, sum_label)) + to_kwh(info.quantity(table, day_label))
            except ParseError as err:
                _LOGGER.debug("No total for %s: %s", key, err)
                continue
            accepted = self._totals[key].update(reading)
            if accepted != reading:
                _LOGGER.debug("Total %s: reading %s held back, keeping %s", key, reading, accepted)
            totals[key] = accepted
        return totals


class IsgSettingsCoordinator(DataUpdateCoordinator[SettingsData]):
    """Read the version page and the settings pages."""

    config_entry: IsgPortalConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: IsgPortalConfigEntry,
        client: IsgPortalClient,
        update_interval: timedelta,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} settings",
            update_interval=update_interval,
        )
        self.client = client

    def _pages_to_fetch(self) -> list[str]:
        """Settings pages with at least one enabled entity; all of them before entities exist."""
        wanted = set(self.async_contexts())
        if not wanted:
            return list(SETTINGS_PAGES)
        return [page for page in SETTINGS_PAGES if page in wanted]

    async def _async_update_data(self) -> SettingsData:
        pages = [PAGE_VERSIONS, *self._pages_to_fetch()]
        try:
            html = await self.client.async_get_pages(pages)
        except IsgAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except IsgError as err:
            raise UpdateFailed(str(err)) from err
        versions_html = html.pop(PAGE_VERSIONS)
        versions = parse_info_page(versions_html)
        if not versions.tables:
            raise UpdateFailed(f"page {PAGE_VERSIONS} has no info tables")
        settings = {}
        for page, text in html.items():
            parsed = parse_settings_page(text)
            if not parsed.settings:
                # Only the entities of this page become unavailable.
                _LOGGER.warning("Settings page %s has no parameters, skipping it", page)
                continue
            settings[page] = parsed
        return SettingsData(versions, parse_brand(versions_html), settings)
