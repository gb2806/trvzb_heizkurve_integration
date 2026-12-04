"""Reine Rechenlogik (keine Home-Assistant-Abhängigkeit, daher einzeln testbar)."""
from __future__ import annotations

from dataclasses import dataclass

TRV_MIN = 4.0
TRV_MAX = 35.0


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def aggregate(values: list[float], mode: str) -> float:
    """Fasst mehrere Sensorwerte zusammen (Durchschnitt, Median, Min, Max)."""
    if not values:
        raise ValueError("keine Werte")
    if mode == "min":
        return min(values)
    if mode == "max":
        return max(values)
    if mode == "median":
        v = sorted(values)
        n = len(v)
        return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2
    return sum(values) / len(values)


def curve_offset(t_out: float, base: float, slope: float, ref: float, maximum: float) -> float:
    """Kurve = min(Maximum, Basis + Steigung * max(0, Referenz - Außentemperatur))."""
    return round(min(maximum, base + slope * max(0.0, ref - t_out)), 2)


def effective_offset(
    *,
    curve_val: float,
    load: float,
    deviation: float,
    omin: float,
    omax: float,
    mode: str,
    fade_band: float,
    deficit: float,
    heating_wanted: bool,
    demand_active: bool,
    hold: float = 0.0,
) -> float:
    """Offset im Raum: (Kurve * Heizlast + Abweichung), begrenzt, dann abgeblendet."""
    if not heating_wanted:
        return 0.0
    raw = clamp(curve_val * load + deviation, min(omin, omax), max(omin, omax))
    if mode == "always":
        factor = 1.0
    elif mode == "demand":
        factor = 1.0 if demand_active else 0.0
    else:  # fade
        factor = clamp(deficit / fade_band, 0.0, 1.0) if fade_band > 0 else 1.0
    result = raw * factor
    if hold > 0:
        # Erhaltungs-Offset: Ventil bleibt leicht offen, bis der Raum Soll + hold erreicht
        result = max(result, min(hold, raw))
    return round(result, 2)


@dataclass
class Plan:
    final_mode: str  # "heat" | "off"
    reset: bool  # TRVs auf internen Sensor zurück
    setpoint: float | None
    send_temp: float | None
    offset: float


def build_plan(
    *,
    target: float,
    room: float | None,
    room_ok: bool,
    curve_val: float,
    heating_wanted: bool,
    demand_active: bool,
    window_open: bool,
    window_action: str,
    window_temp: float,
    load: float,
    deviation: float,
    omin: float,
    omax: float,
    offset_mode: str,
    fade_band: float,
    curve_target: str,
    reset_on_off: bool,
    hold: float = 0.0,
) -> Plan:
    final_mode = "heat" if (heating_wanted and not (window_open and window_action == "off")) else "off"
    win_low = window_open and window_action in ("lower", "reset")

    reset = (
        (not room_ok)
        or (window_open and window_action == "reset")
        or (reset_on_off and not heating_wanted)
    )

    offset = 0.0
    send_temp: float | None = None
    if room_ok and room is not None:
        deficit = target - room
        offset = effective_offset(
            curve_val=curve_val,
            load=load,
            deviation=deviation,
            omin=omin,
            omax=omax,
            mode=offset_mode,
            fade_band=fade_band,
            deficit=deficit,
            heating_wanted=heating_wanted,
            demand_active=demand_active,
            hold=hold,
        )
        if window_open:
            offset = 0.0
        shift = offset if curve_target == "actual" else 0.0
        send_temp = round(clamp(room - shift, 0.0, 99.9), 1)

    if win_low:
        setpoint = clamp(window_temp, TRV_MIN, TRV_MAX)
    elif reset or not room_ok:
        setpoint = clamp(target, TRV_MIN, TRV_MAX)
    else:
        shift_sp = offset if curve_target == "setpoint" else 0.0
        setpoint = clamp(target + shift_sp, TRV_MIN, TRV_MAX)

    return Plan(
        final_mode=final_mode,
        reset=reset,
        setpoint=round(setpoint, 1),
        send_temp=send_temp,
        offset=offset,
    )


class WindowTracker:
    """Fenster-Logik mit Verzögerungen, mehreren Sensoren und Defekt-Erkennung.

    windows: Liste aus (entity_id, state, age_s); age_s = Sekunden seit letztem Wechsel.
    Nicht verfügbare Sensoren zählen als »geschlossen«. Meldet ein Sensor länger als
    max_open_s »offen«, wird er ignoriert (defekt/vergessen).
    """

    def __init__(self, open_s: float, close_s: float, max_open_s: float) -> None:
        self.open_s = open_s
        self.close_s = close_s
        self.max_open_s = max_open_s
        self.effective = False
        self._raw = False
        self._raw_since: float | None = None
        self.next_check: float | None = None

    def update(self, now: float, windows: list[tuple[str, str | None, float]]):
        problems: list[tuple[str, str]] = []
        raw = False
        oldest = 0.0
        for eid, state, age in windows:
            if state in (None, "unavailable", "unknown"):
                problems.append(
                    (f"window_unavailable:{eid}", f"Fenstersensor {eid} nicht verfügbar: gilt als geschlossen.")
                )
            elif state == "on":
                if self.max_open_s > 0 and age > self.max_open_s:
                    problems.append(
                        (
                            f"window_stuck:{eid}",
                            f"Fenstersensor {eid} meldet seit über {int(self.max_open_s // 60)} Minuten »offen«: wird ignoriert.",
                        )
                    )
                else:
                    raw = True
                    oldest = max(oldest, age)

        if self._raw_since is None:
            self._raw = raw
            self._raw_since = now - (oldest if raw else 0.0)
        elif raw != self._raw:
            self._raw = raw
            self._raw_since = now - (oldest if raw else 0.0)

        elapsed = now - (self._raw_since or now)
        self.next_check = None
        if raw and not self.effective:
            if elapsed >= self.open_s:
                self.effective = True
            else:
                self.next_check = self.open_s - elapsed
        elif not raw and self.effective:
            if elapsed >= self.close_s:
                self.effective = False
            else:
                self.next_check = self.close_s - elapsed
        return self.effective, problems
