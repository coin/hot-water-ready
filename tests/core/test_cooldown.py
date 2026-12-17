"""Resting a hot relay (decision 18, spec 4.11): pause past one temperature, resume below."""

import pytest

from custom_components.hot_water_ready.core.cooldown import (
    CooldownSettings,
    RelayCooldown,
    band_is_valid,
)


def readings(cooldown: RelayCooldown, temperatures: list[float | None]) -> list[bool]:
    return [cooldown.step(t) for t in temperatures]


def test_off_never_rests_the_relay() -> None:
    assert readings(RelayCooldown(None), [50.0, 90.0, 110.0]) == [False, False, False]


def test_rests_from_the_pause_temperature_until_back_at_resume() -> None:
    cooldown = RelayCooldown(CooldownSettings(pause_at=65.0, resume_at=55.0))
    seen = readings(cooldown, [40.0, 60.0, 64.9, 65.0, 70.0, 60.0, 55.1, 55.0, 60.0, 64.0])
    assert seen == [False, False, False, True, True, True, True, False, False, False]


def test_between_the_two_temperatures_it_keeps_what_it_was_doing() -> None:
    """The gap is what stops chatter: 60 °C heats on the way up and rests on the way down."""
    cooldown = RelayCooldown(CooldownSettings(pause_at=65.0, resume_at=55.0))
    assert cooldown.step(60.0) is False
    cooldown.step(66.0)
    assert cooldown.step(60.0) is True


def test_an_unknown_temperature_never_holds_the_heater_back() -> None:
    cooldown = RelayCooldown(CooldownSettings(pause_at=65.0, resume_at=55.0))
    assert readings(cooldown, [70.0, None]) == [True, False]
    assert cooldown.resting is False


def test_a_band_too_narrow_to_stop_chatter_is_refused() -> None:
    assert band_is_valid(65.0, 63.0)
    assert not band_is_valid(65.0, 63.5)
    assert not band_is_valid(55.0, 65.0)
    with pytest.raises(ValueError, match="at least"):
        CooldownSettings(pause_at=65.0, resume_at=64.0)
