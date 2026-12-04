"""Zentrale Heizkurve des Hauses (1x pro Haus)."""
from __future__ import annotations

from collections.abc import Callable

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback

from .const import CONF_BASE, CONF_MAX, CONF_OUTDOOR, CONF_REF, CONF_SLOPE, HOUSE_DEFAULTS
from .logic import curve_offset


class HouseCurve:
    """Hält die vier Kurvenwerte und berechnet den Offset aus der Außentemperatur."""

    def __init__(self, hass: HomeAssistant, cfg: dict) -> None:
        self.hass = hass
        self.outdoor_entity: str = cfg[CONF_OUTDOOR]
        self.values: dict[str, float] = {
            key: float(cfg.get(key, default)) for key, default in HOUSE_DEFAULTS.items()
        }
        self._listeners: list[Callable[[], None]] = []

    @callback
    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)

        def _remove() -> None:
            if cb in self._listeners:
                self._listeners.remove(cb)

        return _remove

    @callback
    def set_value(self, key: str, value: float) -> None:
        self.values[key] = float(value)
        for cb in list(self._listeners):
            cb()

    @property
    def outdoor_temperature(self) -> float | None:
        state = self.hass.states.get(self.outdoor_entity)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        try:
            return float(state.state)
        except ValueError:
            return None

    @property
    def offset(self) -> float | None:
        t_out = self.outdoor_temperature
        if t_out is None:
            return None
        v = self.values
        return curve_offset(t_out, v[CONF_BASE], v[CONF_SLOPE], v[CONF_REF], v[CONF_MAX])
