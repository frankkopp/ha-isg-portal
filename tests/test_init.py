"""Setup, entities, polling and unload against the simulated portal."""

from __future__ import annotations

from datetime import timedelta

import aiohttp
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.isg_portal.const import DOMAIN

from .conftest import MAC, PASSWORD, Portal, load_page


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_creates_entities(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """Entities get English IDs and the values of the captured pages."""
    hass.config.language = "de"  # entity IDs must not follow the UI language
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    assert portal.logins == 1

    def state(entity_id: str) -> str:
        st = hass.states.get(entity_id)
        assert st is not None, entity_id
        return st.state

    # live values
    assert state("sensor.isg_portal_evaporator_temperature") == "14.2"
    assert state("sensor.isg_portal_condenser_temperature") == "29.0"
    assert state("sensor.isg_portal_exhaust_fan_speed") == "0"
    assert state("sensor.isg_portal_heating_stage") == "0"
    assert state("sensor.isg_portal_energy_management") == "Deaktiviert"
    assert state("sensor.isg_portal_system_status") == "-"
    assert hass.states.get("sensor.isg_portal_operating_status").attributes["entries"] == [
        "SCHALTPROGRAMM AKTIV"
    ]
    assert state("binary_sensor.isg_portal_ventilation_hx_defrost") == "off"
    assert state("binary_sensor.isg_portal_status_switching_program") == "on"
    assert state("binary_sensor.isg_portal_status_compressor") == "off"
    # energy: day registers and exact totals
    assert state("sensor.isg_portal_heat_heating_today") == "23.787"
    assert state("sensor.isg_portal_consumed_heating_total") == "19006.800"
    assert state("sensor.isg_portal_heat_dhw_total") == "22001.064"
    total = hass.states.get("sensor.isg_portal_heat_heating_total")
    assert total.attributes["state_class"] == "total_increasing"
    assert "state_class" not in hass.states.get("sensor.isg_portal_heat_heating_today").attributes
    # versions and settings
    assert state("sensor.isg_portal_controller_software") == "439"
    assert state("sensor.isg_portal_isg_version") == "12.6.6.0"
    assert state("binary_sensor.isg_portal_can_status") == "off"
    assert state("sensor.isg_portal_integral_heating") == "100"
    hysteresis = hass.states.get("sensor.isg_portal_hysteresis_1")
    assert hysteresis.state == "4.0"
    assert hysteresis.attributes[ATTR_UNIT_OF_MEASUREMENT] == "K"
    assert hysteresis.attributes["device_class"] == "temperature_delta"
    assert state("sensor.isg_portal_outdoor_temp_correction") == "-2.6"
    assert state("sensor.isg_portal_supply_air_stage_1") == "140"
    assert state("sensor.isg_portal_stove_mode") == "off"
    assert state("sensor.isg_portal_sg_ready_input") == "isg_plus"
    assert state("sensor.isg_portal_heating_buffer") == "none"
    assert state("binary_sensor.isg_portal_dhw_eco") == "off"
    assert state("binary_sensor.isg_portal_solar_enabled") == "off"
    assert state("sensor.isg_portal_hx_defrost_max_duration") == "60"


async def test_registry(hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry) -> None:
    """Device info from the version page; duplicates of Modbus values are disabled."""
    await _setup(hass, config_entry)
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, MAC)})
    assert device is not None
    assert (device.name, device.manufacturer, device.model, device.model_id, device.sw_version) == (
        "ISG Portal",
        "Tecalor",
        "THZ 403 SOL",
        "403SOL",
        "439",
    )
    ent_reg = er.async_get(hass)
    hot_gas = ent_reg.async_get("sensor.isg_portal_hot_gas_temperature")
    assert hot_gas.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hot_gas.unique_id == f"{MAC}_hot_gas_temperature"
    assert hass.states.get("sensor.isg_portal_hot_gas_temperature") is None
    integral = ent_reg.async_get("sensor.isg_portal_integral_heating")
    assert integral.entity_category is EntityCategory.DIAGNOSTIC
    evaporator = ent_reg.async_get("sensor.isg_portal_evaporator_temperature")
    assert evaporator.entity_category is None


