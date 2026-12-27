"""Keeping the circuit under its limit (decision 19, spec 4.12)."""

from datetime import time, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockUser,
    async_fire_time_changed,
)

from .conftest import SENSOR, SWITCH, TIAGO
from .fakes import FakeRelay

CURRENT = "sensor.phase_b_current"
CIRCUIT = {"enabled": True, "current_sensor": CURRENT, "limit_amps": 25.0, "margin_amps": 2.0}


async def _with_limit(hass: HomeAssistant, heater: MockConfigEntry, **changes: Any) -> None:
    hass.config_entries.async_update_entry(
        heater,
        options={
            **heater.options,
            "element_watts": 2300,  # 10 A at 230 V
            "circuit_limit": {**CIRCUIT, **changes},
        },
    )
    await hass.async_block_till_done()


async def _minutes(hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: float) -> None:
    for _ in range(round(minutes * 2)):
        freezer.tick(timedelta(seconds=30))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


def _current(hass: HomeAssistant, value: float | str) -> None:
    hass.states.async_set(CURRENT, str(value), {"unit_of_measurement": "A"})


async def _heating(hass: HomeAssistant, heater: MockConfigEntry) -> FakeRelay:
    """A window open now with cold water: the heater wants the element on."""
    _current(hass, 3.0)
    relay = FakeRelay(hass, SWITCH).install()
    hass.states.async_set(SENSOR, "38.0", {"unit_of_measurement": "°C"})
    await heater.runtime_data.async_add_ready_time(TIAGO, time(5, 20), frozenset({0}), True)
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH).state == "on"
    _current(hass, 13.0)  # the element's 10 A on top of the house's 3 A
    await hass.async_block_till_done()
    return relay


async def test_heating_pauses_near_the_limit_and_resumes_with_room(
    hass: HomeAssistant, heater: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await _with_limit(hass, heater)
    relay = await _heating(hass, heater)

    _current(hass, 24.0)  # an oven comes on: 11 A more
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH).state == "off"
    assert heater.runtime_data.circuit_paused
    assert hass.states.get("sensor.cylinder_status").state == "heating"  # still on its way

    _current(hass, 14.0)  # the element gone, the oven still on: 14 + 10 does not fit
    await _minutes(hass, freezer, 3)
    assert hass.states.get(SWITCH).state == "off"

    _current(hass, 3.0)  # the oven off
    await _minutes(hass, freezer, 1)
    assert hass.states.get(SWITCH).state == "on"
    assert not heater.runtime_data.circuit_paused
    assert relay.commands == ["turn_on", "turn_off", "turn_on"]


async def test_switched_off_it_never_pauses(
    hass: HomeAssistant, heater: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await _with_limit(hass, heater, enabled=False)
    relay = await _heating(hass, heater)

    _current(hass, 40.0)
    await _minutes(hass, freezer, 2)
    assert hass.states.get(SWITCH).state == "on"
    assert relay.commands == ["turn_on"]


async def test_a_sensor_that_stops_reporting_does_not_hold_the_water_back(
    hass: HomeAssistant, heater: MockConfigEntry
) -> None:
    await _with_limit(hass, heater)
    await _heating(hass, heater)
    _current(hass, 30.0)
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH).state == "off"

    _current(hass, "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH).state == "on"


async def test_the_snapshot_says_it_is_paused(
    hass: HomeAssistant, heater: MockConfigEntry, hass_admin_user: MockUser
) -> None:
    await _with_limit(hass, heater)
    await _heating(hass, heater)
    _current(hass, 24.0)
    await hass.async_block_till_done()
    assert heater.runtime_data.snapshot(hass_admin_user)["circuit_paused"] is True


async def test_the_options_refuse_it_without_what_it_needs(
    hass: HomeAssistant, heater: MockConfigEntry
) -> None:
    flow = await hass.config_entries.options.async_init(heater.entry_id)
    no_sensor = {"enabled": True, "limit_amps": 25.0, "margin_amps": 2.0}
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"circuit_limit": no_sensor, "element_watts": 2300}
    )
    assert result["type"] == "form"
    assert result["errors"] == {"base": "circuit_needs_sensor"}

    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"circuit_limit": CIRCUIT}
    )
    assert result["errors"] == {"base": "circuit_needs_element"}

    result = await hass.config_entries.options.async_configure(
        flow["flow_id"],
        {
            "circuit_limit": {**CIRCUIT, "margin_amps": 20.0, "limit_amps": 10.0},
            "element_watts": 2300,
        },
    )
    assert result["errors"] == {"base": "circuit_margin"}

    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"circuit_limit": CIRCUIT, "element_watts": 2300}
    )
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert heater.options["circuit_limit"] == CIRCUIT


async def test_the_options_leave_it_off_by_default(
    hass: HomeAssistant, heater: MockConfigEntry
) -> None:
    flow = await hass.config_entries.options.async_init(heater.entry_id)
    result = await hass.config_entries.options.async_configure(flow["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert not heater.options.get("circuit_limit", {}).get("enabled", False)
