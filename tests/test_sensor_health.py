"""Sensor health check + no fake hardware readings.

Simulation must report every device ready. Hardware mode with nothing
attached must return None for every reading and FAIL for every probe,
with a reason - never a plausible-looking placeholder.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'

import sensor_manager as sm_mod
from config import Config
from ocr_processor import OCRProcessor, camera_status
from sensor_manager import SensorManager

SIMULATE = Config.SIMULATE_SENSORS
GPIO, HAS_HARDWARE = sm_mod.GPIO, sm_mod._HAS_HARDWARE
MAX_DRIVER = sm_mod.MAX30102Driver

try:
    # ---- simulation: every device "ready", values simulated
    Config.SIMULATE_SENSORS = True
    sm = SensorManager()
    rows = sm.check_sensors()
    assert len(rows) == 5, rows
    assert all(ok for _, ok, _ in rows), rows
    assert all('Simulated' in detail for _, _, detail in rows), rows
    assert sm.read_weight() is not None
    assert sm.read_height() is not None
    assert sm.read_temperature() is not None
    pulse, spo2 = sm.read_pulse_oximeter()
    assert pulse is not None and spo2 is not None
    name, ok, detail = camera_status(OCRProcessor())
    assert name == 'BP camera' and ok and detail == 'Simulated', (name, ok, detail)

    # ---- hardware mode, nothing plugged in: no value may be invented
    sm_mod.GPIO, sm_mod._HAS_HARDWARE = None, False
    Config.SIMULATE_SENSORS = False
    # This suite must not read a real MAX30102 that happens to be on the bus.
    sm_mod.MAX30102Driver = lambda *a, **k: None
    sm = SensorManager()
    sm._read_serial_scale = lambda: None   # never probe a real USB port here
    assert not sm.simulate, 'hardware mode silently fell back to simulation'
    assert sm.read_weight() is None
    assert sm.read_height() is None
    assert sm.read_temperature() is None
    assert sm.read_pulse_oximeter() == (None, None)
    assert sm.press_bp_start() is False

    rows = sm.check_sensors()
    assert len(rows) == 5, rows
    assert all(not ok for _, ok, _ in rows), rows
    assert all(detail for _, _, detail in rows), rows

    # calibration with no reading must not crash or change the offset
    before = Config.TEMPERATURE_OFFSET
    assert sm.calibrate_temperature(37.0) is None
    assert Config.TEMPERATURE_OFFSET == before
finally:
    Config.SIMULATE_SENSORS = SIMULATE
    sm_mod.GPIO, sm_mod._HAS_HARDWARE = GPIO, HAS_HARDWARE
    sm_mod.MAX30102Driver = MAX_DRIVER

print('test_sensor_health OK')
