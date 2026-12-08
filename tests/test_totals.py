"""MonotonicTotal: no drops, large jumps only when confirmed."""

from __future__ import annotations

from decimal import Decimal as D
import importlib.util
from pathlib import Path
import sys

_spec = importlib.util.spec_from_file_location(
    "isg_portal_totals",
    Path(__file__).resolve().parents[1] / "custom_components" / "isg_portal" / "totals.py",
)
totals = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = totals
_spec.loader.exec_module(totals)


def test_first_reading_and_normal_growth() -> None:
    t = totals.MonotonicTotal()
    assert t.value is None
    assert t.update(D("19006.800")) == D("19006.800")
    assert t.update(D("19006.950")) == D("19006.950")
    assert t.update(D("19006.950")) == D("19006.950")


def test_drop_is_ignored() -> None:
    """Midnight read between the register updates: SUMME not yet raised, TAG already reset."""
    t = totals.MonotonicTotal()
    t.update(D("19006.800"))
    assert t.update(D("18999.810")) == D("19006.800")
    assert t.update(D("19006.810")) == D("19006.810")


def test_spike_is_ignored_unless_confirmed() -> None:
    """Midnight read the other way round: SUMME raised, TAG not yet reset (one poll only)."""
    t = totals.MonotonicTotal()
    t.update(D("19006.800"))
    assert t.update(D("19013.800")) == D("19006.800")  # +7 kWh in one poll: held back
    assert t.update(D("19006.810")) == D("19006.810")  # next poll is normal again
    assert t.value == D("19006.810")


def test_confirmed_jump_is_accepted() -> None:
    """After an outage a large but real increase is accepted on the second reading."""
    t = totals.MonotonicTotal()
    t.update(D("100"))
    assert t.update(D("110")) == D("100")
    assert t.update(D("110.1")) == D("110.1")


def test_custom_limit() -> None:
    t = totals.MonotonicTotal(jump_limit=D("0.5"))
    t.update(D("1"))
    assert t.update(D("1.4")) == D("1.4")
    assert t.update(D("2.0")) == D("1.4")
