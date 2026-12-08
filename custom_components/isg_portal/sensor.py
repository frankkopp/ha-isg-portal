"""Sensors of the ISG Portal integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    Platform,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PAGE_HEAT_PUMP, PAGE_STATUS, PAGE_SYSTEM, PAGE_VERSIONS
from .coordinator import IsgPortalConfigEntry
from .entity import (
    LIVE,
    SETTINGS,
    IsgEntityDescriptionMixin,
    IsgPortalEntity,
    info_labels,
    info_number,
    isg_version,
    setting_number,
    setting_option,
    total,
    version_value,
)

PARALLEL_UPDATES = 0  # coordinator based


@dataclass(frozen=True, kw_only=True)
class IsgSensorEntityDescription(IsgEntityDescriptionMixin, SensorEntityDescription):
    """Description of an ISG Portal sensor."""

    attributes_fn: Any = None  # data -> dict of extra state attributes


DIAG = EntityCategory.DIAGNOSTIC
TEMP = SensorDeviceClass.TEMPERATURE
DELTA = SensorDeviceClass.TEMPERATURE_DELTA
DURATION = SensorDeviceClass.DURATION
FLOW = SensorDeviceClass.VOLUME_FLOW_RATE
C = UnitOfTemperature.CELSIUS
K = UnitOfTemperature.KELVIN

# HA unit for each unit text the portal shows on settings pages
_SETTING_UNITS: dict[str, tuple[str, SensorDeviceClass | None]] = {
    "°C": (C, TEMP),
    "K": (K, DELTA),
    "min": (UnitOfTime.MINUTES, DURATION),
    "h": (UnitOfTime.HOURS, DURATION),
    "s": (UnitOfTime.SECONDS, DURATION),
    "d": (UnitOfTime.DAYS, DURATION),
    "ms": (UnitOfTime.MILLISECONDS, DURATION),
    "m³/h": (UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR, FLOW),
    "%": (PERCENTAGE, None),
    "Kmin": ("K·min", None),
}


def _status_text(labels: list[str]) -> str:
    return ", ".join(labels) if labels else "-"


def _live_status(key: str, table: str, *, diagnostic: bool) -> IsgSensorEntityDescription:
    labels = info_labels(PAGE_STATUS, table)
    return IsgSensorEntityDescription(
        key=key,
        translation_key=key,
        source=LIVE,
        page=PAGE_STATUS,
        value_fn=lambda data: _status_text(labels(data)),
        attributes_fn=lambda data: {"entries": labels(data)},
        entity_category=DIAG if diagnostic else None,
    )


def _live_measurement(
    key: str, label: str, unit_on_page: str, unit: str, device_class: SensorDeviceClass | None, **kwargs: Any
) -> IsgSensorEntityDescription:
    return IsgSensorEntityDescription(
        key=key,
        translation_key=key,
        source=LIVE,
        page=PAGE_HEAT_PUMP,
        value_fn=info_number(PAGE_HEAT_PUMP, "PROZESSWERTE", label, unit_on_page),
        native_unit_of_measurement=unit,
        device_class=device_class,
        state_class=SensorStateClass.MEASUREMENT,
        **kwargs,
    )


def _energy_today(key: str, table: str, label: str) -> IsgSensorEntityDescription:
    # No state_class: the day register keeps a fractional rest at midnight, which a
    # total/total_increasing statistic would count again. Use the *_total sensors instead.
    return IsgSensorEntityDescription(
        key=key,
        translation_key=key,
        source=LIVE,
        page=PAGE_HEAT_PUMP,
        value_fn=info_number(PAGE_HEAT_PUMP, table, label, None, energy=True),
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        suggested_display_precision=3,
    )


def _energy_total(key: str) -> IsgSensorEntityDescription:
    return IsgSensorEntityDescription(
        key=key,
        translation_key=key,
        source=LIVE,
        page=PAGE_HEAT_PUMP,
        value_fn=total(key),
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=3,
    )


def _setting(
    key: str,
    page: str,
    calval: str,
    unit_on_page: str | None,
    *,
    enabled: bool = True,
    offset: bool = False,
) -> IsgSensorEntityDescription:
    """A numeric setting. ``offset`` marks a °C value that is a shift, not a temperature."""
    unit, device_class = _SETTING_UNITS.get(unit_on_page or "", (None, None))
    if offset:
        device_class = DELTA
    return IsgSensorEntityDescription(
        key=key,
        translation_key=key,
        source=SETTINGS,
        page=page,
        value_fn=setting_number(page, calval, unit_on_page),
        native_unit_of_measurement=unit,
        device_class=device_class,
        entity_category=DIAG,
        entity_registry_enabled_default=enabled,
    )


def _setting_enum(
    key: str, page: str, calval: str, states: dict[str, str], *, enabled: bool = True
) -> IsgSensorEntityDescription:
    return IsgSensorEntityDescription(
        key=key,
        translation_key=key,
        source=SETTINGS,
        page=page,
        value_fn=setting_option(page, calval, states),
        device_class=SensorDeviceClass.ENUM,
        options=list(states.values()),
        entity_category=DIAG,
        entity_registry_enabled_default=enabled,
    )


SENSORS: tuple[IsgSensorEntityDescription, ...] = (
    # ---- live: status (2,0) and system (1,0)
    _live_status("system_status", "ANLAGENSTATUS", diagnostic=False),
    _live_status("operating_status", "BETRIEBSSTATUS", diagnostic=True),
    IsgSensorEntityDescription(
        key="heating_stage",
        translation_key="heating_stage",
        source=LIVE,
        page=PAGE_SYSTEM,
        value_fn=lambda data: int(info_number(PAGE_SYSTEM, "WÄRMEERZEUGER", "HEIZSTUFE", None)(data)),
        entity_category=DIAG,
    ),
    IsgSensorEntityDescription(
        key="energy_management",
        translation_key="energy_management",
        source=LIVE,
        page=PAGE_SYSTEM,
        value_fn=lambda data: _status_text(info_labels(PAGE_SYSTEM, "ENERGIEMANAGEMENT")(data)),
        entity_category=DIAG,
    ),
    # ---- live: process values (1,1)
    _live_measurement("evaporator_temperature", "VERDAMPFERTEMP.", "°C", C, TEMP),
    _live_measurement("condenser_temperature", "VERFLÜSSIGERTEMP.", "°C", C, TEMP),
    _live_measurement(
        "exhaust_fan_speed",
        "FORTLUFT IST LÜFTERDREHZAHL",
        "Hz",
        UnitOfFrequency.HERTZ,
        SensorDeviceClass.FREQUENCY,
    ),
    _live_measurement("exhaust_air_target", "FORTLUFT SOLL VOLUMENSTROM", "%", PERCENTAGE, None),
    _live_measurement(
        "hot_gas_temperature",
        "HEISSGASTEMP.",
        "°C",
        C,
        TEMP,
        entity_category=DIAG,
        entity_registry_enabled_default=False,
    ),
    # ---- live: energy (1,1)
    _energy_today("heat_heating_today", "WÄRMEMENGE", "WM HEIZEN TAG"),
    _energy_today("heat_dhw_today", "WÄRMEMENGE", "WM WW TAG"),
    _energy_today("heat_recovery_today", "WÄRMEMENGE", "WM WRG TAG"),
    _energy_today("consumed_heating_today", "LEISTUNGSAUFNAHME", "P HEIZUNG TAG"),
    _energy_today("consumed_dhw_today", "LEISTUNGSAUFNAHME", "P WW TAG"),
    _energy_total("heat_heating_total"),
    _energy_total("heat_dhw_total"),
    _energy_total("heat_recovery_total"),
    _energy_total("consumed_heating_total"),
    _energy_total("consumed_dhw_total"),
    # ---- versions (2,1)
    IsgSensorEntityDescription(
        key="controller_software",
        translation_key="controller_software",
        source=SETTINGS,
        page=PAGE_VERSIONS,
        value_fn=version_value("REGLER", "SOFTWARESTAND"),
        entity_category=DIAG,
    ),
    IsgSensorEntityDescription(
        key="isg_version",
        translation_key="isg_version",
        source=SETTINGS,
        page=PAGE_VERSIONS,
        value_fn=isg_version,
        entity_category=DIAG,
    ),
    # ---- settings: heating circuit 1
    _setting("room_temp_day_hk1", "4,0", "5", "°C", enabled=False),
    _setting("room_temp_night_hk1", "4,0", "7", "°C", enabled=False),
    _setting("room_temp_standby_hk1", "4,0", "58", "°C"),
    _setting("hk_setpoint_manual", "4,0", "54", "°C"),
    _setting("curve_rise_hk1", "4,0,2", "35", None, enabled=False),
    _setting("curve_low_end_hk1", "4,0,2", "16", "°C", enabled=False, offset=True),
    _setting("room_influence_hk1", "4,0,2", "37", None),
    _setting("flow_share_hk1", "4,0,2", "127", "%"),
    _setting("hk_setpoint_max", "4,0,2", "22", "°C"),
    _setting("hk_setpoint_min", "4,0,2", "56", "°C"),
    # ---- settings: heating basics
    _setting("integral_heating", "4,0,4", "61", "Kmin"),
    _setting("max_stages_heating", "4,0,4", "130", None),
    _setting("max_flow_temp_heating", "4,0,4", "21", "°C"),
    _setting("summer_mode", "4,0,4", "40", "°C"),
    _setting("hysteresis_summer_winter", "4,0,4", "133", "K"),
    _setting("outdoor_temp_damping", "4,0,4", "34", "h"),
    _setting("bivalence_heating", "4,0,4", "64", "°C"),
    _setting("time_lock_backup_heating", "4,0,4", "131", "min"),
    _setting("outdoor_temp_correction", "4,0,4", "134", "°C", offset=True),
    _setting("masking_time", "4,0,4", "187", "s"),
    # ---- settings: hystereses
    _setting("hysteresis_1", "4,0,5", "162", "K"),
    _setting("hysteresis_2", "4,0,5", "163", "K", enabled=False),
    _setting("hysteresis_3", "4,0,5", "164", "K", enabled=False),
    _setting("hysteresis_4", "4,0,5", "165", "K", enabled=False),
    _setting("hysteresis_5", "4,0,5", "166", "K", enabled=False),
    _setting("hysteresis_asymmetry", "4,0,5", "167", None),
    # ---- settings: hot water
    _setting("dhw_setpoint_day", "4,1", "17", "°C", enabled=False),
    _setting("dhw_setpoint_night", "4,1", "161", "°C", enabled=False),
    _setting("dhw_setpoint_standby", "4,1", "102", "°C", enabled=False),
    _setting("dhw_setpoint_manual", "4,1", "101", "°C", enabled=False),
    _setting("dhw_hysteresis", "4,1,1", "60", "K"),
    _setting("dhw_time_lock_backup", "4,1,1", "111", "min"),
    _setting("dhw_backup_release_temp", "4,1,1", "112", "°C"),
    _setting("legionella_interval", "4,1,1", "109", "d"),
    _setting("dhw_max_duration", "4,1,1", "62", "h"),
    _setting("legionella_temperature", "4,1,1", "110", "°C"),
    _setting("dhw_backup_stage", "4,1,1", "113", None),
    _setting("dhw_max_flow_temp", "4,1,1", "115", "°C"),
    # ---- settings: ventilation
    _setting("fan_stage_day", "4,2", "82", None, enabled=False),
    _setting("fan_stage_night", "4,2", "83", None, enabled=False),
    _setting("fan_stage_standby", "4,2", "84", None),
    _setting("fan_stage_party", "4,2", "85", None),
    _setting("fan_stage_manual", "4,2", "188", None),
    _setting("ventilation_time_unscheduled_0", "4,2,1", "86", "min", enabled=False),
    _setting("ventilation_time_unscheduled_1", "4,2,1", "87", "min", enabled=False),
    _setting("ventilation_time_unscheduled_2", "4,2,1", "88", "min", enabled=False),
    _setting("ventilation_time_unscheduled_3", "4,2,1", "89", "min", enabled=False),
    _setting("supply_air_stage_1", "4,2,2", "91", "m³/h"),
    _setting("supply_air_stage_2", "4,2,2", "92", "m³/h"),
    _setting("supply_air_stage_3", "4,2,2", "93", "m³/h"),
    _setting("extract_air_stage_1", "4,2,2", "94", "m³/h"),
    _setting("extract_air_stage_2", "4,2,2", "95", "m³/h"),
    _setting("extract_air_stage_3", "4,2,2", "96", "m³/h"),
    _setting_enum(
        "passive_cooling", "4,2,3", "90", {"0": "off", "1": "extract", "2": "supply"}, enabled=False
    ),
    _setting_enum(
        "stove_mode",
        "4,2,4",
        "97",
        {"0": "off", "1": "nc_off", "2": "no_off", "3": "nc_monitoring", "4": "no_monitoring"},
    ),
    _setting("hx_defrost_max_duration", "4,2,5", "98", "min"),
    _setting("hx_defrost_start_threshold", "4,2,5", "99", "%"),
    _setting("hx_defrost_filter_speed", "4,2,5", "100", "%"),
    # ---- settings: solar (not connected at Kranzberg, therefore disabled)
    _setting("solar_temp_difference", "4,3", "65", "K", enabled=False),
    _setting("solar_dhw_compressor_delay", "4,3", "117", "min", enabled=False),
    _setting("solar_dhw_temp", "4,3", "160", "°C", enabled=False),
    _setting("solar_hysteresis", "4,3", "118", "K", enabled=False),
    _setting("collector_limit_temp", "4,3,1", "181", "°C", enabled=False),
    _setting("collector_protection_temp", "4,3,1", "182", "°C", enabled=False),
    _setting("collector_lock_temp", "4,3,1", "183", "°C", enabled=False),
    # ---- settings: energy management
    _setting_enum("sg_ready_input", "4,4", "60028", {"0": "off", "1": "modbus", "4": "isg_plus"}),
    _setting_enum("heating_buffer", "4,4", "60317", {"0": "none", "1": "with_mixer", "2": "without_mixer"}),
    _setting("upper_room_buffer_temp_hk1", "4,4", "60310", "°C"),
    _setting("upper_dhw_setpoint", "4,4", "60312", "°C"),
    # ---- settings: commissioning
    _setting("can_interval", "4,6", "60101", "ms"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IsgPortalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    data = entry.runtime_data
    async_add_entities(IsgPortalSensor(data, description) for description in SENSORS)


class IsgPortalSensor(IsgPortalEntity, SensorEntity):
    """A sensor with a value from the ISG portal."""

    entity_description: IsgSensorEntityDescription

    def __init__(self, data: Any, description: IsgSensorEntityDescription) -> None:
        """Initialize the sensor."""
        super().__init__(data, description, Platform.SENSOR)

    @property
    def native_value(self) -> Any:
        """The value read from the portal."""
        return self._value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Extra attributes, e.g. the entries of a status table."""
        fn = self.entity_description.attributes_fn
        if fn is None or not self._value_ok:
            return None
        return fn(self.coordinator.data)
