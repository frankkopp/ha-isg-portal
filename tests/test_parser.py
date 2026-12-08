"""Tests for custom_components/isg_portal/parser.py against captured portal pages.

The parser module is loaded straight from its file, so these tests run without Home
Assistant installed.
"""

from __future__ import annotations

from decimal import Decimal
import importlib.util
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"

_spec = importlib.util.spec_from_file_location(
    "isg_portal_parser", ROOT / "custom_components" / "isg_portal" / "parser.py"
)
parser = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = parser
_spec.loader.exec_module(parser)


def page(name: str) -> str:
    """A captured page, e.g. page("4,0,2") or page("login")."""
    file = "login.html" if name == "login" else f"page_{name.replace(',', '_')}.html"
    return (FIXTURES / file).read_text(encoding="utf-8")


ALL_PAGES = sorted(p.stem.removeprefix("page_").replace("_", ",") for p in FIXTURES.glob("page_*.html"))


# --------------------------------------------------------------------------- numbers


@pytest.mark.parametrize(
    ("text", "value", "unit"),
    [
        ("21,943kWh", Decimal("21.943"), "kWh"),
        ("62,500MWh", Decimal("62.500"), "MWh"),
        ("-2,6", Decimal("-2.6"), None),
        ("140m³/h", Decimal("140"), "m³/h"),
        ("37Hz", Decimal("37"), "Hz"),
        ("10766h", Decimal("10766"), "h"),
        ("0,0%", Decimal("0.0"), "%"),
        ("25,2°C", Decimal("25.2"), "°C"),
        (" 1.234,5 kWh ", Decimal("1234.5"), "kWh"),
        ("0", Decimal("0"), None),
    ],
)
def test_parse_quantity(text: str, value: Decimal, unit: str | None) -> None:
    q = parser.parse_quantity(text)
    assert q.value == value
    assert q.unit == unit


@pytest.mark.parametrize("text", ["", "Deaktiviert", "kWh", "--1"])
def test_parse_quantity_rejects_non_numbers(text: str) -> None:
    with pytest.raises(parser.ParseError):
        parser.parse_quantity(text)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("22,5", Decimal("22.5")),
        ("0,50", Decimal("0.50")),
        ("0.5", Decimal("0.5")),
        ("-10,0", Decimal("-10.0")),
    ],
)
def test_parse_decimal(text: str, value: Decimal) -> None:
    assert parser.parse_decimal(text) == value


def test_to_kwh() -> None:
    assert parser.to_kwh(parser.Quantity(Decimal("21.998"), "MWh")) == Decimal("21998")
    assert parser.to_kwh(parser.Quantity(Decimal("3.064"), "kWh")) == Decimal("3.064")
    assert parser.to_kwh(parser.Quantity(Decimal("500"), "Wh")) == Decimal("0.5")
    with pytest.raises(parser.ParseError):
        parser.to_kwh(parser.Quantity(Decimal(1), "h"))


# --------------------------------------------------------------------------- login


def test_login_page_detected() -> None:
    assert parser.is_login_page(page("login"))


@pytest.mark.parametrize("name", ALL_PAGES)
def test_regular_pages_are_not_login(name: str) -> None:
    assert not parser.is_login_page(page(name))


# --------------------------------------------------------------------------- status 2,0


def test_status_page_empty_system_status() -> None:
    info = parser.parse_info_page(page("2,0"))
    assert list(info.tables) == ["ANLAGENSTATUS", "BETRIEBSSTATUS"]
    assert info.labels("ANLAGENSTATUS") == []
    assert info.labels("BETRIEBSSTATUS") == ["SCHALTPROGRAMM AKTIV"]
    entry = info.get("BETRIEBSSTATUS", "SCHALTPROGRAMM AKTIV")
    assert entry.value == ""
    assert entry.icon == "tec-symbol_an-8e8e8e.png"


def test_status_page_with_entries() -> None:
    """Rows added in the same markup the portal uses (seen live on 08.12.2026, not captured yet)."""
    row = (
        '<tr class="even"><td class="key">{}</td>'
        '<td class="value"><img height="15" src="./pics/tec-symbol_an-8e8e8e.png" /></td></tr>'
    )
    html = (
        page("2,0")
        .replace(
            '<th colspan="2" class="round-top">ANLAGENSTATUS</th></tr>',
            '<th colspan="2" class="round-top">ANLAGENSTATUS</th></tr>' + row.format("ABTAUEN LL-WT"),
        )
        .replace(
            '</td>\n  </tr>\n</table></div><div class="span-24">',
            "</td>\n  </tr>"
            + "".join(row.format(x) for x in ("VERDICHTER", "HEIZEN", "HEIZKREISPUMPE"))
            + '\n</table></div><div class="span-24">',
        )
    )
    info = parser.parse_info_page(html)
    assert info.labels("ANLAGENSTATUS") == ["ABTAUEN LL-WT"]
    assert info.labels("BETRIEBSSTATUS") == ["SCHALTPROGRAMM AKTIV", "VERDICHTER", "HEIZEN", "HEIZKREISPUMPE"]


