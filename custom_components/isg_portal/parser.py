"""Parse pages of the ISG web portal ("Servicewelt").

This module has no Home Assistant imports and no I/O, so it can be tested on its own
against saved pages.

The portal renders three kinds of pages:

* Info and status pages (``?s=1,x`` and ``?s=2,x``): one or more ``<table class="info">``,
  each with a ``<th>`` heading and rows of ``<td class="key">`` (label) followed by a value
  cell. On status pages the value cell holds only an icon; there the presence of a row is
  the state.
* Settings pages (``?s=4,x``): one ``<div id="calvalN">`` per parameter with an
  ``<h3 class="title">``. Numeric values sit in JavaScript (``jsvalues['N']['val']``) with
  limits in ``valSettings['valN']``; selections are an ``<input id="avalN">`` holding the
  displayed text plus radio buttons for the options; read-only values are a
  ``<div class="info_alone">``. The unit is the text of the ``div.values.span-1`` next to
  the value.
* The login form, served instead of any page when the session is missing or expired.

Numbers use German formatting ("21,943kWh", "-2,6", "62,500MWh"). They are returned as
:class:`~decimal.Decimal` so that sums such as ``SUMME * 1000 + TAG`` stay exact.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from html import unescape
from html.parser import HTMLParser
import re

__all__ = [
    "InfoEntry",
    "InfoPage",
    "ParseError",
    "Quantity",
    "Setting",
    "SettingsPage",
    "is_login_page",
    "parse_brand",
    "parse_decimal",
    "parse_info_page",
    "parse_mac",
    "parse_quantity",
    "parse_settings_page",
    "to_kwh",
]


class ParseError(ValueError):
    """A page or value does not have the expected structure."""


# --------------------------------------------------------------------------- numbers


@dataclass(frozen=True)
class Quantity:
    """A number with the unit text that followed it on the page (``None`` if none)."""

    value: Decimal
    unit: str | None


_NUMBER_RE = re.compile(r"^\s*([+-]?\d[\d.]*(?:,\d+)?)\s*(.*?)\s*$")


def parse_decimal(text: str) -> Decimal:
    """Parse a number in German or plain notation.

    "22,5" -> 22.5, "-2,6" -> -2.6, "1.234,5" -> 1234.5. Without a comma a dot is taken
    as the decimal separator ("0.5"), which is how the portal writes JavaScript steps.
    """
    s = text.strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation as err:
        raise ParseError(f"not a number: {text!r}") from err


def parse_quantity(text: str) -> Quantity:
    """Split a displayed value such as "21,943kWh" or "140m³/h" into number and unit."""
    m = _NUMBER_RE.match(text)
    if not m:
        raise ParseError(f"not a quantity: {text!r}")
    number, unit = m.groups()
    return Quantity(parse_decimal(number), unit or None)


_ENERGY_FACTORS_TO_KWH = {"Wh": Decimal("0.001"), "kWh": Decimal(1), "MWh": Decimal(1000)}


def to_kwh(quantity: Quantity) -> Decimal:
    """Convert an energy quantity (Wh, kWh, MWh) to kWh."""
    try:
        return quantity.value * _ENERGY_FACTORS_TO_KWH[quantity.unit or ""]
    except KeyError as err:
        raise ParseError(f"not an energy unit: {quantity.unit!r}") from err


# --------------------------------------------------------------------------- login


_LOGIN_RE = re.compile(r"<input[^>]*\bname=[\"']pass[\"']", re.IGNORECASE)


def is_login_page(html: str) -> bool:
    """Return True if the portal served its login form instead of the requested page."""
    return bool(_LOGIN_RE.search(html))


# --------------------------------------------------------------------------- info pages


@dataclass(frozen=True)
class InfoEntry:
    """One row of an info table.

    ``value`` is the text of the value cell ("" if it holds only an icon), ``icon`` the
    file name of an icon in the value cell (e.g. "tec-symbol_an-8e8e8e.png") or ``None``.
    """

    label: str
    value: str
    icon: str | None = None

    def quantity(self) -> Quantity:
        """The value as number and unit."""
        return parse_quantity(self.value)


@dataclass(frozen=True)
class InfoPage:
    """All info tables of a page, keyed by heading, in page order."""

    tables: dict[str, tuple[InfoEntry, ...]] = field(default_factory=dict)

    def has_table(self, heading: str) -> bool:
        """Return True if the page has a table with this heading."""
        return heading in self.tables

    def entries(self, heading: str) -> tuple[InfoEntry, ...]:
        """Rows of a table. Raises ParseError if the table is missing."""
        try:
            return self.tables[heading]
        except KeyError as err:
            raise ParseError(f"table {heading!r} not on page") from err

    def labels(self, heading: str) -> list[str]:
        """Labels of a table, e.g. the active entries of a status table."""
        return [entry.label for entry in self.entries(heading)]

    def get(self, heading: str, label: str) -> InfoEntry | None:
        """The row with this label, or None if the table has no such row."""
        for entry in self.entries(heading):
            if entry.label == label:
                return entry
        return None

    def value(self, heading: str, label: str) -> str:
        """Text of a value cell. Raises ParseError if the row is missing."""
        entry = self.get(heading, label)
        if entry is None:
            raise ParseError(f"{label!r} not in table {heading!r}")
        return entry.value

    def quantity(self, heading: str, label: str) -> Quantity:
        """A value cell as number and unit. Raises ParseError if missing or not a number."""
        return parse_quantity(self.value(heading, label))


class _InfoTableParser(HTMLParser):
    """Collect ``table.info`` contents: heading (th), label (td.key), value (next td)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: dict[str, list[list]] = {}
        self._depth = 0  # nesting depth inside a table.info
        self._heading: str | None = None
        self._has_key = False  # current row has a label cell
        self._cell: str | None = None  # "th", "key" or "value"
        self._buf: list[str] = []
        self._icon: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "table":
            if "info" in classes:
                self._depth = 1
                self._heading = None
            elif self._depth:
                self._depth += 1
            return
        if not self._depth:
            return
        if tag == "tr":
            self._has_key = False
        elif tag == "th":
            self._cell, self._buf = "th", []
        elif tag == "td":
            if "key" in classes:
                self._cell = "key"
            elif self._has_key:
                self._cell = "value"
            else:
                self._cell = None
            self._buf, self._icon = [], None
        elif tag == "img" and self._cell == "value":
            src = a.get("src") or ""
            self._icon = src.rsplit("/", 1)[-1] or None

    def handle_endtag(self, tag: str) -> None:
        if tag == "table" and self._depth:
            self._depth -= 1
            return
        if not self._depth or tag not in ("th", "td") or self._cell is None:
            return
        text = " ".join("".join(self._buf).split())
        if self._cell == "th":
            if text:
                self._heading = text
                self.tables.setdefault(text, [])
        elif self._cell == "key":
            if text and self._heading is not None:
                self.tables[self._heading].append([text, "", None])
                self._has_key = True
        elif self._cell == "value" and self._heading is not None and self.tables[self._heading]:
            row = self.tables[self._heading][-1]
            row[1] = text
            row[2] = self._icon
        self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell:
            self._buf.append(data)


