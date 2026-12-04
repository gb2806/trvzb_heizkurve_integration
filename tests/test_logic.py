"""Einfache Tests der reinen Logik: python3 tests/test_logic.py"""
import importlib.util
import pathlib
import sys

p = pathlib.Path(__file__).parent.parent / "custom_components" / "trvzb_heizkurve" / "logic.py"
spec = importlib.util.spec_from_file_location("logic", p)
logic = importlib.util.module_from_spec(spec)
sys.modules["logic"] = logic
spec.loader.exec_module(logic)

# --- Heizkurve (Beispiel aus der Beschreibung: 2,1 K bei -2 °C) ---
assert logic.curve_offset(-2, 0.5, 0.08, 18, 5) == 2.1
assert logic.curve_offset(20, 0.5, 0.08, 18, 5) == 0.5  # über Referenz: nur Basis
assert logic.curve_offset(-40, 0.5, 0.08, 18, 5) == 5.0  # Maximum greift

BASE = dict(
    target=21.0, room=20.0, room_ok=True, curve_val=2.0, heating_wanted=True, demand_active=True,
    window_open=False, window_action="lower", window_temp=7.0, load=1.0, deviation=0.0,
    omin=0.0, omax=6.0, offset_mode="fade", fade_band=1.0, curve_target="actual", reset_on_off=True,
)


def plan(**kw):
    return logic.build_plan(**{**BASE, **kw})


# Fade: 1 K unter Soll -> voller Offset, TRV sieht 18,0
p1 = plan()
assert p1.offset == 2.0 and p1.send_temp == 18.0 and p1.setpoint == 21.0 and p1.final_mode == "heat" and not p1.reset
# Raum auf Soll -> Offset 0, TRV sieht echten Wert
p2 = plan(room=21.0)
assert p2.offset == 0.0 and p2.send_temp == 21.0
# halb im Abblendbereich
p3 = plan(room=20.5)
assert p3.offset == 1.0 and p3.send_temp == 19.5
# Heizlast + Abweichung, Clamping
p4 = plan(load=2.0, deviation=1.0, omax=3.0)
assert p4.offset == 3.0
# Soll-Modus: TRV bekommt echte Temperatur, Soll wird erhöht
p5 = plan(curve_target="setpoint")
assert p5.send_temp == 20.0 and p5.setpoint == 23.0
# Thermostat aus -> TRV aus + Reset
p6 = plan(heating_wanted=False)
assert p6.final_mode == "off" and p6.reset
# Raumsensor ausgefallen -> Fallback auf internen Sensor, Soll bleibt, kein Offset
p7 = plan(room=None, room_ok=False)
assert p7.reset and p7.final_mode == "heat" and p7.setpoint == 21.0 and p7.send_temp is None and p7.offset == 0.0
# Fenster: absenken / aus / reset
w1 = plan(window_open=True)
assert w1.setpoint == 7.0 and w1.final_mode == "heat" and w1.send_temp == 20.0 and not w1.reset
w2 = plan(window_open=True, window_action="off")
assert w2.final_mode == "off"
w3 = plan(window_open=True, window_action="reset")
assert w3.reset and w3.setpoint == 7.0
# Demand-Modus ohne Bedarf -> kein Offset
assert plan(offset_mode="demand", demand_active=False).offset == 0.0
# Setpoint-Grenzen des TRV
assert plan(target=40.0, room_ok=False, room=None).setpoint == 35.0

# --- Fenster-Tracker ---
t = logic.WindowTracker(open_s=30, close_s=60, max_open_s=180 * 60)
eff, pr = t.update(1000, [("w1", "off", 500)])
assert not eff and not pr
eff, _ = t.update(1010, [("w1", "on", 0), ("w2", "off", 900)])
assert not eff and t.next_check == 30  # Verzögerung läuft
eff, _ = t.update(1041, [("w1", "on", 31), ("w2", "off", 931)])
assert eff  # nach 30 s offen
eff, _ = t.update(1050, [("w1", "off", 0), ("w2", "off", 940)])
assert eff and t.next_check == 60  # Schließverzögerung
eff, _ = t.update(1111, [("w1", "off", 61), ("w2", "off", 1000)])
assert not eff
# zweites Fenster hält Fenster offen
t2 = logic.WindowTracker(0, 60, 0)
t2.update(0, [("a", "on", 5), ("b", "on", 5)])
eff, _ = t2.update(10, [("a", "off", 1), ("b", "on", 15)])
assert eff
# ausgefallener Sensor: geschlossen + Problem; hängender Sensor wird ignoriert
t3 = logic.WindowTracker(30, 60, 180 * 60)
eff, pr = t3.update(0, [("a", "unavailable", 10)])
assert not eff and pr and pr[0][0] == "window_unavailable:a"
t4 = logic.WindowTracker(30, 60, 180 * 60)
eff, pr = t4.update(0, [("a", "on", 4 * 3600)])
assert not eff and pr[0][0] == "window_stuck:a"
# Neustart mit bereits lange offenem Fenster: sofort wirksam
t5 = logic.WindowTracker(30, 60, 0)
eff, _ = t5.update(0, [("a", "on", 600)])
assert eff

# --- Erhaltungs-Offset (hold) ---
h0 = plan(room=22.0, target=22.0)
assert h0.send_temp == 22.0
h1 = plan(room=22.0, target=22.0, hold=0.3)
assert h1.offset == 0.3 and h1.send_temp == 21.7  # Ventil bleibt leicht offen
h2 = plan(room=22.3, target=22.0, hold=0.3)
assert h2.send_temp == 22.0  # ab Soll + hold sieht der TRV das Soll -> schließt
assert plan(room=20.0, hold=0.3).offset == 2.0  # hold ersetzt nie einen größeren Offset
assert plan(room=22.0, target=22.0, hold=0.3, window_open=True).offset == 0.0
assert plan(room=22.0, target=22.0, hold=0.3, heating_wanted=False).offset == 0.0

# --- Mehrere Sensoren ---
assert logic.aggregate([20, 22], "mean") == 21
assert logic.aggregate([20, 22, 30], "median") == 22
assert logic.aggregate([20, 22, 30, 31], "median") == 26
assert logic.aggregate([20, 22], "min") == 20 and logic.aggregate([20, 22], "max") == 22
assert logic.aggregate([21.5], "mean") == 21.5

print("alle Tests ok")
