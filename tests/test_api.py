"""IsgPortalClient against the simulated portal."""

from __future__ import annotations

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession
import pytest

from custom_components.isg_portal.api import IsgAuthError, IsgConnectionError, IsgPortalClient

from .conftest import HOST, MAC, PASSWORD, USERNAME, Portal


def _client(hass: HomeAssistant, password: str = PASSWORD) -> IsgPortalClient:
    return IsgPortalClient(async_create_clientsession(hass), HOST, USERNAME, password)


async def test_get_page_logs_in_once(hass: HomeAssistant, portal: Portal) -> None:
    client = _client(hass)
    html = await client.async_get_page("1,1")
    assert "VERDAMPFERTEMP." in html
    await client.async_get_page("1,0")
    assert portal.logins == 1
    assert portal.requests == [("GET", "1,1"), ("POST", "2,0"), ("GET", "1,1"), ("GET", "1,0")]


async def test_validate_returns_mac(hass: HomeAssistant, portal: Portal) -> None:
    assert await _client(hass).async_validate() == MAC


async def test_wrong_password(hass: HomeAssistant, portal: Portal) -> None:
    with pytest.raises(IsgAuthError):
        await _client(hass, "wrong").async_get_page("1,1")


async def test_login_accepted_but_page_still_login(hass: HomeAssistant, portal: Portal) -> None:
    """If the portal keeps showing the login form after a login, that is an auth error."""
    portal.overrides["1,1"] = "<form><input type='password' name='pass'></form>"
    with pytest.raises(IsgAuthError):
        await _client(hass).async_get_page("1,1")


@pytest.mark.parametrize("error", [aiohttp.ClientConnectionError("down"), TimeoutError()])
async def test_connection_errors(hass: HomeAssistant, portal: Portal, error: Exception) -> None:
    portal.error = error
    with pytest.raises(IsgConnectionError):
        await _client(hass).async_get_page("1,1")


async def test_http_status(hass: HomeAssistant, portal: Portal) -> None:
    portal.status = 404
    with pytest.raises(IsgConnectionError):
        await _client(hass).async_get_page("1,1")


@pytest.mark.parametrize("page", ["", "4,0;reset", "../", "4,6&make=send", "a"])
async def test_invalid_page_rejected(hass: HomeAssistant, portal: Portal, page: str) -> None:
    """Only plain page numbers are accepted; nothing else reaches the portal."""
    with pytest.raises(ValueError):
        await _client(hass).async_get_page(page)
    assert portal.requests == []
