"""Die vier Regler der Heizkurve (Basis, Steigung, Referenz, Maximum)."""
from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_BASE, CONF_MAX, CONF_REF, CONF_SLOPE, DOMAIN
from .house import HouseCurve
from .sensor import house_device

# key, Name, min, max, step, Einheit, Icon
CONTROLS = [
    (CONF_BASE, "Heizkurve Basis", 0.0, 3.0, 0.1, "K", "mdi:thermometer-plus"),
    (CONF_SLOPE, "Heizkurve Steigung", 0.0, 0.3, 0.01, "K", "mdi:chart-line"),
    (CONF_REF, "Heizkurve Referenz", 10.0, 25.0, 0.5, "°C", "mdi:thermometer-lines"),
    (CONF_MAX, "Heizkurve Maximum", 0.0, 10.0, 0.1, "K", "mdi:thermometer-alert"),
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    curve: HouseCurve = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([CurveControl(entry, curve, *c) for c in CONTROLS])


class CurveControl(RestoreNumber):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_mode = NumberMode.BOX

    def __init__(self, entry, curve: HouseCurve, key, name, vmin, vmax, step, unit, icon) -> None:
        self._curve = curve
        self._key = key
        self._attr_name = name
        self._attr_native_min_value = vmin
        self._attr_native_max_value = vmax
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = house_device(entry)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self._curve.set_value(self._key, last.native_value)

    @property
    def native_value(self) -> float:
        return self._curve.values[self._key]

    async def async_set_native_value(self, value: float) -> None:
        self._curve.set_value(self._key, value)
        self.async_write_ha_state()