def test_missing_table_raises() -> None:
    info = parser.parse_info_page(page("2,0"))
    assert not info.has_table("FEHLER")
    with pytest.raises(parser.ParseError):
        info.entries("FEHLER")
    assert info.get("BETRIEBSSTATUS", "VERDICHTER") is None
    with pytest.raises(parser.ParseError):
        info.value("BETRIEBSSTATUS", "VERDICHTER")


# --------------------------------------------------------------------------- info 1,0 / 1,1


def test_system_page() -> None:
    info = parser.parse_info_page(page("1,0"))
    assert list(info.tables) == [
        "RAUMTEMPERATUR",
        "HEIZEN",
        "WARMWASSER",
        "LÜFTEN",
        "WÄRMEERZEUGER",
        "ENERGIEMANAGEMENT",
    ]
    assert info.quantity("WÄRMEERZEUGER", "HEIZSTUFE") == parser.Quantity(Decimal(0), None)
    assert info.labels("ENERGIEMANAGEMENT") == ["Deaktiviert"]
    assert info.quantity("RAUMTEMPERATUR", "RAUMISTTEMP. HK1") == parser.Quantity(Decimal("25.2"), "°C")
    assert info.quantity("LÜFTEN", "ZULUFT SOLL VOLUMENSTROM") == parser.Quantity(Decimal(140), "m³/h")


def test_heat_pump_page() -> None:
    info = parser.parse_info_page(page("1,1"))
    assert list(info.tables) == ["PROZESSWERTE", "WÄRMEMENGE", "LEISTUNGSAUFNAHME", "LAUFZEITEN"]
    assert info.quantity("PROZESSWERTE", "VERDAMPFERTEMP.") == parser.Quantity(Decimal("14.2"), "°C")
    assert info.quantity("PROZESSWERTE", "VERFLÜSSIGERTEMP.") == parser.Quantity(Decimal("29.0"), "°C")
    assert info.quantity("PROZESSWERTE", "FORTLUFT IST LÜFTERDREHZAHL") == parser.Quantity(Decimal(0), "Hz")
    assert info.quantity("PROZESSWERTE", "FORTLUFT SOLL VOLUMENSTROM") == parser.Quantity(Decimal(0), "%")
    assert info.quantity("WÄRMEMENGE", "WM HEIZEN TAG") == parser.Quantity(Decimal("23.787"), "kWh")
    assert info.quantity("LAUFZEITEN", "VERDICHTER HEIZEN") == parser.Quantity(Decimal(10766), "h")


def test_energy_total_is_exact() -> None:
    """SUMME (MWh, whole kWh) + TAG (kWh, Wh resolution) gives an exact Wh-resolution total."""
    info = parser.parse_info_page(page("1,1"))
    total = parser.to_kwh(info.quantity("LEISTUNGSAUFNAHME", "P HEIZUNG SUMME")) + parser.to_kwh(
        info.quantity("LEISTUNGSAUFNAHME", "P HEIZUNG TAG")
    )
    assert total == Decimal("19006.800")
    total = parser.to_kwh(info.quantity("WÄRMEMENGE", "WM WW SUMME")) + parser.to_kwh(
        info.quantity("WÄRMEMENGE", "WM WW TAG")
    )
    assert total == Decimal("22001.064")


def test_version_page() -> None:
    info = parser.parse_info_page(page("2,1"))
    assert info.labels("REGLER") == ["403SOL", "SOFTWARESTAND"]
    assert info.value("REGLER", "SOFTWARESTAND") == "439"
    isg = [
        info.value("ISG", k)
        for k in ("HAUPTVERSIONSNUMMER", "NEBENVERSIONSNUMMER", "REVISIONSNUMMER", "BUILDNUMMER")
    ]
    assert ".".join(isg) == "12.6.6.0"
    assert info.labels("CAN-STATUS") == ["OK"]


# --------------------------------------------------------------------------- settings 4,x

