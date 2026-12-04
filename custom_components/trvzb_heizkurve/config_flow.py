"""Einrichtung per Oberfläche: »Haus« (Heizkurve, 1x) und »Raum« (pro Raum)."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector as sel

from .const import (
    CONF_BASE,
    CONF_CAL_MIN_CHANGE,
    CONF_COLD_TOL,
    CONF_CURVE_ENTITY,
    CONF_CURVE_TARGET,
    CONF_DEVIATION,
    CONF_ENTRY_TYPE,
    CONF_FADE_BAND,
    CONF_FALLBACK_OFFSET,
    CONF_HOLD_OFFSET,
    CONF_HOT_TOL,
    CONF_HUMIDITY,
    CONF_INITIAL_TARGET,
    CONF_LOAD_FACTOR,
    CONF_MAX,
    CONF_MAX_TEMP,
    CONF_MIN_TEMP,
    CONF_NAME,
    CONF_PRESET_AWAY,
    CONF_PRESET_COMFORT,
    CONF_PRESET_ECO,
    CONF_PRESET_SLEEP,
    CONF_OFFSET_MAX,
    CONF_OFFSET_MIN,
    CONF_OFFSET_MODE,
    CONF_OPTION_EXTERNAL,
    CONF_OPTION_INTERNAL,
    CONF_OUTDOOR,
    CONF_REF,
    CONF_RESET_MODE,
    CONF_RESET_ON_OFF,
    CONF_ROOM_SENSOR,
    CONF_SEND_DEADBAND,
    CONF_SENSOR_AGGREGATE,
    CONF_SENSOR_MAX_AGE,
    CONF_SENSOR_STRATEGY,
    CONF_SLOPE,
    CONF_STEP,
    CONF_TRVS,
    CONF_UPDATE_INTERVAL,
    CONF_WINDOW_ACTION,
    CONF_WINDOW_CLOSE_DELAY,
    CONF_WINDOW_MAX_OPEN,
    CONF_WINDOW_OPEN_DELAY,
    CONF_WINDOW_TEMP,
    CONF_WINDOWS,
    AGG_MAX,
    AGG_MEAN,
    AGG_MEDIAN,
    AGG_MIN,
    CURVE_ACTUAL,
    CURVE_SETPOINT,
    DOMAIN,
    HOUSE_DEFAULTS,
    MODE_ALWAYS,
    MODE_DEMAND,
    MODE_FADE,
    RESET_SOFT,
    RESET_STRICT,
    ROOM_DEFAULTS,
    STRAT_CAL_IND,
    STRAT_CAL_MEAN,
    STRAT_EXTERNAL,
    TYPE_HOUSE,
    TYPE_ROOM,
    WIN_LOWER,
    WIN_OFF,
    WIN_RESET,
)


_LOGGER = logging.getLogger(__name__)


def _num(lo, hi, step, unit=None, mode="box"):
    cfg = {"min": lo, "max": hi, "step": step, "mode": sel.NumberSelectorMode(mode)}
    if unit:  # HA erlaubt hier keinen leeren Wert (None)
        cfg["unit_of_measurement"] = unit
    return sel.NumberSelector(sel.NumberSelectorConfig(**cfg))


OPTION_LABELS = {
    "window_action": {
        WIN_LOWER: "Absenken auf Fenster-Temperatur (empfohlen)",
        WIN_OFF: "Thermostat ausschalten",
        WIN_RESET: "Reset: Thermostat nutzt internen Sensor und niedrige Temperatur",
    },
    "offset_mode": {
        MODE_FADE: "Abblenden kurz vor Wunschtemperatur (empfohlen)",
        MODE_DEMAND: "Nur solange der Raum heizt",
        MODE_ALWAYS: "Immer voll (Raum kann überheizen)",
    },
    "curve_target": {
        CURVE_ACTUAL: "Gemeldete Raumtemperatur senken (empfohlen)",
        CURVE_SETPOINT: "Wunschtemperatur am Thermostat erhöhen",
    },
    "sensor_strategy": {
        STRAT_EXTERNAL: "Externer Wert an alle Thermostate (empfohlen)",
        STRAT_CAL_IND: "Kalibrierung je Thermostat einzeln",
        STRAT_CAL_MEAN: "Kalibrierung gemeinsam (Mittelwert)",
    },
    "sensor_aggregate": {
        AGG_MEAN: "Durchschnitt (empfohlen)",
        AGG_MEDIAN: "Median (unempfindlich gegen Ausreißer)",
        AGG_MIN: "Niedrigster Wert (der kälteste Sensor zählt)",
        AGG_MAX: "Höchster Wert (der wärmste Sensor zählt)",
    },
    "reset_mode": {
        RESET_SOFT: "Sanft: nur zurück auf internen Sensor (empfohlen)",
        RESET_STRICT: "Streng: interner Sensor UND Kalibrierung auf 0",
    },
}


def _dropdown(options: list[str], key: str):
    labels = OPTION_LABELS[key]
    return sel.SelectSelector(
        sel.SelectSelectorConfig(
            options=[{"value": o, "label": labels[o]} for o in options],
            mode=sel.SelectSelectorMode.DROPDOWN,
        )
    )


def _as_list(value) -> list[str]:
    if not value:
        return []
    return [value] if isinstance(value, str) else list(value)


def _d(data: dict, key: str, defaults: dict):
    return data.get(key, defaults.get(key))


def _house_schema(d: dict) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=d.get(CONF_NAME, "Heizkurve Haus")): sel.TextSelector(),
            vol.Required(CONF_OUTDOOR, default=d.get(CONF_OUTDOOR, vol.UNDEFINED)): sel.EntitySelector(
                sel.EntitySelectorConfig(domain="sensor", device_class="temperature")
            ),
            vol.Required(CONF_BASE, default=_d(d, CONF_BASE, HOUSE_DEFAULTS)): _num(0, 3, 0.1, "K"),
            vol.Required(CONF_SLOPE, default=_d(d, CONF_SLOPE, HOUSE_DEFAULTS)): _num(0, 0.3, 0.01, "K"),
            vol.Required(CONF_REF, default=_d(d, CONF_REF, HOUSE_DEFAULTS)): _num(10, 25, 0.5, "°C"),
            vol.Required(CONF_MAX, default=_d(d, CONF_MAX, HOUSE_DEFAULTS)): _num(0, 10, 0.1, "K"),
        }
    )


def _basic_schema(d: dict, *, with_name: bool) -> vol.Schema:
    s: dict = {}
    if with_name:
        s[vol.Required(CONF_NAME, default=d.get(CONF_NAME, vol.UNDEFINED))] = sel.TextSelector()
    s.update(
        {
            vol.Required(CONF_TRVS, default=d.get(CONF_TRVS, vol.UNDEFINED)): sel.EntitySelector(
                sel.EntitySelectorConfig(domain="climate", multiple=True)
            ),
            vol.Required(
                CONF_ROOM_SENSOR, default=_as_list(d.get(CONF_ROOM_SENSOR)) or vol.UNDEFINED
            ): sel.EntitySelector(
                sel.EntitySelectorConfig(domain="sensor", device_class="temperature", multiple=True)
            ),
            vol.Optional(CONF_HUMIDITY, default=_as_list(d.get(CONF_HUMIDITY))): sel.EntitySelector(
                sel.EntitySelectorConfig(domain="sensor", device_class="humidity", multiple=True)
            ),
            vol.Required(CONF_CURVE_ENTITY, default=d.get(CONF_CURVE_ENTITY, vol.UNDEFINED)): sel.EntitySelector(
                sel.EntitySelectorConfig(domain="sensor")
            ),
            vol.Required(CONF_LOAD_FACTOR, default=_d(d, CONF_LOAD_FACTOR, ROOM_DEFAULTS)): _num(0.3, 3, 0.05),
            vol.Required(CONF_DEVIATION, default=_d(d, CONF_DEVIATION, ROOM_DEFAULTS)): _num(-5, 5, 0.1, "K"),
            vol.Optional(CONF_WINDOWS, default=_d(d, CONF_WINDOWS, ROOM_DEFAULTS)): sel.EntitySelector(
                sel.EntitySelectorConfig(domain="binary_sensor", multiple=True)
            ),
            vol.Required(CONF_WINDOW_ACTION, default=_d(d, CONF_WINDOW_ACTION, ROOM_DEFAULTS)): _dropdown(
                [WIN_LOWER, WIN_OFF, WIN_RESET], "window_action"
            ),
            vol.Required(CONF_WINDOW_TEMP, default=_d(d, CONF_WINDOW_TEMP, ROOM_DEFAULTS)): _num(4, 20, 0.5, "°C"),
        }
    )
    return vol.Schema(s)


def _presets_schema(d: dict) -> vol.Schema:
    g = lambda k: _d(d, k, ROOM_DEFAULTS)  # noqa: E731
    return vol.Schema(
        {
            vol.Required(CONF_PRESET_COMFORT, default=g(CONF_PRESET_COMFORT)): _num(5, 30, 0.5, "°C"),
            vol.Required(CONF_PRESET_ECO, default=g(CONF_PRESET_ECO)): _num(5, 30, 0.5, "°C"),
            vol.Required(CONF_PRESET_SLEEP, default=g(CONF_PRESET_SLEEP)): _num(5, 30, 0.5, "°C"),
            vol.Required(CONF_PRESET_AWAY, default=g(CONF_PRESET_AWAY)): _num(5, 30, 0.5, "°C"),
        }
    )


def _advanced_schema(d: dict) -> vol.Schema:
    g = lambda k: _d(d, k, ROOM_DEFAULTS)  # noqa: E731
    return vol.Schema(
        {
            vol.Required(CONF_OFFSET_MODE, default=g(CONF_OFFSET_MODE)): _dropdown(
                [MODE_FADE, MODE_DEMAND, MODE_ALWAYS], "offset_mode"
            ),
            vol.Required(CONF_FADE_BAND, default=g(CONF_FADE_BAND)): _num(0, 3, 0.1, "K"),
            vol.Required(CONF_HOLD_OFFSET, default=g(CONF_HOLD_OFFSET)): _num(0, 1, 0.1, "K"),
            vol.Required(CONF_SENSOR_AGGREGATE, default=g(CONF_SENSOR_AGGREGATE)): _dropdown(
                [AGG_MEAN, AGG_MEDIAN, AGG_MIN, AGG_MAX], "sensor_aggregate"
            ),
            vol.Required(CONF_SEND_DEADBAND, default=g(CONF_SEND_DEADBAND)): _num(0, 1, 0.1, "K"),
            vol.Required(CONF_CURVE_TARGET, default=g(CONF_CURVE_TARGET)): _dropdown(
                [CURVE_ACTUAL, CURVE_SETPOINT], "curve_target"
            ),
            vol.Required(CONF_OFFSET_MIN, default=g(CONF_OFFSET_MIN)): _num(-5, 10, 0.1, "K"),
            vol.Required(CONF_OFFSET_MAX, default=g(CONF_OFFSET_MAX)): _num(0, 12, 0.1, "K"),
            vol.Required(CONF_FALLBACK_OFFSET, default=g(CONF_FALLBACK_OFFSET)): _num(0, 6, 0.1, "K"),
            vol.Required(CONF_SENSOR_STRATEGY, default=g(CONF_SENSOR_STRATEGY)): _dropdown(
                [STRAT_EXTERNAL, STRAT_CAL_IND, STRAT_CAL_MEAN], "sensor_strategy"
            ),
            vol.Required(CONF_CAL_MIN_CHANGE, default=g(CONF_CAL_MIN_CHANGE)): _num(0.2, 2, 0.2, "K"),
            vol.Optional(CONF_OPTION_EXTERNAL, default=g(CONF_OPTION_EXTERNAL)): sel.TextSelector(),
            vol.Optional(CONF_OPTION_INTERNAL, default=g(CONF_OPTION_INTERNAL)): sel.TextSelector(),
            vol.Required(CONF_UPDATE_INTERVAL, default=g(CONF_UPDATE_INTERVAL)): _num(1, 60, 1, "min"),
            vol.Required(CONF_SENSOR_MAX_AGE, default=g(CONF_SENSOR_MAX_AGE)): _num(0, 720, 5, "min"),
            vol.Required(CONF_WINDOW_OPEN_DELAY, default=g(CONF_WINDOW_OPEN_DELAY)): _num(0, 600, 5, "s"),
            vol.Required(CONF_WINDOW_CLOSE_DELAY, default=g(CONF_WINDOW_CLOSE_DELAY)): _num(0, 1800, 5, "s"),
            vol.Required(CONF_WINDOW_MAX_OPEN, default=g(CONF_WINDOW_MAX_OPEN)): _num(0, 1440, 10, "min"),
            vol.Required(CONF_RESET_ON_OFF, default=g(CONF_RESET_ON_OFF)): sel.BooleanSelector(),
            vol.Required(CONF_RESET_MODE, default=g(CONF_RESET_MODE)): _dropdown(
                [RESET_SOFT, RESET_STRICT], "reset_mode"
            ),
            vol.Required(CONF_COLD_TOL, default=g(CONF_COLD_TOL)): _num(0, 2, 0.1, "K"),
            vol.Required(CONF_HOT_TOL, default=g(CONF_HOT_TOL)): _num(0, 2, 0.1, "K"),
            vol.Required(CONF_MIN_TEMP, default=g(CONF_MIN_TEMP)): _num(4, 20, 0.5, "°C"),
            vol.Required(CONF_MAX_TEMP, default=g(CONF_MAX_TEMP)): _num(15, 35, 0.5, "°C"),
            vol.Required(CONF_STEP, default=g(CONF_STEP)): _num(0.1, 1, 0.1, "K"),
        }
    )


class TrvzbConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["house", "room"])

    async def async_step_house(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title=user_input[CONF_NAME], data={CONF_ENTRY_TYPE: TYPE_HOUSE, **user_input}
            )
        try:
            schema = _house_schema({})
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Formular für Heizkurve konnte nicht erstellt werden")
            return self.async_abort(reason="form_error", description_placeholders={"error": repr(err)})
        return self.async_show_form(step_id="house", data_schema=schema)

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        _LOGGER.debug("Raum-Schritt gestartet (user_input=%s)", user_input is not None)
        if user_input is not None:
            return self.async_create_entry(
                title=user_input[CONF_NAME], data={CONF_ENTRY_TYPE: TYPE_ROOM, **ROOM_DEFAULTS, **user_input}
            )
        defaults: dict[str, Any] = {}
        try:
            # Heizkurven-Sensor vorauswählen (der erste der angelegten Heizkurven)
            from homeassistant.helpers import entity_registry as er

            reg = er.async_get(self.hass)
            house_ids = {
                e.entry_id
                for e in self._async_current_entries(include_ignore=False)
                if e.data.get(CONF_ENTRY_TYPE) == TYPE_HOUSE
            }
            for ent in reg.entities.values():
                if ent.platform == DOMAIN and ent.domain == "sensor" and ent.config_entry_id in house_ids:
                    defaults[CONF_CURVE_ENTITY] = ent.entity_id
                    break
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Vorauswahl der Heizkurve nicht möglich", exc_info=True)
        try:
            schema = _basic_schema(defaults, with_name=True)
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Formular für Raum konnte nicht erstellt werden")
            return self.async_abort(reason="form_error", description_placeholders={"error": repr(err)})
        return self.async_show_form(step_id="room", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return TrvzbOptionsFlow()


class TrvzbOptionsFlow(OptionsFlow):
    """Nachträglich ändern. Raum: erst Wichtiges, dann (optional) Feinschliff."""

    def __init__(self) -> None:
        self._collected: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self.config_entry
        current = {**entry.data, **entry.options}
        if entry.data.get(CONF_ENTRY_TYPE) == TYPE_HOUSE:
            if user_input is not None:
                return self.async_create_entry(data=user_input)
            return self.async_show_form(step_id="init", data_schema=_house_schema(current))
        if user_input is not None:
            user_input.setdefault(CONF_HUMIDITY, [])
            user_input.setdefault(CONF_WINDOWS, [])
            self._collected = user_input
            return await self.async_step_presets()
        return self.async_show_form(step_id="init", data_schema=_basic_schema(current, with_name=True))

    async def async_step_presets(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = {**self.config_entry.data, **self.config_entry.options, **self._collected}
        if user_input is not None:
            self._collected = {**self._collected, **user_input}
            return await self.async_step_advanced()
        return self.async_show_form(step_id="presets", data_schema=_presets_schema(current))

    async def async_step_advanced(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = {**self.config_entry.data, **self.config_entry.options, **self._collected}
        if user_input is not None:
            return self.async_create_entry(data={**self._collected, **user_input})
        return self.async_show_form(step_id="advanced", data_schema=_advanced_schema(current))