def parse_info_page(html: str) -> InfoPage:
    """Parse all ``table.info`` of an info or status page."""
    parser = _InfoTableParser()
    parser.feed(html)
    parser.close()
    return InfoPage(
        {
            heading: tuple(InfoEntry(label, value, icon) for label, value, icon in rows)
            for heading, rows in parser.tables.items()
        }
    )


# --------------------------------------------------------------------------- settings pages


@dataclass(frozen=True)
class Setting:
    """One parameter of a settings page.

    ``kind`` is "number" (editable number), "choice" (selection) or "info" (read-only
    value shown on the page). ``key`` is the id after ``calval``, e.g. "61" for the
    integral part; it does not depend on the portal language.
    """

    key: str
    title: str
    kind: str
    raw: str | None
    unit: str | None = None
    value_type: str | None = None  # "int", "float" or "double" for numbers
    minimum: Decimal | None = None
    maximum: Decimal | None = None
    step: Decimal | None = None
    options: dict[str, str] = field(default_factory=dict)  # option value -> label
    selected: str | None = None  # checked option value

    @property
    def value(self) -> Decimal | str | None:
        """Number for "number"/"info" settings, displayed text for "choice"."""
        if self.raw is None or self.raw == "":
            return None
        if self.kind == "choice":
            return self.raw
        return parse_decimal(self.raw)


@dataclass(frozen=True)
class SettingsPage:
    """All parameters of a settings page, keyed by calval id, in page order."""

    settings: dict[str, Setting] = field(default_factory=dict)

    def get(self, key: str) -> Setting:
        """A parameter by calval id. Raises ParseError if missing."""
        try:
            return self.settings[key]
        except KeyError as err:
            raise ParseError(f"setting calval{key} not on page") from err


