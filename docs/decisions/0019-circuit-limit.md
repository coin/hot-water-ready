# 19. Keeping the circuit under its limit

Accepted 2026-12-27. Released in 0.1.20. Spec: [3.1](../spec.md#31-the-heater-config-entry),
[4.12](../spec.md#412-keeping-the-circuit-under-its-limit).

## Context

The element is one of the largest loads in a house; with an oven and a washing machine on the
same phase it can take the phase past the breaker. In one household the element draws about
12 A on a phase that carries 4 A at rest. The owner asked for the heater to pause by itself when
the load is near the limit, as an option, and asked whether that decision belongs to the heater
or to another component. A separate automation cannot simply switch the relay off: the heater
puts it back as it wants it on every change (decision 18).

## Decision

1. **Inside the heater, for now.** Doing it without chatter needs the element's own current, which
   the heater knows from its power sensor or the element's watts. A load manager for several large
   loads (a car charger, a heat pump) would decide priorities; then the heater would take an
   outside "pause" instead, and this stays for houses with one large load.
2. **Off unless chosen**, in a collapsed section of the options, and **only with a current sensor**
   and the element's power; the form refuses it without them.
3. **The element always counts**: with it on the reading already includes it; with it off its
   current (power over 230 V) is added. Switching it off therefore never looks like room for it.
4. **One threshold and a minimum time**: off above the limit minus the margin (defaults 25 A and
   2 A); back on once the element fits under it again, and at least a minute after the circuit was
   last too full. (Changed in 0.1.22; see below.)
5. **The water comes first when in doubt**: an unknown current never holds the heater back.
6. **A pause is part of the run** the heating rate is learned from, as a rest is (decision 18).
7. **What people see**: the status stays "heating"; the card's element line says the heater is
   paused because the circuit is near its limit; the snapshot and the diagnostics carry
   `circuit_paused`.
8. **Not saved**: after a restart the current is read again.
9. **In the same release**, heat now can keep the water hot for up to 5 hours (was 2), with a
   5 h choice on the card.

## Consequences

- Heating takes longer when the house is busy; learned runs with pauses move the start earlier,
  and with them every start, busy or not.
- It keeps a breaker from tripping; it does not protect wiring, which is the circuit breaker's job.
- With a sensor on a whole phase, a load on that phase pauses the element even when it is on
  another circuit, which is the point when the limit is the main breaker's.

## Open

- An outside "pause" input for a load manager.
- Setting it from the card's settings sheet.

## Changed in 0.1.22: no extra gap to resume

0.1.20 switched the element back on only with 1 A of room beyond the margin. In the first house
that used it (limit 19 A, margin 2 A, a 12.1 A element) the rest of the house stayed at 4.2 to
4.6 A for over an hour: 16.3 to 16.7 A with the element, under the 17 A ceiling but over the 16 A
needed to resume, so the water stayed at 17 degrees with room for the element all along. The gap
was not needed: the element already counts while off, so switching it off never looks like room,
and the minute below the ceiling keeps the relay from chattering. It now resumes once the element
fits under the ceiling.
