"""Binary sensors of the ISG Portal integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PAGE_STATUS, PAGE_VERSIONS
from .coordinator import IsgPortalConfigEntry
from .entity import (
    LIVE,
    SETTINGS,
    IsgEntityDescriptionMixin,
    IsgPortalEntity,
    can_problem,
    info_has_label,
    setting_on,
)

PARALLEL_UPDATES = 0  # coordinator based

DIAG = EntityCategory.DIAGNOSTIC
RUNNING = BinarySensorDeviceClass.RUNNING


@dataclass(frozen=True, kw_only=True)
class IsgBinarySensorEntityDescription(IsgEntityDescriptionMixin, BinarySensorEntityDescription):
    """Description of an ISG Portal binary sensor."""


def _status(
    key: str, table: str, label: str, *, device_class: BinarySensorDeviceClass | None = None, diagnostic: bool
) -> IsgBinarySensorEntityDescription:
    return IsgBinarySensorEntityDescription(
        key=key,
        translation_key=key,
        source=LIVE,
        page=PAGE_STATUS,
        value_fn=info_has_label(PAGE_STATUS, table, label),
        device_class=device_class,
        entity_category=DIAG if diagnostic else None,
    )


def _setting_on(
    key: str, page: str, calval: str, *, enabled: bool = True
) -> IsgBinarySensorEntityDescription:
    return IsgBinarySensorEntityDescription(
        key=key,
        translation_key=key,
        source=SETTINGS,
        page=page,
        value_fn=setting_on(page, calval),
        entity_category=DIAG,
        entity_registry_enabled_default=enabled,
    )


BINARY_SENSORS: tuple[IsgBinarySensorEntityDescription, ...] = (
    # ---- live: status page (2,0)
    _status("ventilation_hx_defrost", "ANLAGENSTATUS", "ABTAUEN LL-WT", diagnostic=False),
    _status("status_switching_program", "BETRIEBSSTATUS", "SCHALTPROGRAMM AKTIV", diagnostic=True),
    _status("status_compressor", "BETRIEBSSTATUS", "VERDICHTER", device_class=RUNNING, diagnostic=True),
    _status("status_heating", "BETRIEBSSTATUS", "HEIZEN", device_class=RUNNING, diagnostic=True),
    _status("status_hk_pump", "BETRIEBSSTATUS", "HEIZKREISPUMPE", device_class=RUNNING, diagnostic=True),
    # ---- versions (2,1)
    IsgBinarySensorEntityDescription(
        key="can_status",
        translation_key="can_status",
        source=SETTINGS,
        page=PAGE_VERSIONS,
        value_fn=can_problem,
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=DIAG,
    ),
    # ---- settings with EIN/AUS options
    _setting_on("dhw_buffer_mode", "4,1,1", "114"),
    _setting_on("dhw_eco", "4,1,1", "116"),
    _setting_on("passive_cooling_exhaust", "4,2,3", "179", enabled=False),
    _setting_on("solar_enabled", "4,3", "75"),
    _setting_on("collector_protection", "4,3,1", "180", enabled=False),
    _setting_on("sg_ready_enabled", "4,4", "60305", enabled=False),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IsgPortalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    data = entry.runtime_data
    async_add_entities(IsgPortalBinarySensor(data, description) for description in BINARY_SENSORS)


class IsgPortalBinarySensor(IsgPortalEntity, BinarySensorEntity):
    """A binary sensor with a value from the ISG portal."""

    entity_description: IsgBinarySensorEntityDescription

    def __init__(self, data: Any, description: IsgBinarySensorEntityDescription) -> None:
        """Initialize the binary sensor."""
        super().__init__(data, description, Platform.BINARY_SENSOR)

    @property
    def is_on(self) -> bool | None:
        """State read from the portal."""
        return self._value
