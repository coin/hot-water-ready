# 18. Resting a hot relay

Accepted 2026-12-17. Released in 0.1.18; on the card's settings sheet in 0.1.19. Spec: [3.1](../spec.md#31-the-heater-config-entry),
[4.11](../spec.md#411-resting-a-hot-relay).

## Context

A smart relay carrying a 2.7 kW element for an hour or two runs hot inside. In one household a
relay melted and its replacement reached 76 °C while heating, against about 32 °C when idle. Many
relays report their own temperature. The owner asked for the heater to switch the element off and
on at intervals so the relay can cool, as an option, accepting that heating then takes longer. A
separate automation cannot do it: the heater puts the relay back as it wants it on every change.

## Decision

1. **Off unless chosen**, in a collapsed section of the options, and **only with a sensor** for
   the relay's temperature; the form refuses one without the other.
2. **Two temperatures**: pause at one (default 70 °C), resume at the other (default 60 °C), at
   least 2 °C apart so reading noise cannot make the relay chatter. Between them it keeps doing
   what it was doing.
3. **The water comes first when in doubt**: an unknown relay temperature never holds the heater
   back.
4. **A rest is part of the run** the heating rate is learned from. The rate learned is the one the
   lead gets in practice, so the water is still ready on time once a few runs are learned.
5. **What people see**: the status stays "heating"; the card's element line says the heater is
   paused while the relay cools; the snapshot and the diagnostics carry `relay_resting`.
6. **On the card too** (0.1.19, asked after 0.1.18 shipped with the options only): the settings
   sheet has the on/off switch, the two temperatures and the relay's temperature now. The relay's
   sensor is chosen only in the options, as the card cannot pick an entity; without one the sheet
   says where to set it. Each change is an option, so the entry reloads; the temperatures are sent
   once the taps stop, as the fixed rate is.
7. **Not saved**: after a restart the relay's temperature is read again; a relay between the two
   temperatures heats until it reaches the pause temperature.

## Consequences

- Heating takes longer while the relay rests; until the rate has learned runs with rests in them,
  the first heatings may finish later than the ready time.
- The fault guard sees the relay as it is. "Not rising" counts each stretch of heating on its own,
  so with short stretches it may not get to 30 minutes; a dead element draws no current, its relay
  does not heat, and then nothing rests and the guard works as before.
- A thermostat setup can use it too (the thermostat is set to off), though it is meant for relays.
- It lowers the relay's average heat, not its peak while on. Taking the element's current off the
  relay altogether (a contactor) is the fix that needs no compromise; it is outside the integration.

## Open

- Whether to tell anyone, or raise a warning, when a relay rests often.
