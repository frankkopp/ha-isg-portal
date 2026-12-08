"""Shared fixtures: a simulated ISG portal serving the captured pages."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path
import re
from unittest.mock import patch

from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.isg_portal.const import DOMAIN

pytest_plugins = "pytest_homeassistant_custom_component"

FIXTURES = Path(__file__).parent / "fixtures"
HOST = "192.0.2.10"
MAC = "00:00:5e:00:53:01"
USERNAME = "user"
PASSWORD = "secret"
ENTRY_DATA = {CONF_HOST: HOST, CONF_USERNAME: USERNAME, CONF_PASSWORD: PASSWORD}


def load_page(page: str) -> str:
    """A captured page by s= value, or "login"."""
    name = "login.html" if page == "login" else f"page_{page.replace(',', '_')}.html"
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Allow loading custom_components/isg_portal."""


@dataclass
class Portal:
    """State of the simulated portal."""

    password: str = PASSWORD
    logged_in: bool = False
    mac: str = MAC.upper()
    error: Exception | None = None  # raised for every request
    status: int = 200
    overrides: dict[str, str] = field(default_factory=dict)  # page -> html
    requests: list[tuple[str, str]] = field(default_factory=list)  # (method, page)
    logins: int = 0

    def pages_requested(self, method: str = "GET") -> list[str]:
        return [page for m, page in self.requests if m == method]


@pytest.fixture
def portal(aioclient_mock: AiohttpClientMocker) -> Portal:
    """Serve the captured pages; require a login like the real portal does."""
    state = Portal()

    async def handler(method: str, url, data) -> AiohttpClientMockResponse:
        page = url.query.get("s", "")
        state.requests.append((method.upper(), page))
        if state.error is not None:
            return AiohttpClientMockResponse(method, url, exc=state.error)
        if state.status != 200:
            return AiohttpClientMockResponse(method, url, status=state.status, text="error")
        if method.upper() == "POST":
            state.logins += 1
            if data and data.get("user") == USERNAME and data.get("pass") == state.password:
                state.logged_in = True
            else:
                state.logged_in = False
                return AiohttpClientMockResponse(method, url, text=load_page("login"))
        if not state.logged_in:
            return AiohttpClientMockResponse(method, url, text=load_page("login"))
        html = state.overrides.get(page) or load_page(page)
        if page == "5,0":
            html = html.replace("00:00:5E:00:53:01", state.mac)
        return AiohttpClientMockResponse(method, url, text=html)

    pattern = re.compile(rf"^http://{re.escape(HOST)}/")
    aioclient_mock.get(pattern, side_effect=handler)
    aioclient_mock.post(pattern, side_effect=handler)
    return state


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A config entry as the config flow creates it."""
    return MockConfigEntry(domain=DOMAIN, title="ISG Portal", data=dict(ENTRY_DATA), unique_id=MAC)


@pytest.fixture
def mock_setup_entry() -> Generator[None]:
    """Skip setting up the entry after a config flow finishes."""
    with patch("custom_components.isg_portal.async_setup_entry", return_value=True):
        yield
