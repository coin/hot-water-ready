"""Letting a hot relay cool down (decision 18, spec 4.11).

A relay carrying a large element for a long time heats up inside; one melted in the household
this was built for. When the relay reports its own temperature, the heater can rest it: past the
pause temperature the element is switched off, even in the middle of heating, and switched on
again once the relay is back down to the resume temperature. The gap between the two is what
stops it chattering.

Optional twice over: it is off unless chosen, and it needs a sensor most relays do not have.
An unknown temperature never holds the heater back: the water matters more than the rest, and a
relay that stops reporting is usually one that is gone anyway.
"""

from dataclasses import dataclass

DEFAULT_PAUSE = 70.0
DEFAULT_RESUME = 60.0
MIN_GAP = 2.0  # degrees between resume and pause, so a reading's noise cannot chatter
MIN_TEMPERATURE = 30.0
MAX_TEMPERATURE = 120.0


@dataclass(frozen=True)
class CooldownSettings:
    """Rest the relay from `pause_at` until it is back down to `resume_at` (°C)."""

    pause_at: float = DEFAULT_PAUSE
    resume_at: float = DEFAULT_RESUME

    def __post_init__(self) -> None:
        """A band too narrow to stop chatter is refused; the settings form checks it first."""
        if self.resume_at > self.pause_at - MIN_GAP:
            msg = f"resume {self.resume_at} must be at least {MIN_GAP} below pause {self.pause_at}"
            raise ValueError(msg)


def band_is_valid(pause_at: float, resume_at: float) -> bool:
    """Whether the two temperatures leave enough of a gap (what the settings form checks)."""
    return resume_at <= pause_at - MIN_GAP


class RelayCooldown:
    """Whether the relay is resting now; one instance per heater, its state lost on restart.

    Losing it is deliberate: after a restart the relay's temperature is read again, and a relay
    between the two temperatures simply heats until it reaches the pause temperature again.
    """

    def __init__(self, settings: CooldownSettings | None) -> None:
        """`None` is the feature switched off: it never rests the relay."""
        self.settings = settings
        self.resting = False

    def step(self, relay_temperature: float | None) -> bool:
        """One reading of the relay's temperature; whether the element must stay off now."""
        settings = self.settings
        if settings is None or relay_temperature is None:
            self.resting = False
            return False
        if relay_temperature >= settings.pause_at:
            self.resting = True
        elif relay_temperature <= settings.resume_at:
            self.resting = False
        return self.resting
