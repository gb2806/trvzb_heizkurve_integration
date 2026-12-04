"""Simulationstest der Regelung mit Attrappen von Home Assistant (kein echtes HA nötig)."""
import asyncio, enum, importlib, pathlib, sys, types
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).parent.parent


class Meta(type):
    def __getattr__(cls, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return Any_()


class Any_(metaclass=Meta):
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return Any_()
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return Any_()


class Mod(types.ModuleType):
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return Meta(n, (Any_,), {})


def stub(name):
    m = Mod(name); m.__path__ = []; sys.modules[name] = m; return m


for n in ["homeassistant", "homeassistant.components", "homeassistant.components.climate",
          "homeassistant.components.climate.const", "homeassistant.config_entries", "homeassistant.const",
          "homeassistant.core", "homeassistant.exceptions", "homeassistant.helpers",
          "homeassistant.helpers.entity_registry", "homeassistant.helpers.device_registry",
          "homeassistant.helpers.entity_platform", "homeassistant.helpers.event",
          "homeassistant.helpers.restore_state", "homeassistant.helpers.start", "homeassistant.util",
          "homeassistant.util.dt"]:
    stub(n)

clim = sys.modules["homeassistant.components.climate"]
class HVACMode(str, enum.Enum):
    HEAT = "heat"; OFF = "off"
class HVACAction(str, enum.Enum):
    HEATING = "heating"; IDLE = "idle"; OFF = "off"
class Feat(enum.IntFlag):
    TARGET_TEMPERATURE = 1; TURN_ON = 2; TURN_OFF = 4; PRESET_MODE = 8
class ClimateEntity:
    def async_write_ha_state(self): pass
    def async_on_remove(self, f): pass
class RestoreEntity:
    async def async_get_last_state(self): return None
    async def async_added_to_hass(self): pass
clim.ClimateEntity, clim.HVACMode, clim.HVACAction, clim.ClimateEntityFeature = ClimateEntity, HVACMode, HVACAction, Feat
cc = sys.modules["homeassistant.components.climate.const"]
cc.PRESET_NONE, cc.PRESET_COMFORT, cc.PRESET_ECO, cc.PRESET_SLEEP, cc.PRESET_AWAY = "none", "comfort", "eco", "sleep", "away"
sys.modules["homeassistant.helpers.restore_state"].RestoreEntity = RestoreEntity
const = sys.modules["homeassistant.const"]
const.ATTR_TEMPERATURE, const.STATE_UNAVAILABLE, const.STATE_UNKNOWN = "temperature", "unavailable", "unknown"
class U: CELSIUS = "°C"
const.UnitOfTemperature = U
sys.modules["homeassistant.core"].callback = lambda f: f
class HAErr(Exception): pass
sys.modules["homeassistant.exceptions"].HomeAssistantError = HAErr
sys.modules["homeassistant.util.dt"].utcnow = lambda: datetime.now(timezone.utc)
hu = sys.modules["homeassistant.util"]; hu.dt = sys.modules["homeassistant.util.dt"]

# Entity-Registry-Attrappe
class Ent:
    def __init__(self, eid, dev): self.entity_id, self.device_id, self.domain = eid, dev, eid.split(".")[0]
REG = [Ent("climate.trv1", "d1"), Ent("number.trv1_external_temperature_input", "d1"),
       Ent("number.trv1_local_temperature_calibration", "d1"), Ent("select.trv1_temperature_sensor_select", "d1"),
       Ent("climate.trv2", "d2"), Ent("number.trv2_external_temperature_input", "d2"),
       Ent("number.trv2_local_temperature_calibration", "d2"), Ent("select.trv2_temperature_sensor_select", "d2")]
er = sys.modules["homeassistant.helpers.entity_registry"]
class Reg:
    def async_get(self, eid): return next((e for e in REG if e.entity_id == eid), None)
er.async_get = lambda hass: Reg()
er.async_entries_for_device = lambda reg, dev: [e for e in REG if e.device_id == dev]
sys.modules["homeassistant.helpers"].entity_registry = er
pn = Mod("homeassistant.components.persistent_notification"); pn.__path__ = []
pn.async_create = lambda *a, **k: None; pn.async_dismiss = lambda *a, **k: None
sys.modules["homeassistant.components.persistent_notification"] = pn
sys.modules["homeassistant.components"].persistent_notification = pn
sys.modules["homeassistant.components"].climate = clim

pk = types.ModuleType("trvzb_heizkurve"); pk.__path__ = [str(ROOT / "custom_components/trvzb_heizkurve")]
sys.modules["trvzb_heizkurve"] = pk
cl = importlib.import_module("trvzb_heizkurve.climate")
const_mod = importlib.import_module("trvzb_heizkurve.const")


class State:
    def __init__(self, state, attrs=None, age=0):
        self.state, self.attributes = state, attrs or {}
        ts = datetime.now(timezone.utc) - timedelta(seconds=age)
        self.last_changed = self.last_updated = self.last_reported = ts


class FakeHass:
    def __init__(self):
        self.s, self.calls = {}, []
        self.services = self; self.states = self; self.bus = self
    def get(self, eid): return self.s.get(eid)
    async def async_call(self, domain, service, data, blocking=False): self.calls.append((domain, service, dict(data)))
    def async_fire(self, *a, **k): pass
    def async_create_task(self, coro): return asyncio.ensure_future(coro)


class Entry:
    def __init__(self, data): self.entry_id, self.data, self.options = "e1", data, {}


def setup(extra=None):
    h = FakeHass()
    for t in ("trv1", "trv2"):
        h.s[f"climate.{t}"] = State("heat", {"temperature": 21.0, "current_temperature": 20.0})
        h.s[f"number.{t}_external_temperature_input"] = State("20")
        h.s[f"number.{t}_local_temperature_calibration"] = State("0")
        h.s[f"select.{t}_temperature_sensor_select"] = State(
            "remote_temperature", {"options": ["local_temperature", "remote_temperature", "remote_source_offline"]})
    h.s["sensor.a"], h.s["sensor.b"] = State("20.0"), State("22.0")
    h.s["sensor.curve"] = State("2.0")
    h.s["sensor.hum"] = State("48")
    data = {"entry_type": "room", "name": "Test", "trvs": ["climate.trv1", "climate.trv2"],
            "room_sensor": ["sensor.a", "sensor.b"], "curve_entity": "sensor.curve", "humidity_sensor": ["sensor.hum"],
            **(extra or {})}
    t = cl.RoomThermostat(Entry(data)); t.hass = h; t.entity_id = "climate.test"
    t._target = 22.0
    return t, h


def sets(h, domain="number"): return [c for c in h.calls if c[0] == domain and c[1] == "set_value"]


async def main():
    # 1) Durchschnitt aus zwei Sensoren, Offset, beide TRVs bedient
    t, h = setup()
    await t._do_control()
    assert t._room == 21.0, t._room
    assert t.current_humidity == 48
    ext = [c for c in sets(h) if c[2]["entity_id"].endswith("external_temperature_input")]
    assert len(ext) == 2 and all(c[2]["value"] == 19.0 for c in ext), ext   # 21,0 - 2,0 (Abzug voll, 1 K unter Soll)
    # 2) Mindeständerung: gleicher Wert wird nicht erneut gesendet, Keep-alive aber schon
    h.calls.clear(); await t._do_control()
    assert not sets(h), sets(h)
    h.s["sensor.a"] = State("20.1")  # 0,05 K Mittelwertänderung < 0,2
    h.calls.clear(); await t._do_control(); assert not sets(h)
    t._force = True; h.calls.clear(); await t._do_control(); assert len(sets(h)) == 2
    # 3) Ein Sensor fällt aus -> Rest zählt weiter, Hinweis in Werten
    h.s["sensor.a"] = State("unavailable"); await t._do_control()
    assert t._room == 22.0 and t._sensor_values["sensor.a"] is None
    # 4) Sensor veraltet (älter als 180 min) zählt als ausgefallen
    h.s["sensor.a"] = State("10.0", age=4 * 3600); await t._do_control()
    assert t._room == 22.0
    # 5) Alle Sensoren weg -> Fallback auf internen Sensor, Soll bleibt
    h.s["sensor.a"] = State("unavailable"); h.s["sensor.b"] = State("unavailable")
    h.calls.clear(); await t._do_control()
    assert t._plan.reset and t._fallback_active
    assert ("select", "select_option", {"entity_id": "select.trv1_temperature_sensor_select", "option": "local_temperature"}) in h.calls, h.calls
    # 6) Ein TRV fällt aus -> der andere läuft weiter
    t, h = setup(); h.s["climate.trv1"] = State("unavailable")
    await t._do_control()
    ext = [c for c in sets(h) if c[2]["entity_id"].endswith("external_temperature_input")]
    assert [c[2]["entity_id"] for c in ext] == ["number.trv2_external_temperature_input"], ext
    # 7) Schnellauswahl
    t, h = setup()
    await t.async_set_preset_mode("eco"); assert t._target == 18.0 and t.preset_mode == "eco"
    await t.async_set_preset_mode("away"); assert t._target == 15.0
    await t.async_set_temperature(temperature=21.5); assert t.preset_mode == "none" and t._target == 21.5
    # 8) Erhaltungs-Offset: Raum auf Soll, Ventil bleibt leicht offen
    t, h = setup({"hold_offset": 0.3}); h.s["sensor.a"] = State("22.0"); h.s["sensor.b"] = State("22.0")
    await t._do_control()
    ext = [c for c in sets(h) if c[2]["entity_id"].endswith("external_temperature_input")]
    assert ext and ext[0][2]["value"] == 21.7, ext
    # 9) Alter Eintrag mit Einzel-Sensor (Text statt Liste) funktioniert weiter
    t, h = setup({"room_sensor": "sensor.b"}); await t._do_control(); assert t._room == 22.0
    print("Simulation ok")

asyncio.run(main())
