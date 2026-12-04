"""TRVZB Heizkurve: Raum-Thermostat mit außentemperaturabhängiger Heizkurve."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_ENTRY_TYPE, CONF_NAME, DOMAIN, TYPE_HOUSE
from .house import HouseCurve

PLATFORMS_HOUSE = [Platform.SENSOR, Platform.NUMBER]
PLATFORMS_ROOM = [Platform.CLIMATE]


def _platforms(entry: ConfigEntry) -> list[Platform]:
    return PLATFORMS_HOUSE if entry.data.get(CONF_ENTRY_TYPE) == TYPE_HOUSE else PLATFORMS_ROOM


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})
    name = {**entry.data, **entry.options}.get(CONF_NAME)
    if name and entry.title != name:
        hass.config_entries.async_update_entry(entry, title=name)
    if entry.data.get(CONF_ENTRY_TYPE) == TYPE_HOUSE:
        hass.data[DOMAIN][entry.entry_id] = HouseCurve(hass, {**entry.data, **entry.options})
    await hass.config_entries.async_forward_entry_setups(entry, _platforms(entry))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, _platforms(entry))
    if ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return ok


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