# Every setting the integration uses (plan, section 4): page -> {calval: (title, kind, unit)}
EXPECTED_SETTINGS = {
    "4,0": {
        "5": ("RAUMTEMP. TAG", "number", "°C"),
        "7": ("RAUMTEMP. NACHT", "number", "°C"),
        "58": ("RAUMTEMP. BEREITSCHAFT", "number", "°C"),
        "54": ("HEIZKREISSOLL HAND", "number", "°C"),
    },
    "4,0,2": {
        "35": ("STEIGUNG", "number", None),
        "16": ("FUSSPUNKT", "number", "°C"),
        "37": ("RAUMEINFLUSS", "number", None),
        "127": ("ANTEIL VORLAUF", "number", "%"),
        "22": ("HK-TEMP. SOLL MAX.", "number", "°C"),
        "56": ("HK-TEMP. SOLL MIN.", "number", "°C"),
    },
    "4,0,4": {
        "61": ("INTEGRALANTEIL HEIZEN", "number", "Kmin"),
        "130": ("MAX. STUFEN HEIZUNG", "number", None),
        "21": ("MAXIMALE VORLAUFTEMP", "number", "°C"),
        "40": ("SOMMERBETRIEB", "number", "°C"),
        "133": ("HYSTERESE SOMMER/WINTER", "number", "K"),
        "34": ("DÄMPFUNG AUSSENTEMP.", "number", "h"),
        "64": ("BIVALENZ-HZG", "number", "°C"),
        "131": ("ZEITSPERRE NE", "number", "min"),
        "134": ("KORREKTUR AT", "number", "°C"),
        "187": ("MASKIERZEIT TEMP. MESSUNG", "number", "s"),
    },
    "4,0,5": {
        "162": ("± HYSTERESE 1", "number", "K"),
        "163": ("± HYSTERESE 2", "number", "K"),
        "164": ("± HYSTERESE 3", "number", "K"),
        "165": ("± HYSTERESE 4", "number", "K"),
        "166": ("± HYSTERESE 5", "number", "K"),
        "167": ("ASYMETRIE DER HYST.", "number", None),
    },
    "4,1": {
        "17": ("WW SOLL TAG", "number", "°C"),
        "161": ("WW SOLL NACHT", "number", "°C"),
        "102": ("WW SOLL BEREITSCHAFT", "number", "°C"),
        "101": ("WW SOLL HANDBETRIEB", "number", "°C"),
    },
    "4,1,1": {
        "60": ("HYSTERESE", "number", "K"),
        "111": ("ZEITSPERRE NE", "number", "min"),
        "112": ("TEMP. FREIGABE NE", "number", "°C"),
        "109": ("INTERVALL ANTILEGIONELLEN", "number", "d"),
        "62": ("MAX DAUER WW-ERZEUG.", "number", "h"),
        "110": ("ANTILEGIONELLENTEMPERATUR", "number", "°C"),
        "113": ("NE STUFE WW", "number", None),
        "114": ("WW PUFFERBETRIEB", "choice", None),
        "115": ("MAXIMALE VORLAUFTEMP", "number", "°C"),
        "116": ("WW-ECO", "choice", None),
    },
    "4,2": {
        "82": ("STUFE-TAG", "number", None),
        "83": ("STUFE-NACHT", "number", None),
        "84": ("STUFE-BEREITSCHAFT", "number", None),
        "85": ("STUFE-PARTY", "number", None),
        "188": ("STUFE-HAND", "number", None),
    },
    "4,2,1": {k: (f"LÜFTUNGZEIT AUSS. {i}", "number", "min") for i, k in enumerate(("86", "87", "88", "89"))},
    "4,2,2": {
        "91": ("LÜFTERSTUFE ZULUFT 1", "number", "m³/h"),
        "92": ("LÜFTERSTUFE ZULUFT 2", "number", "m³/h"),
        "93": ("LÜFTERSTUFE ZULUFT 3", "number", "m³/h"),
        "94": ("LÜFTERSTUFE ABLUFT 1", "number", "m³/h"),
        "95": ("LÜFTERSTUFE ABLUFT 2", "number", "m³/h"),
        "96": ("LÜFTERSTUFE ABLUFT 3", "number", "m³/h"),
    },
    "4,2,3": {"90": ("PASSIVKÜHLUNG", "choice", None), "179": ("PASSIVKÜHLUNG FORTL.", "choice", None)},
    "4,2,4": {"97": ("OFEN / KAMIN", "choice", None)},
    "4,2,5": {
        "98": ("MAX. ABTAUDAUER", "number", "min"),
        "99": ("ABTAUBEGINNSCHWELLE", "number", "%"),
        "100": ("DREHZAHL FILTER", "number", "%"),
    },
    "4,3": {
        "75": ("FREIGABE SOLAR", "choice", None),
        "65": ("TEMP. DIFFERENZ", "number", "K"),
        "117": ("VERZ. VERDICHTER WW", "number", "min"),
        "160": ("WW-TEMP. SOLAR", "number", "°C"),
        "118": ("HYSTERESE SOLAR", "number", "K"),
    },
    "4,3,1": {
        "181": ("KOLLEKTORGRENZTEMP.", "number", "°C"),
        "182": ("KOLLEKTORSCHUTZTEMP.", "number", "°C"),
        "183": ("KOLLEKTORSPERRTEMP.", "number", "°C"),
        "180": ("KOLLEKTORSCHUTZ", "choice", None),
    },
    "4,4": {
        "60305": ("SGREADY AKTIVIERT", "choice", None),
        "60028": ("SG-READY EINGANG", "choice", None),
        "60317": ("Heizungspuffer", "choice", None),
        "60310": ("OBERE RAUM/PUFFERTEMP. HK1", "number", "°C"),
        "60312": ("OBERE WARMWASSER SOLLTEMP.", "number", "°C"),
    },
    "4,6": {"60101": ("CAN INTERVALL", "number", "ms")},
}