_BLOCK_SPLIT_RE = re.compile(r'(?=<div[^>]*\bid="calval[^"]+")')
_BLOCK_ID_RE = re.compile(r'\bid="calval([^"]+)"')
_TITLE_RE = re.compile(r'<h3 class="title">(.*?)</h3>', re.S)
_UNIT_RE = re.compile(r'<div class="values span-1[^"]*">(.*?)</div>', re.S)
_INFO_ALONE_RE = re.compile(r'<div class="info_alone"[^>]*>(.*?)</div>', re.S)
_AVAL_RE = re.compile(r'<input[^>]*\bid="aval([^"]+)"[^>]*>')
_RADIO_RE = re.compile(r'<input[^>]*\btype="radio"[^>]*>')
_ATTR_RE = re.compile(r'\b([a-z]+)="([^"]*)"')
_STEP_RE = re.compile(r"change\('val[^']+','\+',[^,]*,[^,]*,'([^']+)'")
_JSVAL_RE = re.compile(r"jsvalues\['([^']+)'\]\['val'\]\s*=\s*'([^']*)'")
_VALSET_RE = re.compile(r"valSettings\['val([^']+)'\]\['(type|min|max)'\]\s*=\s*'([^']*)'")
_TAG_RE = re.compile(r"<[^>]+>")


def _text(fragment: str) -> str:
    return " ".join(unescape(_TAG_RE.sub(" ", fragment)).split())


def _attrs(tag: str) -> dict[str, str]:
    return {k: unescape(v) for k, v in _ATTR_RE.findall(tag)}


def _optional_decimal(text: str | None) -> Decimal | None:
    return parse_decimal(text) if text not in (None, "") else None


def parse_settings_page(html: str) -> SettingsPage:
    """Parse all ``calval`` parameters of a settings page."""
    jsvalues = dict(_JSVAL_RE.findall(html))
    valsettings: dict[str, dict[str, str]] = {}
    for key, name, value in _VALSET_RE.findall(html):
        valsettings.setdefault(key, {})[name] = value

    settings: dict[str, Setting] = {}
    for block in _BLOCK_SPLIT_RE.split(html)[1:]:
        key = _BLOCK_ID_RE.search(block).group(1)  # split guarantees a match
        title_m = _TITLE_RE.search(block)
        if not title_m:
            continue  # e.g. the network page, which has no parameter titles
        title = _text(title_m.group(1))
        unit_m = _UNIT_RE.search(block)
        unit = _text(unit_m.group(1)) if unit_m else ""

        aval_m = _AVAL_RE.search(block)
        info_m = _INFO_ALONE_RE.search(block)
        if aval_m:
            options: dict[str, str] = {}
            selected = None
            for radio in _RADIO_RE.findall(block):
                a = _attrs(radio)
                if "value" in a:
                    options[a["value"]] = a.get("alt", "")
                    if "checked" in a:
                        selected = a["value"]
            settings[key] = Setting(
                key=key,
                title=title,
                kind="choice",
                raw=_attrs(aval_m.group(0)).get("value"),
                unit=unit or None,
                options=options,
                selected=selected,
            )
        elif key in jsvalues or key in valsettings:
            limits = valsettings.get(key, {})
            step_m = _STEP_RE.search(block)
            settings[key] = Setting(
                key=key,
                title=title,
                kind="number",
                raw=jsvalues.get(key),
                unit=unit or None,
                value_type=limits.get("type") or None,
                minimum=_optional_decimal(limits.get("min")),
                maximum=_optional_decimal(limits.get("max")),
                step=_optional_decimal(step_m.group(1)) if step_m else None,
            )
        elif info_m:
            settings[key] = Setting(
                key=key, title=title, kind="info", raw=_text(info_m.group(1)), unit=unit or None
            )
    return SettingsPage(settings)


# --------------------------------------------------------------------------- branding

_BRAND_RE = re.compile(r"&copy;\s*(TECALOR|STIEBEL ELTRON)", re.IGNORECASE)
_BRANDS = {"TECALOR": "Tecalor", "STIEBEL ELTRON": "Stiebel Eltron"}


def parse_brand(html: str) -> str | None:
    """Brand of the portal from its footer ("Tecalor" or "Stiebel Eltron"), if found."""
    m = _BRAND_RE.search(html)
    return _BRANDS[m.group(1).upper()] if m else None


# --------------------------------------------------------------------------- network page


_MAC_RE = re.compile(
    r"MAC-address\s*</h3>.*?<div[^>]*>\s*((?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2})\s*<",
    re.S,
)


def parse_mac(html: str) -> str | None:
    """MAC address of the ISG from the network page (``?s=5,0``), lower case with colons."""
    m = _MAC_RE.search(html)
    return m.group(1).replace("-", ":").lower() if m else None