async def test_settings_refresh_skips_pages_without_enabled_entities(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The first settings refresh reads all pages, later ones only pages with enabled entities."""
    await _setup(hass, config_entry)
    assert {"4,1", "4,2,1", "4,2,3", "4,3,1"} <= set(portal.pages_requested())
    portal.requests.clear()
    freezer.tick(timedelta(hours=1, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    fetched = set(portal.pages_requested())
    assert {"2,1", "4,0", "4,0,4", "4,2,5", "4,3", "4,4", "4,6"} <= fetched
    assert not fetched & {"4,1", "4,2,1", "4,2,3", "4,3,1"}


async def test_relogin_after_session_expiry(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """An expired session (login form instead of the page) leads to one new login."""
    await _setup(hass, config_entry)
    portal.logged_in = False
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert portal.logins == 2
    assert hass.states.get("sensor.isg_portal_evaporator_temperature").state == "14.2"


async def test_portal_unreachable_makes_entities_unavailable(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Live entities become unavailable while the portal cannot be reached, and recover."""
    await _setup(hass, config_entry)
    portal.error = aiohttp.ClientConnectionError("down")
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.isg_portal_evaporator_temperature").state == STATE_UNAVAILABLE
    portal.error = None
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.isg_portal_evaporator_temperature").state == "14.2"


async def test_unexpected_unit_makes_entity_unavailable(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """A value whose unit differs from the expected one is not reported."""
    portal.overrides["1,1"] = load_page("1,1").replace("14,2°C", "57,6°F")
    await _setup(hass, config_entry)
    assert hass.states.get("sensor.isg_portal_evaporator_temperature").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.isg_portal_condenser_temperature").state == "29.0"


async def test_status_entries(hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry) -> None:
    """Status rows switch the binary sensors on."""
    row = (
        '<tr class="even"><td class="key">{}</td>'
        '<td class="value"><img height="15" src="./pics/tec-symbol_an-8e8e8e.png" /></td></tr>'
    )
    portal.overrides["2,0"] = load_page("2,0").replace(
        '<th colspan="2" class="round-top">ANLAGENSTATUS</th></tr>',
        '<th colspan="2" class="round-top">ANLAGENSTATUS</th></tr>' + row.format("ABTAUEN LL-WT"),
    )
    await _setup(hass, config_entry)
    assert hass.states.get("binary_sensor.isg_portal_ventilation_hx_defrost").state == "on"
    assert hass.states.get("sensor.isg_portal_system_status").state == "ABTAUEN LL-WT"


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """A rejected login stops the setup and starts the reauth flow."""
    portal.password = "changed"
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == SOURCE_REAUTH for f in flows)


async def test_unreachable_at_setup_retries(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """An unreachable portal at startup makes Home Assistant retry the setup."""
    portal.error = TimeoutError()
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_http_error_at_setup_retries(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """An HTTP error status is treated like an unreachable portal."""
    portal.status = 500
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload(hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry) -> None:
    """The entry unloads cleanly."""
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_only_get_and_login_post(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """Read-only: every request is a GET except the login POST."""
    await _setup(hass, config_entry)
    methods = {method for method, _ in portal.requests}
    assert methods == {"GET", "POST"}
    assert portal.pages_requested("POST") == ["2,0"] * portal.logins


async def test_diagnostics(
    hass: HomeAssistant, hass_client, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """Diagnostics contain the parsed data without credentials."""
    await _setup(hass, config_entry)
    diag = await get_diagnostics_for_config_entry(hass, hass_client, config_entry)
    text = str(diag)
    assert PASSWORD not in text
    assert MAC not in text
    assert diag["entry"]["data"]["password"] == "**REDACTED**"
    assert diag["live"]["totals"]["consumed_heating_total"] == "19006.800"
    assert diag["settings"]["pages"]["4,0,4"]["61"]["raw"] == "100"


async def test_broken_settings_page_affects_only_its_entities(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """A settings page without parameters makes only its own entities unavailable."""
    portal.overrides["4,0,4"] = "<html><body>empty</body></html>"
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.isg_portal_integral_heating").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.isg_portal_hysteresis_1").state == "4.0"
