"""Config flow for the ISG Portal integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
import voluptuous as vol

from .api import IsgAuthError, IsgError, IsgPortalClient
from .const import (
    CONF_LIVE_INTERVAL,
    CONF_SETTINGS_INTERVAL,
    DEFAULT_LIVE_INTERVAL,
    DEFAULT_SETTINGS_INTERVAL,
    DEVICE_NAME,
    DOMAIN,
    MAX_LIVE_INTERVAL,
    MAX_SETTINGS_INTERVAL,
    MIN_LIVE_INTERVAL,
    MIN_SETTINGS_INTERVAL,
)
from .coordinator import IsgPortalConfigEntry

_LOGGER = logging.getLogger(__name__)


async def _async_validate(hass: HomeAssistant, host: str, username: str, password: str) -> str:
    """Log in to the portal and return the MAC address of the ISG."""
    session = async_create_clientsession(hass, auto_cleanup=False, cookie_jar=aiohttp.CookieJar(unsafe=True))
    try:
        return await IsgPortalClient(session, host, username, password).async_validate()
    finally:
        session.detach()


async def _async_check(hass: HomeAssistant, data: Mapping[str, Any]) -> tuple[str | None, dict[str, str]]:
    """Validate input; return (mac, errors)."""
    try:
        mac = await _async_validate(hass, data[CONF_HOST], data[CONF_USERNAME], data[CONF_PASSWORD])
    except IsgAuthError:
        return None, {"base": "invalid_auth"}
    except IsgError:
        return None, {"base": "cannot_connect"}
    except Exception:
        _LOGGER.exception("Unexpected error while connecting to the ISG portal")
        return None, {"base": "unknown"}
    return mac, {}


def _credentials_schema(username: str | None = None) -> dict[Any, Any]:
    return {
        vol.Required(CONF_USERNAME, default=username or vol.UNDEFINED): str,
        vol.Required(CONF_PASSWORD): str,
    }


class IsgPortalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ISG Portal."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for host and credentials and test the login."""
        errors: dict[str, str] = {}
        if user_input is not None:
            mac, errors = await _async_check(self.hass, user_input)
            if mac:
                await self.async_set_unique_id(mac)
                self._abort_if_unique_id_configured(updates={CONF_HOST: user_input[CONF_HOST]})
                return self.async_create_entry(title=DEVICE_NAME, data=user_input)
        schema = vol.Schema({vol.Required(CONF_HOST): str, **_credentials_schema()})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start re-authentication after the portal rejected the login."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for new credentials."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            mac, errors = await _async_check(self.hass, {**entry.data, **user_input})
            if mac:
                await self.async_set_unique_id(mac)
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(entry, data_updates=user_input)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(_credentials_schema(entry.data[CONF_USERNAME])),
            description_placeholders={CONF_HOST: entry.data[CONF_HOST]},
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change host or credentials, e.g. after the ISG got a new IP address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            mac, errors = await _async_check(self.hass, user_input)
            if mac:
                await self.async_set_unique_id(mac)
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(entry, data_updates=user_input)
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str,
                **_credentials_schema(entry.data[CONF_USERNAME]),
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: IsgPortalConfigEntry) -> IsgPortalOptionsFlow:
        """Return the options flow."""
        return IsgPortalOptionsFlow()


class IsgPortalOptionsFlow(OptionsFlowWithReload):
    """Polling intervals."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the two polling intervals."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_LIVE_INTERVAL, default=options.get(CONF_LIVE_INTERVAL, DEFAULT_LIVE_INTERVAL)
                ): vol.All(vol.Coerce(int), vol.Range(min=MIN_LIVE_INTERVAL, max=MAX_LIVE_INTERVAL)),
                vol.Required(
                    CONF_SETTINGS_INTERVAL,
                    default=options.get(CONF_SETTINGS_INTERVAL, DEFAULT_SETTINGS_INTERVAL),
                ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SETTINGS_INTERVAL, max=MAX_SETTINGS_INTERVAL)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
