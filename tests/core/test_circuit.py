"""Keeping the circuit below its limit (decision 19, spec 4.12)."""

from datetime import datetime, timedelta

import pytest

from custom_components.hot_water_ready.core.circuit import (
    CircuitGuard,
    CircuitSettings,
    element_amps,
    limits_are_valid,
)

NOON = datetime(2026, 12, 27, 12, 0)
ELEMENT = 10.0  # amperes


def guard() -> CircuitGuard:
    return CircuitGuard(CircuitSettings(limit=25.0, margin=2.0))  # ceiling 23 A


def test_off_never_holds_the_element_back() -> None:
    off = CircuitGuard(None)
    assert off.step(now=NOON, current=40.0, element=ELEMENT, element_on=True) is False


def test_heating_pauses_once_the_circuit_passes_the_ceiling() -> None:
    circuit = guard()
    assert circuit.step(now=NOON, current=22.0, element=ELEMENT, element_on=True) is False
    assert circuit.step(now=NOON, current=23.5, element=ELEMENT, element_on=True) is True


def test_does_not_start_when_the_element_would_not_fit() -> None:
    circuit = guard()
    assert circuit.step(now=NOON, current=14.0, element=ELEMENT, element_on=False) is True


def test_switching_off_does_not_look_like_room() -> None:
    """Off, the element is added back: 14 A plus its 10 A is still over 23 A."""
    circuit = guard()
    circuit.step(now=NOON, current=24.0, element=ELEMENT, element_on=True)
    later = NOON + timedelta(minutes=5)
    assert circuit.step(now=later, current=14.0, element=ELEMENT, element_on=False) is True


def test_resumes_once_the_element_fits_and_a_minute_has_passed() -> None:
    circuit = guard()
    circuit.step(now=NOON, current=24.0, element=ELEMENT, element_on=True)
    # 13.5 + 10 = 23.5 is still over 23: it stays off.
    assert (
        circuit.step(
            now=NOON + timedelta(minutes=2), current=13.5, element=ELEMENT, element_on=False
        )
        is True
    )
    # 12.5 + 10 = 22.5 fits, but only 30 s after it was last full.
    soon = NOON + timedelta(minutes=2, seconds=30)
    assert circuit.step(now=soon, current=12.5, element=ELEMENT, element_on=False) is True
    later = NOON + timedelta(minutes=3)
    assert circuit.step(now=later, current=12.5, element=ELEMENT, element_on=False) is False


def test_fitting_under_the_ceiling_is_enough_to_resume() -> None:
    """A house at 4.4 A and a 12.1 A element make 16.5 A, under a 17 A ceiling.

    Until 0.1.21 the element waited for a further 1 A of room; with the house steady at
    4.2 to 4.6 A it stayed off for over an hour with the water at 17 degrees.
    """
    circuit = CircuitGuard(CircuitSettings(limit=19.0, margin=2.0))
    element = element_amps(2787.0)
    circuit.step(now=NOON, current=17.9, element=element, element_on=True)
    later = NOON + timedelta(minutes=2)
    assert circuit.step(now=later, current=4.4, element=element, element_on=False) is False


def test_an_unknown_current_never_holds_the_heater_back() -> None:
    circuit = guard()
    circuit.step(now=NOON, current=30.0, element=ELEMENT, element_on=True)
    assert circuit.step(now=NOON, current=None, element=ELEMENT, element_on=False) is False
    assert circuit.holding is False


def test_without_the_element_current_only_the_reading_counts() -> None:
    circuit = guard()
    assert circuit.step(now=NOON, current=20.0, element=None, element_on=False) is False


def test_the_element_current_comes_from_its_watts() -> None:
    assert element_amps(2300.0) == pytest.approx(10.0)
    assert element_amps(None) is None
    assert element_amps(0.0) is None


def test_a_margin_that_leaves_no_room_is_refused() -> None:
    assert limits_are_valid(25.0, 2.0)
    assert not limits_are_valid(25.0, 25.0)
    assert not limits_are_valid(25.0, -1.0)
    with pytest.raises(ValueError, match="below the limit"):
        CircuitSettings(limit=10.0, margin=12.0)
