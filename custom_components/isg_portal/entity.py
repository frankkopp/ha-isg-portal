"""Base entity and value helpers for the ISG Portal integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
import logging
import re
from typing import Any

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEVICE_NAME, DOMAIN
from .coordinator import (
    IsgLiveCoordinator,
    IsgPortalData,
    IsgSettingsCoordinator,
    LiveData,
    SettingsData,
)
from .parser import InfoPage, ParseError, Setting, to_kwh

_LOGGER = logging.getLogger(__name__)

LIVE = "live"
SETTINGS = "settings"

_MODEL_PREFIX = {"Tecalor": "THZ", "Stiebel Eltron": "LWZ"}


def build_device_info(mac: str, base_url: str, settings: SettingsData) -> DeviceInfo:
    """Device info from the version page (controller type and software, brand)."""
    versions = settings.versions
    model_id: str | None = None
    sw_version: str | None = None
    if versions.has_table("REGLER"):
        model_id = next((e.label for e in versions.entries("REGLER") if not e.value), None)
        entry = versions.get("REGLER", "SOFTWARESTAND")
        sw_version = entry.value if entry else None
    model = model_id
    if model_id:
        pretty = re.sub(r"^(\d+)\s*(\S)", r"\1 \2", model_id)  # "403SOL" -> "403 SOL"
        prefix = _MODEL_PREFIX.get(settings.brand or "")
        model = f"{prefix} {pretty}" if prefix and pretty[:1].isdigit() else pretty
    return DeviceInfo(
        identifiers={(DOMAIN, mac)},
        connections={(CONNECTION_NETWORK_MAC, mac)},
        name=DEVICE_NAME,
        manufacturer=settings.brand,
        model=model,
        model_id=model_id,
        sw_version=sw_version,
        configuration_url=base_url,
    )


# --------------------------------------------------------------------------- value functions
# Each function takes the coordinator data and returns the value, or raises ParseError
# (or KeyError for a page that was not fetched) when the value is not available.

ValueFn = Callable[[Any], Any]


def _live_page(data: LiveData, page: str) -> InfoPage:
    return data.pages[page]


def info_number(page: str, table: str, label: str, unit: str | None, energy: bool = False) -> ValueFn:
    """A number from an info table; checks the unit shown on the page."""

    def fn(data: LiveData) -> Decimal:
        quantity = _live_page(data, page).quantity(table, label)
        if energy:
            return to_kwh(quantity)
        if quantity.unit != unit:
            raise ParseError(f"{label}: unit {quantity.unit!r}, expected {unit!r}")
        return quantity.value

    return fn


def info_labels(page: str, table: str) -> ValueFn:
    """All labels of a status table."""

    def fn(data: LiveData) -> list[str]:
        return _live_page(data, page).labels(table)

    return fn


def info_has_label(page: str, table: str, label: str) -> ValueFn:
    """True if a status table lists this label."""

    def fn(data: LiveData) -> bool:
        return label in _live_page(data, page).labels(table)

    return fn


def total(key: str) -> ValueFn:
    """A filtered energy total computed by the live coordinator."""

    def fn(data: LiveData) -> Decimal:
        return data.totals[key]

    return fn


def _setting(data: SettingsData, page: str, key: str) -> Setting:
    return data.pages[page].get(key)


def setting_number(page: str, key: str, unit: str | None) -> ValueFn:
    """A numeric setting; checks the unit shown on the page."""

    def fn(data: SettingsData) -> Decimal:
        setting = _setting(data, page, key)
        if setting.unit != unit:
            raise ParseError(f"calval{key}: unit {setting.unit!r}, expected {unit!r}")
        value = setting.value
        if not isinstance(value, Decimal):
            raise ParseError(f"calval{key}: no numeric value")
        return value

    return fn


def setting_option(page: str, key: str, states: dict[str, str]) -> ValueFn:
    """A selection setting mapped from its option value to a state key."""

    def fn(data: SettingsData) -> str:
        setting = _setting(data, page, key)
        selected = setting.selected
        if selected is None:  # fall back to the displayed text
            selected = next((v for v, label in setting.options.items() if label == setting.raw), None)
        if selected not in states:
            raise ParseError(f"calval{key}: unknown option {selected!r} ({setting.raw!r})")
        return states[selected]

    return fn


def setting_on(page: str, key: str) -> ValueFn:
    """An EIN/AUS selection setting as bool (option value "1" = on)."""
    option = setting_option(page, key, {"0": "off", "1": "on"})

    def fn(data: SettingsData) -> bool:
        return option(data) == "on"

    return fn


def version_value(table: str, label: str) -> ValueFn:
    """A value from the version page (2,1)."""

    def fn(data: SettingsData) -> str:
        return data.versions.value(table, label)

    return fn


def isg_version(data: SettingsData) -> str:
    """ISG firmware version, e.g. "12.6.6.0"."""
    keys = ("HAUPTVERSIONSNUMMER", "NEBENVERSIONSNUMMER", "REVISIONSNUMMER", "BUILDNUMMER")
    return ".".join(data.versions.value("ISG", k) for k in keys)


def can_problem(data: SettingsData) -> bool:
    """True if the CAN status is anything other than OK."""
    return data.versions.labels("CAN-STATUS") != ["OK"]


# --------------------------------------------------------------------------- base entity


@dataclass(frozen=True, kw_only=True)
class IsgEntityDescriptionMixin:
    """Fields shared by all ISG Portal entity descriptions."""

    source: str  # LIVE or SETTINGS
    page: str  # portal page the value comes from (coordinator context)
    value_fn: ValueFn


class IsgPortalEntity(CoordinatorEntity[IsgLiveCoordinator | IsgSettingsCoordinator]):
    """An entity whose value comes from one page of the portal."""

    _attr_has_entity_name = True
    entity_description: EntityDescription

    def __init__(self, data: IsgPortalData, description: Any, platform: str) -> None:
        """Initialize from the entry's runtime data and an entity description."""
        coordinator = data.live if description.source == LIVE else data.settings
        super().__init__(coordinator, context=description.page)
        self.entity_description = description
        self._attr_unique_id = f"{data.mac}_{description.key}"
        self._attr_device_info = data.device_info
        # Fixed English entity IDs, independent of the language Home Assistant runs in.
        self.entity_id = f"{platform}.isg_portal_{description.key}"
        self._value: Any = None
        self._value_ok = False
        self._warned = False
        if coordinator.data is not None:
            self._read_value()

    @property
    def available(self) -> bool:
        """Available while the coordinator works and the value could be read."""
        return super().available and self._value_ok

    def _read_value(self) -> None:
        try:
            self._value = self.entity_description.value_fn(self.coordinator.data)
        except (ParseError, KeyError) as err:
            self._value, self._value_ok = None, False
            if not self._warned:
                _LOGGER.warning("%s: value not available: %s", self.entity_id, err)
                self._warned = True
            return
        self._value_ok = True
        self._warned = False

    def _handle_coordinator_update(self) -> None:
        self._read_value()
        super()._handle_coordinator_update()
