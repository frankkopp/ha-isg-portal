"""Config, reauth, reconfigure and options flows."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.isg_portal.const import CONF_LIVE_INTERVAL, CONF_SETTINGS_INTERVAL, DOMAIN

from .conftest import ENTRY_DATA, HOST, MAC, PASSWORD, USERNAME, Portal

pytestmark = pytest.mark.usefixtures("mock_setup_entry")


async def _start(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return result["flow_id"]


async def test_user_flow(hass: HomeAssistant, portal: Portal) -> None:
    """Valid credentials create an entry with the MAC as unique ID."""
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, dict(ENTRY_DATA))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "ISG Portal"
    assert result["data"] == ENTRY_DATA
    assert result["result"].unique_id == MAC


@pytest.mark.parametrize(
    ("setup", "error"),
    [
        ("bad_password", "invalid_auth"),
        ("unreachable", "cannot_connect"),
        ("http_error", "cannot_connect"),
        ("no_mac", "cannot_connect"),
        ("unexpected", "unknown"),
    ],
)
async def test_user_flow_errors(hass: HomeAssistant, portal: Portal, setup: str, error: str) -> None:
    """Errors are shown in the form; the flow recovers once the problem is gone."""
    data = dict(ENTRY_DATA)
    if setup == "bad_password":
        data[CONF_PASSWORD] = "wrong"
    elif setup == "unreachable":
        portal.error = TimeoutError()
    elif setup == "http_error":
        portal.status = 503
    elif setup == "no_mac":
        portal.overrides["5,0"] = "<html><body>no network page</body></html>"
    elif setup == "unexpected":
        portal.error = RuntimeError("boom")
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, data)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    portal.error, portal.status = None, 200
    portal.overrides.clear()
    result = await hass.config_entries.flow.async_configure(flow_id, dict(ENTRY_DATA))
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_already_configured_updates_host(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """The same ISG (same MAC) cannot be added twice; a new host is taken over."""
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, data={**ENTRY_DATA, CONF_HOST: "192.0.2.99"})
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, dict(ENTRY_DATA))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert config_entry.data[CONF_HOST] == HOST


async def test_reauth(hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry) -> None:
    """New credentials are stored after a successful login."""
    config_entry.add_to_hass(hass)
    portal.password = "new-secret"
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: USERNAME, CONF_PASSWORD: "new-secret"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_PASSWORD] == "new-secret"


async def test_reauth_wrong_device(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """Reauth against a different ISG is refused."""
    config_entry.add_to_hass(hass)
    portal.mac = "02:00:00:00:00:02"
    result = await config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"


async def test_reconfigure(hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry) -> None:
    """Host and credentials can be changed for the same ISG."""
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, data={**ENTRY_DATA, CONF_HOST: "192.0.2.99"})
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(ENTRY_DATA))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_HOST] == HOST


async def test_reconfigure_wrong_device(
    hass: HomeAssistant, portal: Portal, config_entry: MockConfigEntry
) -> None:
    """Reconfigure to a different ISG is refused."""
    config_entry.add_to_hass(hass)
    portal.mac = "02:00:00:00:00:02"
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(ENTRY_DATA))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"


async def test_options(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    """Polling intervals are stored as options."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_LIVE_INTERVAL: 120, CONF_SETTINGS_INTERVAL: 7200}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {CONF_LIVE_INTERVAL: 120, CONF_SETTINGS_INTERVAL: 7200}
