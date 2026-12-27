"""Keeping the circuit below its limit (decision 19, spec 4.12).

The element is one of the largest loads in a house. When a sensor reports the current on the
circuit or phase the heater shares with the rest of the house, the heater can stand aside: when
the current, with the element counted, would come too near the limit, the element is switched
off, even in the middle of heating, and switched on again once there is room for it.

The element counts whether it is on or off. While it is on the sensor already includes it; while
it is off its own current is added, so switching it off does not by itself look like room for it,
and the relay does not chatter. A gap below the limit and a minimum time off do the rest.

Optional twice over: off unless chosen, and only with a current sensor. An unknown current never
holds the heater back: the water matters more, and a sensor that stops reporting says nothing
about the circuit.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

DEFAULT_LIMIT = 25.0  # amperes: a common breaker; every house sets its own
DEFAULT_MARGIN = 2.0  # amperes kept free below the limit
MIN_LIMIT = 5.0
MAX_LIMIT = 100.0
MAX_MARGIN = 20.0
NOMINAL_VOLTS = 230.0  # to turn the element's watts into amperes
RESUME_GAP = 1.0  # amperes of room needed, beyond the margin, before switching back on
MIN_OFF = timedelta(minutes=1)  # the least time off after the circuit was last too full


@dataclass(frozen=True)
class CircuitSettings:
    """Keep the current at or below `limit - margin` amperes, the element included."""

    limit: float = DEFAULT_LIMIT
    margin: float = DEFAULT_MARGIN

    def __post_init__(self) -> None:
        """A margin that leaves no room under the limit is refused; the form checks it first."""
        if not limits_are_valid(self.limit, self.margin):
            msg = f"margin {self.margin} must be below the limit {self.limit}"
            raise ValueError(msg)

    @property
    def ceiling(self) -> float:
        """The most the circuit may carry with the element on."""
        return self.limit - self.margin


def limits_are_valid(limit: float, margin: float) -> bool:
    """Whether the margin leaves room under the limit (what the settings form checks)."""
    return 0 <= margin < limit


def element_amps(watts: float | None) -> float | None:
    """The element's current at the nominal voltage; None when its power is not known."""
    if watts is None or watts <= 0:
        return None
    return watts / NOMINAL_VOLTS


class CircuitGuard:
    """Whether the element must stand aside for the circuit now; one per heater, lost on restart.

    Losing it is deliberate: after a restart the current is read again on the next step.
    """

    def __init__(self, settings: CircuitSettings | None) -> None:
        """`None` is the feature switched off: it never holds the element back."""
        self.settings = settings
        self.holding = False
        self._full_at: datetime | None = None  # when the circuit was last too full

    def step(
        self,
        *,
        now: datetime,
        current: float | None,
        element: float | None,
        element_on: bool | None,
    ) -> bool:
        """One reading; whether the element must stay off now.

        `current` is the circuit's, in amperes; `element` the element's own current;
        `element_on` whether the element is drawing now, as the relay reports it.
        """
        settings = self.settings
        if settings is None or current is None:
            self.holding = False
            self._full_at = None
            return False
        # With the element on the sensor already carries it; off, it is added.
        with_element = current if element_on else current + (element or 0.0)
        if with_element > settings.ceiling:
            self.holding = True
            self._full_at = now
        elif (
            self.holding
            and with_element <= settings.ceiling - RESUME_GAP
            and (self._full_at is None or now - self._full_at >= MIN_OFF)
        ):
            self.holding = False
        return self.holding
