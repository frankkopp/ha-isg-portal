"""Read-only client for the ISG web portal ("Servicewelt").

The only request that is not a GET is the login form POST. The client never submits any
other form, so it cannot change a setting of the ISG or the heat pump.
"""

from __future__ import annotations

import asyncio
import logging
import re

import aiohttp

from .parser import is_login_page, parse_mac

_LOGGER = logging.getLogger(__name__)

_PAGE_RE = re.compile(r"^\d+(?:,\d+)*$")
_LOGIN_PAGE = "2,0"


class IsgError(Exception):
    """Base error of the ISG client."""


class IsgConnectionError(IsgError):
    """The portal could not be reached or answered with an error."""


class IsgAuthError(IsgError):
    """The portal rejected the user name or password."""


class IsgPortalClient:
    """Fetch pages of the ISG web portal with a cookie-based session.

    All requests go through one lock, so pages are fetched strictly one after another
    (the ISG is a small device). A missing or expired session shows up as the login form
    instead of the requested page; the client then logs in once and retries.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        username: str,
        password: str,
        timeout: float = 15,
    ) -> None:
        """Initialize the client. The session should have its own cookie jar."""
        self._session = session
        self._base_url = f"http://{host}/"
        self._username = username
        self._password = password
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._lock = asyncio.Lock()

    @property
    def base_url(self) -> str:
        """URL of the portal."""
        return self._base_url

    async def async_get_page(self, page: str) -> str:
        """Return the HTML of a page, logging in first if necessary."""
        if not _PAGE_RE.match(page):
            raise ValueError(f"invalid page {page!r}")
        async with self._lock:
            html = await self._request("GET", page)
            if not is_login_page(html):
                return html
            _LOGGER.debug("Session missing or expired, logging in")
            await self._login()
            html = await self._request("GET", page)
            if is_login_page(html):
                raise IsgAuthError("portal still shows the login form after logging in")
            return html

    async def async_get_pages(self, pages: list[str] | tuple[str, ...]) -> dict[str, str]:
        """Return the HTML of several pages, fetched one after another."""
        return {page: await self.async_get_page(page) for page in pages}

    async def async_validate(self) -> str:
        """Log in and return the MAC address of the ISG (used by the config flow).

        Raises IsgAuthError if the credentials are rejected and IsgConnectionError if
        the portal cannot be reached or the network page has no MAC address.
        """
        async with self._lock:
            await self._login()
        mac = parse_mac(await self.async_get_page("5,0"))
        if mac is None:
            raise IsgConnectionError("no MAC address on the network page")
        return mac

    async def _login(self) -> None:
        """Post the login form. Must be called with the lock held."""
        html = await self._request(
            "POST",
            _LOGIN_PAGE,
            data={"make": "send", "user": self._username, "pass": self._password},
        )
        if is_login_page(html):
            raise IsgAuthError("login rejected")

    async def _request(self, method: str, page: str, data: dict[str, str] | None = None) -> str:
        try:
            async with self._session.request(
                method,
                self._base_url,
                params={"s": page},
                data=data,
                timeout=self._timeout,
                allow_redirects=True,
            ) as resp:
                if resp.status != 200:
                    raise IsgConnectionError(f"HTTP {resp.status} for page {page}")
                return await resp.text(encoding="utf-8", errors="replace")
        except (aiohttp.ClientError, TimeoutError) as err:
            raise IsgConnectionError(f"{type(err).__name__} for page {page}: {err}") from err
