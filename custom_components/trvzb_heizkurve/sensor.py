"""Sensor »Heizkurve Offset« (zentral, 1x pro Haus)."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from .const import CONF_BASE, CONF_MAX, CONF_NAME, CONF_REF, CONF_SLOPE, DOMAIN
from .house import HouseCurve
from .logic import curve_offset


def house_device(entry: ConfigEntry) -> DeviceInfo:
    name = {**entry.data, **entry.options}.get(CONF_NAME, "Heizkurve Haus")
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=name, manufacturer="TRVZB Heizkurve")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    curve: HouseCurve = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([HeizkurveOffsetSensor(entry, curve)])


class HeizkurveOffsetSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_name = "Heizkurve Offset"
    _attr_native_unit_of_measurement = "K"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:chart-bell-curve-cumulative"
    _attr_suggested_display_precision = 2

    def __init__(self, entry: ConfigEntry, curve: HouseCurve) -> None:
        self._curve = curve
        self._attr_unique_id = f"{entry.entry_id}_offset"
        self._attr_device_info = house_device(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._curve.add_listener(self._changed))
        self.async_on_remove(
            async_track_state_change_event(self.hass, [self._curve.outdoor_entity], self._outdoor_changed)
        )

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()

    @callback
    def _outdoor_changed(self, _event) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return self._curve.outdoor_temperature is not None

    @property
    def native_value(self) -> float | None:
        return self._curve.offset

    @property
    def extra_state_attributes(self) -> dict:
        # Kurvenpunkte zum Anzeigen/Modellieren (z. B. ApexCharts-Card): Außentemperatur -> Offset
        v = self._curve.values
        points = {
            str(t): curve_offset(t, v[CONF_BASE], v[CONF_SLOPE], v[CONF_REF], v[CONF_MAX])
            for t in range(-20, 26, 2)
        }
        return {"outdoor_temperature": self._curve.outdoor_temperature, **v, "kurve": points}
