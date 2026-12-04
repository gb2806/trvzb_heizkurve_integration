"""Konstanten für TRVZB Heizkurve."""
from __future__ import annotations

DOMAIN = "trvzb_heizkurve"

CONF_ENTRY_TYPE = "entry_type"
TYPE_HOUSE = "house"
TYPE_ROOM = "room"

# ---- Haus (Heizkurve) ----
CONF_OUTDOOR = "outdoor_sensor"
CONF_BASE = "base"
CONF_SLOPE = "slope"
CONF_REF = "reference"
CONF_MAX = "maximum"

HOUSE_DEFAULTS = {
    CONF_BASE: 0.5,
    CONF_SLOPE: 0.08,
    CONF_REF: 18.0,
    CONF_MAX: 5.0,
}

# ---- Raum ----
CONF_NAME = "name"
CONF_TRVS = "trvs"
CONF_ROOM_SENSOR = "room_sensor"
CONF_CURVE_ENTITY = "curve_entity"
CONF_WINDOWS = "window_sensors"
CONF_LOAD_FACTOR = "load_factor"
CONF_DEVIATION = "deviation"

CONF_WINDOW_ACTION = "window_action"
CONF_WINDOW_TEMP = "window_temp"
CONF_WINDOW_OPEN_DELAY = "window_open_delay"
CONF_WINDOW_CLOSE_DELAY = "window_close_delay"
CONF_WINDOW_MAX_OPEN = "window_max_open"

CONF_OFFSET_MIN = "offset_min"
CONF_OFFSET_MAX = "offset_max"
CONF_FALLBACK_OFFSET = "fallback_offset"
CONF_CURVE_TARGET = "curve_target"
CONF_OFFSET_MODE = "offset_mode"
CONF_FADE_BAND = "fade_band"

CONF_SENSOR_STRATEGY = "sensor_strategy"
CONF_CAL_MIN_CHANGE = "calibration_min_change"
CONF_OPTION_EXTERNAL = "sensor_option_external"
CONF_OPTION_INTERNAL = "sensor_option_internal"
CONF_UPDATE_INTERVAL = "update_interval"
CONF_SENSOR_MAX_AGE = "sensor_max_age"

CONF_COLD_TOL = "cold_tolerance"
CONF_HOT_TOL = "hot_tolerance"
CONF_MIN_TEMP = "min_temp"
CONF_MAX_TEMP = "max_temp"
CONF_STEP = "target_step"
CONF_INITIAL_TARGET = "initial_target"

CONF_HUMIDITY = "humidity_sensor"
CONF_SENSOR_AGGREGATE = "sensor_aggregate"
CONF_SEND_DEADBAND = "send_deadband"
CONF_HOLD_OFFSET = "hold_offset"
CONF_PRESET_COMFORT = "preset_comfort"
CONF_PRESET_ECO = "preset_eco"
CONF_PRESET_SLEEP = "preset_sleep"
CONF_PRESET_AWAY = "preset_away"

AGG_MEAN = "mean"
AGG_MEDIAN = "median"
AGG_MIN = "min"
AGG_MAX = "max"

CONF_RESET_ON_OFF = "reset_on_off"
CONF_RESET_MODE = "reset_mode"

# Auswahlwerte
WIN_LOWER = "lower"
WIN_OFF = "off"
WIN_RESET = "reset"

CURVE_ACTUAL = "actual"
CURVE_SETPOINT = "setpoint"

MODE_FADE = "fade"
MODE_DEMAND = "demand"
MODE_ALWAYS = "always"

STRAT_EXTERNAL = "external_input"
STRAT_CAL_IND = "calibration_individual"
STRAT_CAL_MEAN = "calibration_mean"

RESET_SOFT = "soft"
RESET_STRICT = "strict"

ROOM_DEFAULTS = {
    CONF_LOAD_FACTOR: 1.0,
    CONF_DEVIATION: 0.0,
    CONF_WINDOW_ACTION: WIN_LOWER,
    CONF_WINDOW_TEMP: 7.0,
    CONF_WINDOW_OPEN_DELAY: 30,
    CONF_WINDOW_CLOSE_DELAY: 60,
    CONF_WINDOW_MAX_OPEN: 180,
    CONF_OFFSET_MIN: 0.0,
    CONF_OFFSET_MAX: 6.0,
    CONF_FALLBACK_OFFSET: 1.0,
    CONF_CURVE_TARGET: CURVE_ACTUAL,
    CONF_OFFSET_MODE: MODE_FADE,
    CONF_FADE_BAND: 1.0,
    CONF_SENSOR_STRATEGY: STRAT_EXTERNAL,
    CONF_CAL_MIN_CHANGE: 0.4,
    CONF_OPTION_EXTERNAL: "",
    CONF_OPTION_INTERNAL: "",
    CONF_UPDATE_INTERVAL: 30,
    CONF_SENSOR_MAX_AGE: 180,
    CONF_COLD_TOL: 0.3,
    CONF_HOT_TOL: 0.1,
    CONF_MIN_TEMP: 5.0,
    CONF_MAX_TEMP: 26.0,
    CONF_STEP: 0.5,
    CONF_INITIAL_TARGET: 21.0,
    CONF_RESET_ON_OFF: True,
    CONF_RESET_MODE: RESET_SOFT,
    CONF_WINDOWS: [],
    CONF_SENSOR_AGGREGATE: AGG_MEAN,
    CONF_SEND_DEADBAND: 0.2,
    CONF_HOLD_OFFSET: 0.0,
    CONF_PRESET_COMFORT: 21.0,
    CONF_PRESET_ECO: 18.0,
    CONF_PRESET_SLEEP: 17.0,
    CONF_PRESET_AWAY: 15.0,
}

# Wie lange ein Problem bestehen muss, bis eine Warnung erscheint (Sekunden)
PROBLEM_GRACE_S = 300

EVENT_PROBLEM = f"{DOMAIN}_problem"