@pytest.mark.parametrize("name", sorted(EXPECTED_SETTINGS))
def test_expected_settings_present(name: str) -> None:
    settings = parser.parse_settings_page(page(name))
    for key, (title, kind, unit) in EXPECTED_SETTINGS[name].items():
        setting = settings.get(key)
        assert (setting.title, setting.kind, setting.unit) == (title, kind, unit), key
        assert setting.value is not None, key


def test_number_setting_details() -> None:
    integral = parser.parse_settings_page(page("4,0,4")).get("61")
    assert integral.value == Decimal(100)
    assert (integral.value_type, integral.minimum, integral.maximum, integral.step) == (
        "int",
        Decimal(1),
        Decimal(999),
        Decimal(1),
    )
    rise = parser.parse_settings_page(page("4,0,2")).get("35")
    assert rise.value == Decimal("0.50")
    assert (rise.value_type, rise.step) == ("double", Decimal("0.01"))
    correction = parser.parse_settings_page(page("4,0,4")).get("134")
    assert correction.value == Decimal("-2.6")
    assert (correction.minimum, correction.maximum) == (Decimal(-20), Decimal(30))


def test_choice_setting_details() -> None:
    eco = parser.parse_settings_page(page("4,1,1")).get("116")
    assert eco.value == "AUS"
    assert eco.options == {"0": "AUS", "1": "EIN"}
    assert eco.selected == "0"
    sg_input = parser.parse_settings_page(page("4,4")).get("60028")
    assert sg_input.value == "ISG PLUS"
    assert sg_input.options == {"0": "AUS", "1": "MODBUS", "4": "ISG PLUS"}
    assert sg_input.selected == "4"
    stove = parser.parse_settings_page(page("4,2,4")).get("97")
    assert stove.options["3"] == "SCHLIESSER / ÜBERWACHUNG"


def test_info_setting() -> None:
    room = parser.parse_settings_page(page("4,0")).get("14")
    assert (room.kind, room.value, room.unit) == ("info", Decimal("25.2"), "°C")


def test_missing_setting_raises() -> None:
    with pytest.raises(parser.ParseError):
        parser.parse_settings_page(page("4,0")).get("999")


def test_page_types_do_not_mix() -> None:
    assert parser.parse_info_page(page("4,0")).tables == {}
    assert parser.parse_settings_page(page("1,1")).settings == {}
    assert parser.parse_settings_page(page("login")).settings == {}
    assert parser.parse_info_page(page("login")).tables == {}


# --------------------------------------------------------------------------- network 5,0


def test_mac() -> None:
    assert parser.parse_mac(page("5,0")) == "00:00:5e:00:53:01"
    assert parser.parse_mac(page("2,0")) is None


def test_brand() -> None:
    assert parser.parse_brand(page("2,1")) == "Tecalor"
    assert parser.parse_brand("<p>&copy; STIEBEL ELTRON 2026</p>") == "Stiebel Eltron"
    assert parser.parse_brand("<p>nothing</p>") is None
