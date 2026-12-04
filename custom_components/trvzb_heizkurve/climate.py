"""Raum-Thermostat: steuert einen oder mehrere SONOFF TRVZB (Zigbee2MQTT)."""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from homeassistant.components import persistent_notification
from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACAction, HVACMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfTemperature
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CAL_MIN_CHANGE,
    CONF_COLD_TOL,
    CONF_CURVE_ENTITY,
    CONF_CURVE_TARGET,
    CONF_DEVIATION,
    CONF_FADE_BAND,
    CONF_FALLBACK_OFFSET,
    CONF_HOT_TOL,
    CONF_INITIAL_TARGET,
    CONF_LOAD_FACTOR,
    CONF_MAX_TEMP,
    CONF_MIN_TEMP,
    CONF_NAME,
    CONF_OFFSET_MAX,
    CONF_OFFSET_MIN,
    CONF_OFFSET_MODE,
    CONF_OPTION_EXTERNAL,
    CONF_OPTION_INTERNAL,
    CONF_RESET_MODE,
    CONF_RESET_ON_OFF,
    CONF_ROOM_SENSOR,
    CONF_SENSOR_MAX_AGE,
    CONF_SENSOR_STRATEGY,
    CONF_STEP,
    CONF_TRVS,
    CONF_UPDATE_INTERVAL,
    CONF_WINDOW_ACTION,
    CONF_WINDOW_CLOSE_DELAY,
    CONF_WINDOW_MAX_OPEN,
    CONF_WINDOW_OPEN_DELAY,
    CONF_WINDOW_TEMP,
    CONF_WINDOWS,
    DOMAIN,
    EVENT_PROBLEM,
    PROBLEM_GRACE_S,
    RESET_STRICT,
    ROOM_DEFAULTS,
    STRAT_CAL_IND,
    STRAT_CAL_MEAN,
    STRAT_EXTERNAL,
)
from .logic import Plan, WindowTracker, build_plan, clamp

_LOGGER = logging.getLogger(__name__)

_BAD = (STATE_UNAVAILABLE, STATE_UNKNOWN)


def _num(state) -> float | None:
    if state is None or state.state in _BAD:
        return None
    try:
        return float(state.state)
    except (ValueError, TypeError):
        return None


def _attr_num(state, attr: str) -> float | None:
    if state is None:
        return None
    try:
        return float(state.attributes.get(attr))
    except (ValueError, TypeError):
        return None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([RoomThermostat(entry)])


