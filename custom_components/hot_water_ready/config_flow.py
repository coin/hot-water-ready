"""Setup flow (one heater per entry) and member subentry flow."""

from typing import Any, override

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector
import probatio

from .actuator import thermostat_supported
from .const import (
    COLOURS,
    CONF_ADVANCED,
    CONF_CIRCUIT_ENABLED,
    CONF_CIRCUIT_LIMIT,
    CONF_CLIMATE,
    CONF_COLOUR,
    CONF_COOLDOWN_ENABLED,
    CONF_CURRENT_SENSOR,
    CONF_ELEMENT_HEIGHT,
    CONF_ELEMENT_WATTS,
    CONF_FAULT_RECIPIENTS,
    CONF_HEATER_TYPE,
    CONF_HEATING_RATE,
    CONF_KEEP_HEATING_GAP,
    CONF_KEEP_HOT,
    CONF_LIMIT_AMPS,
    CONF_MARGIN_AMPS,
    CONF_MAX_TEMPERATURE,
    CONF_MIDDLE_PROBE_HEIGHT,
    CONF_MIDDLE_SENSOR,
    CONF_NOTIFY_TARGETS,
    CONF_PAUSE_TEMPERATURE,
    CONF_PERSON,
    CONF_POWER_SENSOR,
    CONF_RECIPIENTS,
    CONF_RELAY_COOLDOWN,
    CONF_RELAY_TEMPERATURE_SENSOR,
    CONF_RESUME_TEMPERATURE,
    CONF_RICH_NOTIFICATIONS,
    CONF_SOLAR_AWARE,
    CONF_SWITCH,
    CONF_SWITCH_OFF_PEOPLE,
    CONF_TANK_LITRES,
    CONF_TANK_ORIENTATION,
    CONF_TEMPERATURE_SENSOR,
    CONF_TOP_PROBE_HEIGHT,
    DEFAULT_MAX_TEMPERATURE,
    DOMAIN,
    HEATER_CLIMATE,
    HEATER_SWITCH,
    SUBENTRY_MEMBER,
)
from .core.circuit import (
    DEFAULT_LIMIT,
    DEFAULT_MARGIN,
    MAX_LIMIT,
    MAX_MARGIN,
    MIN_LIMIT,
    limits_are_valid,
)
from .core.controller import MAX_KEEP_HOT_MINUTES, Settings
from .core.cooldown import (
    DEFAULT_PAUSE,
    DEFAULT_RESUME,
    MAX_TEMPERATURE as MAX_RELAY_TEMPERATURE,
    MIN_TEMPERATURE as MIN_RELAY_TEMPERATURE,
    band_is_valid,
)
from .core.faults import FaultSettings
from .core.rate import ELEMENT_HEIGHTS, MAX_MANUAL_RATE, MIN_MANUAL_RATE


def _heater_schema(element: dict[Any, Any]) -> probatio.Schema:
    """Name, the element (switch or thermostat), the water sensor, an optional power sensor."""
    return probatio.Schema(
        {
            probatio.Required(CONF_NAME): selector.TextSelector(),
            **element,
            probatio.Required(CONF_TEMPERATURE_SENSOR): selector.EntitySelector(
                selector.EntitySelectorConfig(
                    domain="sensor", device_class=SensorDeviceClass.TEMPERATURE
                )
            ),
            probatio.Optional(CONF_POWER_SENSOR): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.POWER)
            ),
        }
    )


SWITCH_SCHEMA = _heater_schema(
    {
        probatio.Required(CONF_SWITCH): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="switch")
        )
    }
)
CLIMATE_SCHEMA = _heater_schema(
    {
        probatio.Required(CONF_CLIMATE): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="climate")
        )
    }
)


class HotWaterReadyConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a heater."""

    VERSION = 1

    @classmethod
    @callback
    @override
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Members are subentries of their heater."""
        return {SUBENTRY_MEMBER: MemberSubentryFlow}

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """The heater's settings; the entry's update listener reloads it."""
        return HeaterOptionsFlow()

    @override
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """(a) a switch the component runs, or (b) an existing thermostat (spec 3.1).

        A menu, as 2026.10 has no `visible` fields.
        """
        return self.async_show_menu(step_id="user", menu_options=[HEATER_SWITCH, HEATER_CLIMATE])

    async def async_step_switch(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A relay or smart plug and a water sensor."""
        return self._create_or_ask(HEATER_SWITCH, CONF_SWITCH, SWITCH_SCHEMA, user_input)

    async def async_step_climate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """An existing thermostat and a water sensor."""
        return self._create_or_ask(HEATER_CLIMATE, CONF_CLIMATE, CLIMATE_SCHEMA, user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the heater setup later (spec 3.1): the same choice, then the same fields."""
        return self.async_show_menu(
            step_id="reconfigure", menu_options=[HEATER_SWITCH, HEATER_CLIMATE]
        )

    def _create_or_ask(
        self,
        heater_type: str,
        element: str,
        schema: probatio.Schema,
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        reconfiguring = self.source == SOURCE_RECONFIGURE
        errors: dict[str, str] = {}
        if user_input is not None:
            if heater_type == HEATER_CLIMATE and not thermostat_supported(
                self.hass.states.get(user_input[CONF_CLIMATE])
            ):
                errors[CONF_CLIMATE] = "unsupported_thermostat"
            else:
                data = {
                    CONF_HEATER_TYPE: heater_type,
                    element: user_input[element],
                    CONF_TEMPERATURE_SENSOR: user_input[CONF_TEMPERATURE_SENSOR],
                }
                power = user_input.get(CONF_POWER_SENSOR)
                if not reconfiguring:
                    self._async_abort_entries_match({element: user_input[element]})
                    return self.async_create_entry(
                        title=user_input[CONF_NAME],
                        data=data,
                        options={CONF_POWER_SENSOR: power},
                    )
                entry = self._get_reconfigure_entry()
                taken = [
                    other
                    for other in self._async_current_entries(include_ignore=False)
                    if other.entry_id != entry.entry_id
                    and other.data.get(element) == user_input[element]
                ]
                if taken:
                    return self.async_abort(reason="already_configured")
                # The entry's update listener reloads it; no second reload here.
                return self.async_update_and_abort(
                    entry,
                    title=user_input[CONF_NAME],
                    data=data,
                    options={**entry.options, CONF_POWER_SENSOR: power},
                )
        if reconfiguring and user_input is None:
            entry = self._get_reconfigure_entry()
            current = {CONF_NAME: entry.title, **entry.data, **entry.options}
            schema = self.add_suggested_values_to_schema(schema, current)
        return self.async_show_form(step_id=heater_type, data_schema=schema, errors=errors)


def _member_schema(
    entry: ConfigEntry, *, virtual: bool, current: dict[str, Any] | None = None
) -> probatio.Schema:
    """Name and colour; a person for a linked member, recipients for a virtual one.

    On 2026.10 the two kinds are separate steps of a menu, as `visible` fields need 2026.11.
    """
    used = {
        subentry.data.get(CONF_COLOUR)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_MEMBER
    }
    free = next((colour for colour in COLOURS if colour not in used), COLOURS[0])
    current = current or {}

    def suggested(key: str) -> dict[str, Any]:
        # A suggestion pre-fills the field without becoming the value of an empty one.
        return {"suggested_value": current[key]} if key in current else {}

    fields: dict[Any, Any] = {
        probatio.Required(CONF_NAME, description=suggested(CONF_NAME)): selector.TextSelector()
    }
    if virtual:
        fields[probatio.Optional(CONF_RECIPIENTS, description=suggested(CONF_RECIPIENTS))] = (
            selector.EntitySelector(selector.EntitySelectorConfig(domain="person", multiple=True))
        )
    else:
        fields[probatio.Required(CONF_PERSON, description=suggested(CONF_PERSON))] = (
            selector.EntitySelector(selector.EntitySelectorConfig(domain="person"))
        )
        fields[
            probatio.Optional(CONF_NOTIFY_TARGETS, description=suggested(CONF_NOTIFY_TARGETS))
        ] = selector.EntitySelector(selector.EntitySelectorConfig(domain="notify", multiple=True))
    fields[probatio.Required(CONF_COLOUR, default=current.get(CONF_COLOUR, free))] = (
        selector.SelectSelector(
            selector.SelectSelectorConfig(options=list(COLOURS), translation_key=CONF_COLOUR)
        )
    )
    return probatio.Schema(fields)


def _member_data(user_input: dict[str, Any]) -> dict[str, Any]:
    if CONF_PERSON in user_input:
        return {
            CONF_PERSON: user_input[CONF_PERSON],
            CONF_COLOUR: user_input[CONF_COLOUR],
            CONF_NOTIFY_TARGETS: list(user_input.get(CONF_NOTIFY_TARGETS, [])),
        }
    return {
        CONF_COLOUR: user_input[CONF_COLOUR],
        CONF_RECIPIENTS: list(user_input.get(CONF_RECIPIENTS, [])),
    }


class MemberSubentryFlow(ConfigSubentryFlow):
    """Add or change a member of a heater."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """A member linked to a person, or a virtual one such as Global or Guests."""
        return self.async_show_menu(step_id="user", menu_options=["linked", "virtual"])

    async def async_step_linked(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Name, person and colour of a new linked member."""
        return self._create_or_ask("linked", user_input, virtual=False)

    async def async_step_virtual(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Name, colour and who is told, for a new virtual member."""
        return self._create_or_ask("virtual", user_input, virtual=True)

    def _create_or_ask(
        self, step_id: str, user_input: dict[str, Any] | None, *, virtual: bool
    ) -> SubentryFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title=user_input[CONF_NAME], data=_member_data(user_input)
            )
        return self.async_show_form(
            step_id=step_id, data_schema=_member_schema(self._get_entry(), virtual=virtual)
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change a member; the entry's update listener reloads it."""
        entry = self._get_entry()
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            return self.async_update_and_abort(
                entry, subentry, title=user_input[CONF_NAME], data=_member_data(user_input)
            )
        current = {CONF_NAME: subentry.title, **subentry.data}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_member_schema(
                entry, virtual=CONF_PERSON not in subentry.data, current=current
            ),
        )


def _box(low: float, high: float, step: float, unit: str) -> selector.NumberSelector:
    """A number typed into a box, with its unit."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low,
            max=high,
            step=step,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _threshold_fields(current: dict[str, Any]) -> dict[Any, Any]:
    """The fault thresholds (spec 4.8), each a number with its unit."""
    defaults = FaultSettings()
    units = {
        "sensor_timeout_minutes": ("min", 1, 60, 1),
        "sensor_recovery_minutes": ("min", 0, 30, 1),
        "not_rising_minutes": ("min", 5, 180, 5),
        "not_rising_degrees": ("°C", 0.2, 10, 0.1),
        "power_watts": ("W", 1, 1000, 1),
        "power_minutes": ("min", 1, 60, 1),
    }
    return {
        probatio.Required(name, default=current.get(name, getattr(defaults, name))): (
            selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=low,
                    max=high,
                    step=step,
                    unit_of_measurement=unit,
                    mode=selector.NumberSelectorMode.BOX,
                )
            )
        )
        for name, (unit, low, high, step) in units.items()
    }


def _cooldown_fields(current: dict[str, Any]) -> dict[Any, Any]:
    """Resting a hot relay (decision 18): off unless chosen, and only with the relay's sensor."""
    return {
        probatio.Required(
            CONF_COOLDOWN_ENABLED, default=bool(current.get(CONF_COOLDOWN_ENABLED, False))
        ): selector.BooleanSelector(),
        probatio.Optional(
            CONF_RELAY_TEMPERATURE_SENSOR,
            description={"suggested_value": current.get(CONF_RELAY_TEMPERATURE_SENSOR)},
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(
                domain="sensor", device_class=SensorDeviceClass.TEMPERATURE
            )
        ),
        probatio.Required(
            CONF_PAUSE_TEMPERATURE, default=current.get(CONF_PAUSE_TEMPERATURE, DEFAULT_PAUSE)
        ): _box(MIN_RELAY_TEMPERATURE, MAX_RELAY_TEMPERATURE, 1, "°C"),
        probatio.Required(
            CONF_RESUME_TEMPERATURE, default=current.get(CONF_RESUME_TEMPERATURE, DEFAULT_RESUME)
        ): _box(MIN_RELAY_TEMPERATURE, MAX_RELAY_TEMPERATURE, 1, "°C"),
    }


def _cooldown_errors(cooldown: dict[str, Any]) -> dict[str, str]:
    """Switched on without the relay's sensor, or with a gap too small to stop chatter."""
    if not cooldown.get(CONF_COOLDOWN_ENABLED):
        return {}
    if not cooldown.get(CONF_RELAY_TEMPERATURE_SENSOR):
        return {"base": "cooldown_needs_sensor"}
    pause = float(cooldown.get(CONF_PAUSE_TEMPERATURE, DEFAULT_PAUSE))
    resume = float(cooldown.get(CONF_RESUME_TEMPERATURE, DEFAULT_RESUME))
    if not band_is_valid(pause, resume):
        return {"base": "cooldown_band"}
    return {}


def _circuit_fields(current: dict[str, Any]) -> dict[Any, Any]:
    """The circuit limit (decision 19): off unless chosen, and only with a current sensor."""
    return {
        probatio.Required(
            CONF_CIRCUIT_ENABLED, default=bool(current.get(CONF_CIRCUIT_ENABLED, False))
        ): selector.BooleanSelector(),
        probatio.Optional(
            CONF_CURRENT_SENSOR,
            description={"suggested_value": current.get(CONF_CURRENT_SENSOR)},
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.CURRENT)
        ),
        probatio.Required(
            CONF_LIMIT_AMPS, default=current.get(CONF_LIMIT_AMPS, DEFAULT_LIMIT)
        ): _box(MIN_LIMIT, MAX_LIMIT, 0.5, "A"),
        probatio.Required(
            CONF_MARGIN_AMPS, default=current.get(CONF_MARGIN_AMPS, DEFAULT_MARGIN)
        ): _box(0, MAX_MARGIN, 0.5, "A"),
    }


def _circuit_errors(user_input: dict[str, Any]) -> dict[str, str]:
    """Switched on without a current sensor, without the element's power, or with no room."""
    circuit = user_input.get(CONF_CIRCUIT_LIMIT, {})
    if not circuit.get(CONF_CIRCUIT_ENABLED):
        return {}
    if not circuit.get(CONF_CURRENT_SENSOR):
        return {"base": "circuit_needs_sensor"}
    if not user_input.get(CONF_POWER_SENSOR) and not user_input.get(CONF_ELEMENT_WATTS):
        return {"base": "circuit_needs_element"}
    limit = float(circuit.get(CONF_LIMIT_AMPS, DEFAULT_LIMIT))
    margin = float(circuit.get(CONF_MARGIN_AMPS, DEFAULT_MARGIN))
    if not limits_are_valid(limit, margin):
        return {"base": "circuit_margin"}
    return {}


class HeaterOptionsFlow(OptionsFlow):
    """Settings that rarely change (spec 3.1)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The keep-heating-through gap, the solar rule, the rate, who may switch off..."""
        errors: dict[str, str] = {}
        cooldown_errors: dict[str, str] = {}
        circuit_errors: dict[str, str] = {}
        if user_input is not None:
            cooldown_errors = _cooldown_errors(user_input.get(CONF_RELAY_COOLDOWN, {}))
            circuit_errors = _circuit_errors(user_input)
            errors = cooldown_errors or circuit_errors
        if user_input is not None and not errors:
            # A cleared field is left out of user_input; it means nobody listed, or no sensor.
            data = {
                **self.config_entry.options,
                CONF_SWITCH_OFF_PEOPLE: [],
                CONF_FAULT_RECIPIENTS: [],
                CONF_POWER_SENSOR: None,
                CONF_MIDDLE_SENSOR: None,
                CONF_TOP_PROBE_HEIGHT: None,
                CONF_MIDDLE_PROBE_HEIGHT: None,
                CONF_HEATING_RATE: None,
                CONF_TANK_LITRES: None,
                CONF_ELEMENT_WATTS: None,
                **user_input,
            }
            return self.async_create_entry(data=data)
        # After a refused cool-down, the form comes back with what was typed in it.
        options = {**self.config_entry.options, **(user_input or {})}
        gap = options.get(CONF_KEEP_HEATING_GAP, Settings().keep_heating_gap_minutes)
        schema = probatio.Schema(
            {
                probatio.Required(CONF_KEEP_HEATING_GAP, default=gap): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        max=180,
                        step=5,
                        unit_of_measurement="min",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                probatio.Required(
                    CONF_KEEP_HOT,
                    default=options.get(CONF_KEEP_HOT, Settings().keep_hot_minutes),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        max=MAX_KEEP_HOT_MINUTES,
                        step=1,
                        unit_of_measurement="min",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                probatio.Required(
                    CONF_SOLAR_AWARE, default=options.get(CONF_SOLAR_AWARE, False)
                ): selector.BooleanSelector(),
                probatio.Optional(
                    CONF_HEATING_RATE,
                    description={"suggested_value": options.get(CONF_HEATING_RATE)},
                ): _box(MIN_MANUAL_RATE, MAX_MANUAL_RATE, 0.1, "min/°C"),
                probatio.Optional(
                    CONF_TANK_LITRES,
                    description={"suggested_value": options.get(CONF_TANK_LITRES)},
                ): _box(20, 1000, 5, "L"),
                probatio.Optional(
                    CONF_ELEMENT_WATTS,
                    description={"suggested_value": options.get(CONF_ELEMENT_WATTS)},
                ): _box(100, 10000, 50, "W"),
                probatio.Required(
                    CONF_TANK_ORIENTATION,
                    default=options.get(CONF_TANK_ORIENTATION, "vertical"),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["vertical", "horizontal"], translation_key=CONF_TANK_ORIENTATION
                    )
                ),
                probatio.Required(
                    CONF_ELEMENT_HEIGHT, default=options.get(CONF_ELEMENT_HEIGHT, "bottom")
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=list(ELEMENT_HEIGHTS), translation_key=CONF_ELEMENT_HEIGHT
                    )
                ),
                probatio.Optional(
                    CONF_TOP_PROBE_HEIGHT,
                    description={"suggested_value": options.get(CONF_TOP_PROBE_HEIGHT)},
                ): _box(0, 100, 5, "%"),
                probatio.Required(
                    CONF_MAX_TEMPERATURE,
                    default=options.get(CONF_MAX_TEMPERATURE, DEFAULT_MAX_TEMPERATURE),
                ): _box(40, 60, 1, "°C"),
                probatio.Required(
                    CONF_RICH_NOTIFICATIONS,
                    default=options.get(CONF_RICH_NOTIFICATIONS, False),
                ): selector.BooleanSelector(),
                probatio.Optional(
                    CONF_POWER_SENSOR,
                    description={"suggested_value": options.get(CONF_POWER_SENSOR)},
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", device_class="power")
                ),
                probatio.Optional(
                    CONF_MIDDLE_SENSOR,
                    description={"suggested_value": options.get(CONF_MIDDLE_SENSOR)},
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
                ),
                probatio.Optional(
                    CONF_MIDDLE_PROBE_HEIGHT,
                    description={"suggested_value": options.get(CONF_MIDDLE_PROBE_HEIGHT)},
                ): _box(0, 100, 5, "%"),
                probatio.Optional(
                    CONF_FAULT_RECIPIENTS,
                    description={"suggested_value": options.get(CONF_FAULT_RECIPIENTS, [])},
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="person", multiple=True)
                ),
                probatio.Optional(CONF_ADVANCED): section(
                    probatio.Schema(_threshold_fields(options.get(CONF_ADVANCED, {}))),
                    {"collapsed": True},
                ),
                probatio.Optional(CONF_RELAY_COOLDOWN): section(
                    probatio.Schema(_cooldown_fields(options.get(CONF_RELAY_COOLDOWN, {}))),
                    {"collapsed": not cooldown_errors},
                ),
                probatio.Optional(CONF_CIRCUIT_LIMIT): section(
                    probatio.Schema(_circuit_fields(options.get(CONF_CIRCUIT_LIMIT, {}))),
                    {"collapsed": not circuit_errors},
                ),
                probatio.Optional(
                    CONF_SWITCH_OFF_PEOPLE,
                    description={"suggested_value": options.get(CONF_SWITCH_OFF_PEOPLE, [])},
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="person", multiple=True)
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
