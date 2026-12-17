"""Resting a hot relay (decision 18, spec 4.11): off past the pause temperature, on below resume."""

from datetime import time, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from .conftest import SENSOR, SWITCH, TIAGO
from .fakes import FakeRelay

RELAY_TEMPERATURE = "sensor.cylinder_relay_temperature"
COOLDOWN = {
    "enabled": True,
    "relay_temperature_sensor": RELAY_TEMPERATURE,
    "pause_temperature": 65.0,
    "resume_temperature": 55.0,
}


async def _with_cooldown(hass: HomeAssistant, heater: MockConfigEntry, **changes: Any) -> None:
    hass.config_entries.async_update_entry(
        heater, options={**heater.options, "relay_cooldown": {**COOLDOWN, **changes}}
    )
    await hass.async_block_till_done()


async def _minutes(hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: float) -> None:
    for _ in range(round(minutes * 2)):
        freezer.tick(timedelta(seconds=30))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


def _relay_at(hass: HomeAssistant, value: float | str) -> None:
    hass.states.async_set(RELAY_TEMPERATURE, str(value), {"unit_of_measurement": "°C"})


async def _heating(hass: HomeAssistant, heater: MockConfigEntry) -> FakeRelay:
    """A window open now with cold water: the heater wants the element on."""
    _relay_at(hass, 35.0)
    relay = FakeRelay(hass, SWITCH).install()
    hass.states.async_set(SENSOR, "38.0", {"unit_of_measurement": "°C"})
    await heater.runtime_data.async_add_ready_time(TIAGO, time(5, 20), frozenset({0}), True)
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH).state == "on"
    return relay


async def test_a_hot_relay_rests_and_heating_resumes_once_it_has_cooled(
    hass: HomeAssistant, heater: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await _with_cooldown(hass, heater)
    relay = await _heating(hass, heater)

    _relay_at(hass, 66.0)
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH).state == "off"
    assert heater.runtime_data.relay_resting
    assert hass.states.get("sensor.cylinder_status").state == "heating"  # still on its way

    _relay_at(hass, 60.0)  # cooling, but not down to resume yet
    await _minutes(hass, freezer, 2)
    assert hass.states.get(SWITCH).state == "off"

    _relay_at(hass, 55.0)
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH).state == "on"
    assert not heater.runtime_data.relay_resting
    assert relay.commands == ["turn_on", "turn_off", "turn_on"]


async def test_switched_off_it_never_rests_the_relay(
    hass: HomeAssistant, heater: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await _with_cooldown(hass, heater, enabled=False)
    relay = await _heating(hass, heater)

    _relay_at(hass, 90.0)
    await _minutes(hass, freezer, 2)
    assert hass.states.get(SWITCH).state == "on"
    assert relay.commands == ["turn_on"]
    assert not heater.runtime_data.relay_resting


async def test_a_relay_that_stops_reporting_does_not_hold_the_water_back(
    hass: HomeAssistant, heater: MockConfigEntry
) -> None:
    await _with_cooldown(hass, heater)
    await _heating(hass, heater)
    _relay_at(hass, 70.0)
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH).state == "off"

    _relay_at(hass, "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(SWITCH).state == "on"


async def test_a_rest_is_part_of_the_learned_run(
    hass: HomeAssistant, heater: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The run spans the rest, so the rate learned is the one the lead gets in practice."""
    await _with_cooldown(hass, heater)
    await _heating(hass, heater)
    learner = heater.runtime_data._learner
    started = learner.state.current
    assert started is not None

    _relay_at(hass, 66.0)
    await _minutes(hass, freezer, 3)
    assert hass.states.get(SWITCH).state == "off"
    assert learner.state.current is started  # not ended by the relay going off


async def test_the_options_refuse_it_without_a_sensor_or_with_too_small_a_gap(
    hass: HomeAssistant, heater: MockConfigEntry
) -> None:
    flow = await hass.config_entries.options.async_init(heater.entry_id)
    no_sensor = {"enabled": True, "pause_temperature": 65.0, "resume_temperature": 55.0}
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"relay_cooldown": no_sensor}
    )
    assert result["type"] == "form"
    assert result["errors"] == {"base": "cooldown_needs_sensor"}

    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"relay_cooldown": {**COOLDOWN, "resume_temperature": 64.0}}
    )
    assert result["errors"] == {"base": "cooldown_band"}

    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"relay_cooldown": COOLDOWN}
    )
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert heater.options["relay_cooldown"] == COOLDOWN


async def test_the_options_leave_it_off_by_default(
    hass: HomeAssistant, heater: MockConfigEntry
) -> None:
    flow = await hass.config_entries.options.async_init(heater.entry_id)
    result = await hass.config_entries.options.async_configure(flow["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert not heater.options.get("relay_cooldown", {}).get("enabled", False)
    assert heater.runtime_data.relay_resting is False