class RoomThermostat(ClimateEntity, RestoreEntity):
    """Virtueller Raum-Thermostat mit Heizkurve, Fenster-Logik und Ausfall-Fallback."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
    )
    _attr_icon = "mdi:radiator"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._cfg = {**ROOM_DEFAULTS, **entry.data, **entry.options}
        c = self._cfg
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=c[CONF_NAME], manufacturer="TRVZB Heizkurve"
        )
        self._attr_min_temp = float(c[CONF_MIN_TEMP])
        self._attr_max_temp = float(c[CONF_MAX_TEMP])
        self._attr_target_temperature_step = float(c[CONF_STEP])

        self._hvac_mode = HVACMode.HEAT
        self._target = float(c[CONF_INITIAL_TARGET])
        self._heating = False
        self._plan: Plan | None = None
        self._room: float | None = None
        self._window_open = False
        self._fallback_active = False
        self._windows = WindowTracker(
            float(c[CONF_WINDOW_OPEN_DELAY]),
            float(c[CONF_WINDOW_CLOSE_DELAY]),
            float(c[CONF_WINDOW_MAX_OPEN]) * 60,
        )
        self._running = False
        self._dirty = False
        self._first_seen: dict[str, float] = {}
        self._notified: set[str] = set()
        self._problems: list[str] = []
        self._timers: list = []
        self._notification_id = f"{DOMAIN}_{entry.entry_id}"

    # ------------------------------------------------------------------ Lebenszyklus
    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None:
            if last.state in (HVACMode.HEAT, HVACMode.OFF):
                self._hvac_mode = HVACMode(last.state)
            t = last.attributes.get(ATTR_TEMPERATURE)
            if t is not None:
                try:
                    self._target = clamp(float(t), self._attr_min_temp, self._attr_max_temp)
                except (TypeError, ValueError):
                    pass

        c = self._cfg
        watched = [c[CONF_ROOM_SENSOR], c[CONF_CURVE_ENTITY], *c[CONF_WINDOWS], *c[CONF_TRVS]]
        self.async_on_remove(async_track_state_change_event(self.hass, watched, self._handle_event))
        # Keep-alive: verhindert, dass der TRV auf seinen internen Sensor zurückfällt
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._interval_cb, timedelta(minutes=max(1, int(c[CONF_UPDATE_INTERVAL])))
            )
        )

        async def _started(_hass: HomeAssistant) -> None:
            await self._async_control()

        async_at_started(self.hass, _started)

    async def async_will_remove_from_hass(self) -> None:
        for cancel in self._timers:
            cancel()
        self._timers.clear()
        persistent_notification.async_dismiss(self.hass, self._notification_id)

    # ------------------------------------------------------------------ Trigger
    @callback
    def _handle_event(self, event: Event) -> None:
        eid = event.data["entity_id"]
        if eid in self._cfg[CONF_TRVS]:
            # Nur Verfügbarkeit des TRV beachten, sonst Rückkopplung durch eigene Schreibzugriffe
            old = event.data.get("old_state")
            new = event.data.get("new_state")
            was = old is not None and old.state not in _BAD
            now = new is not None and new.state not in _BAD
            if was == now:
                return
        self.hass.async_create_task(self._async_control())

    @callback
    def _interval_cb(self, _now) -> None:
        self.hass.async_create_task(self._async_control())

    @callback
    def _schedule_recheck(self, delay: float) -> None:
        def _cb(_now) -> None:
            self.hass.async_create_task(self._async_control())

        cancel = async_call_later(self.hass, max(1.0, delay), _cb)
        self._timers.append(cancel)

    # ------------------------------------------------------------------ Climate-Schnittstelle
    @property
    def hvac_mode(self) -> HVACMode:
        return self._hvac_mode

    @property
    def hvac_action(self) -> HVACAction:
        if self._hvac_mode == HVACMode.OFF:
            return HVACAction.OFF
        return HVACAction.HEATING if self._heating else HVACAction.IDLE

    @property
    def target_temperature(self) -> float:
        return self._target

    @property
    def current_temperature(self) -> float | None:
        return self._room

    @property
    def extra_state_attributes(self) -> dict:
        plan = self._plan
        return {
            "heizkurven_offset": plan.offset if plan else None,
            "trv_soll": plan.setpoint if plan else None,
            "trv_gemeldete_temperatur": plan.send_temp if plan else None,
            "fenster_offen": self._window_open,
            "sensor_fallback_aktiv": self._fallback_active,
            "probleme": self._problems,
        }

    async def async_set_temperature(self, **kwargs) -> None:
        if (t := kwargs.get(ATTR_TEMPERATURE)) is None:
            return
        self._target = clamp(float(t), self._attr_min_temp, self._attr_max_temp)
        self.async_write_ha_state()
        await self._async_control()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode not in (HVACMode.HEAT, HVACMode.OFF):
            return
        self._hvac_mode = hvac_mode
        self.async_write_ha_state()
        await self._async_control()

    # ------------------------------------------------------------------ Regelung
    async def _async_control(self) -> None:
        """Läuft immer nur einmal gleichzeitig; Trigger während des Laufs lösen einen weiteren Lauf aus."""
        if self._running:
            self._dirty = True
            return
        self._running = True
        try:
            while True:
                self._dirty = False
                try:
                    await self._do_control()
                except Exception:  # noqa: BLE001 - die Regelung darf nie dauerhaft abbrechen
                    _LOGGER.exception("Fehler in der Regelung von %s", self._cfg[CONF_NAME])
                if not self._dirty:
                    break
        finally:
            self._running = False

    def _age_s(self, state, attr: str = "last_changed") -> float:
        ts = getattr(state, attr, None) or state.last_updated
        return max(0.0, (dt_util.utcnow() - ts).total_seconds())

    def _resolve(self, climate_id: str) -> dict[str, str | None]:
        """Findet die Z2M-Entitäten eines TRV über dessen Gerät."""
        out: dict[str, str | None] = {"ext": None, "cal": None, "sel": None}
        reg = er.async_get(self.hass)
        ent = reg.async_get(climate_id)
        if ent is None or ent.device_id is None:
            return out
        for e in er.async_entries_for_device(reg, ent.device_id):
            if e.domain == "number" and e.entity_id.endswith("_external_temperature_input"):
                out["ext"] = e.entity_id
            elif e.domain == "number" and e.entity_id.endswith("_local_temperature_calibration"):
                out["cal"] = e.entity_id
            elif e.domain == "select" and e.entity_id.endswith("_temperature_sensor_select"):
                out["sel"] = e.entity_id
        return out

    @staticmethod
    def _pick_option(options: list[str], include: tuple[str, ...], exclude: tuple[str, ...] = ()) -> str | None:
        for o in options:
            low = str(o).lower()
            if any(k in low for k in include) and not any(k in low for k in exclude):
                return o
        return None

    async def _call(self, domain: str, service: str, data: dict) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=False)
        except HomeAssistantError as err:
            _LOGGER.warning("%s.%s fehlgeschlagen für %s: %s", domain, service, data.get("entity_id"), err)

    async def _do_control(self) -> None:
        c = self._cfg
        hass = self.hass
        now = time.time()

        # ---- Raumsensor
        room_state = hass.states.get(c[CONF_ROOM_SENSOR])
        room = _num(room_state)
        max_age = float(c[CONF_SENSOR_MAX_AGE])
        room_ok = room is not None
        if room_ok and max_age > 0 and room_state is not None:
            room_ok = self._age_s(room_state, "last_reported") <= max_age * 60
        self._room = room

        # ---- Heizkurve
        curve_val = _num(hass.states.get(c[CONF_CURVE_ENTITY]))
        curve_fallback = curve_val is None
        if curve_val is None:
            curve_val = float(c[CONF_FALLBACK_OFFSET])

        # ---- Fenster
        wins = []
        for w in c[CONF_WINDOWS]:
            st = hass.states.get(w)
            wins.append((w, st.state if st else None, self._age_s(st) if st else 0.0))
        self._window_open, win_problems = self._windows.update(now, wins)
        if self._windows.next_check is not None:
            self._schedule_recheck(self._windows.next_check + 1)

        # ---- Hysterese / Heizbedarf
        heating_wanted = self._hvac_mode == HVACMode.HEAT
        if not heating_wanted:
            self._heating = False
        elif room is None or not room_ok:
            self._heating = True  # Sensor unbekannt: TRVs regeln selbst
        elif room <= self._target - float(c[CONF_COLD_TOL]):
            self._heating = True
        elif room >= self._target + float(c[CONF_HOT_TOL]):
            self._heating = False

        # ---- Plan
        plan = build_plan(
            target=self._target,
            room=room,
            room_ok=room_ok,
            curve_val=curve_val,
            heating_wanted=heating_wanted,
            demand_active=self._heating,
            window_open=self._window_open,
            window_action=c[CONF_WINDOW_ACTION],
            window_temp=float(c[CONF_WINDOW_TEMP]),
            load=float(c[CONF_LOAD_FACTOR]),
            deviation=float(c[CONF_DEVIATION]),
            omin=float(c[CONF_OFFSET_MIN]),
            omax=float(c[CONF_OFFSET_MAX]),
            offset_mode=c[CONF_OFFSET_MODE],
            fade_band=float(c[CONF_FADE_BAND]),
            curve_target=c[CONF_CURVE_TARGET],
            reset_on_off=bool(c[CONF_RESET_ON_OFF]),
        )
        self._plan = plan
        self._fallback_active = not room_ok

        # ---- TRVs (jeder einzeln, Ausfall eines TRV stoppt die anderen nicht)
        locals_ = []
        for trv in c[CONF_TRVS]:
            lt = _attr_num(hass.states.get(trv), "current_temperature")
            if lt is not None and hass.states.get(trv).state not in _BAD:
                locals_.append(lt)
        mean_local = sum(locals_) / len(locals_) if locals_ else None

        trv_problems: list[tuple[str, str]] = []
        for trv in c[CONF_TRVS]:
            try:
                prob = await self._apply_trv(trv, plan, room_ok, mean_local)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Fehler bei %s", trv)
                prob = None
            if prob:
                trv_problems.append(prob)

        # ---- Probleme sammeln
        problems: list[tuple[str, str]] = []
        if not room_ok:
            problems.append(
                (
                    "room_sensor",
                    f"Raumsensor {c[CONF_ROOM_SENSOR]} ausgefallen oder veraltet: "
                    "die Thermostate nutzen ihren internen Sensor (Fallback).",
                )
            )
        if curve_fallback:
            problems.append(
                ("curve", f"Heizkurve {c[CONF_CURVE_ENTITY]} nicht verfügbar: Ersatz-Offset wird verwendet.")
            )
        problems += win_problems + trv_problems
        self._publish_problems(problems, now)
        self.async_write_ha_state()

    async def _apply_trv(self, trv: str, plan: Plan, room_ok: bool, mean_local: float | None):
        c = self._cfg
        hass = self.hass
        st = hass.states.get(trv)
        if st is None or st.state in _BAD:
            return (f"trv_unavailable:{trv}", f"Thermostat {trv} nicht erreichbar: wird übersprungen, die anderen laufen weiter.")

        ents = self._resolve(trv)
        sel_state = hass.states.get(ents["sel"]) if ents["sel"] else None
        options = list(sel_state.attributes.get("options", [])) if sel_state else []
        ext_opt = c[CONF_OPTION_EXTERNAL] or self._pick_option(options, ("remote", "external"), ("offline",))
        int_opt = c[CONF_OPTION_INTERNAL] or self._pick_option(options, ("local", "internal"))
        trv_sp = _attr_num(st, ATTR_TEMPERATURE)
        trv_local = _attr_num(st, "current_temperature")
        problem = None

        async def set_mode() -> None:
            if st.state != plan.final_mode:
                await self._call("climate", "set_hvac_mode", {"entity_id": trv, "hvac_mode": plan.final_mode})

        async def set_setpoint() -> None:
            if plan.final_mode == "heat" and plan.setpoint is not None:
                if trv_sp is None or abs(trv_sp - plan.setpoint) > 0.05:
                    await self._call("climate", "set_temperature", {"entity_id": trv, ATTR_TEMPERATURE: plan.setpoint})

        async def select(option: str | None) -> None:
            if ents["sel"] and option and sel_state is not None and sel_state.state != option:
                await self._call("select", "select_option", {"entity_id": ents["sel"], "option": option})

        if plan.reset:
            # Zurück auf internen Sensor (Fallback / Aus / Fenster-Reset)
            await select(int_opt)
            cal_now = _num(hass.states.get(ents["cal"])) if ents["cal"] else None
            if c[CONF_RESET_MODE] == RESET_STRICT and cal_now is not None and abs(cal_now) > 0.05:
                await self._call("number", "set_value", {"entity_id": ents["cal"], "value": 0})
            await set_mode()
            await set_setpoint()
            return None

        await set_mode()
        await set_setpoint()
        if plan.final_mode != "heat" or not room_ok or plan.send_temp is None:
            return None

        strategy = c[CONF_SENSOR_STRATEGY]
        if strategy == STRAT_EXTERNAL:
            if ents["ext"] and ents["sel"] and ext_opt:
                await select(ext_opt)
                await self._call("number", "set_value", {"entity_id": ents["ext"], "value": plan.send_temp})
            else:
                problem = (
                    f"trv_entities:{trv}",
                    f"Für {trv} fehlen Zigbee2MQTT-Entitäten (external_temperature_input / "
                    "temperature_sensor_select) oder die Select-Option ist unbekannt.",
                )
        elif strategy in (STRAT_CAL_IND, STRAT_CAL_MEAN):
            cal_now = _num(hass.states.get(ents["cal"])) if ents["cal"] else None
            ref_local = mean_local if strategy == STRAT_CAL_MEAN else trv_local
            if ents["cal"] and int_opt and cal_now is not None and ref_local is not None:
                await select(int_opt)
                new_cal = clamp(round((cal_now + plan.send_temp - ref_local) / 0.2) * 0.2, -12.0, 12.0)
                new_cal = round(new_cal, 1)
                if abs(new_cal - cal_now) >= float(c[CONF_CAL_MIN_CHANGE]):
                    await self._call("number", "set_value", {"entity_id": ents["cal"], "value": new_cal})
        return problem

    # ------------------------------------------------------------------ Warnungen
    def _publish_problems(self, problems: list[tuple[str, str]], now: float) -> None:
        keys = {k for k, _ in problems}
        for k in list(self._first_seen):
            if k not in keys:
                del self._first_seen[k]
        for k in keys:
            if k not in self._first_seen:
                self._first_seen[k] = now
                self._schedule_recheck(PROBLEM_GRACE_S + 2)

        active = {k: t for k, t in problems if now - self._first_seen[k] >= PROBLEM_GRACE_S}
        self._problems = list(active.values())

        active_keys = set(active)
        if active_keys == self._notified:
            return
        new_keys = active_keys - self._notified
        self._notified = active_keys
        if active:
            persistent_notification.async_create(
                self.hass,
                "\n".join(f"- {t}" for t in active.values()),
                title=f"Heizung: Störung ({self._cfg[CONF_NAME]})",
                notification_id=self._notification_id,
            )
            if new_keys:
                # Ereignis für eigene Automationen (z. B. Push-Nachricht)
                self.hass.bus.async_fire(
                    EVENT_PROBLEM,
                    {
                        "entity_id": self.entity_id,
                        "room": self._cfg[CONF_NAME],
                        "problems": list(active.values()),
                    },
                )
        else:
            persistent_notification.async_dismiss(self.hass, self._notification_id)
