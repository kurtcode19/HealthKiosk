"""Real calibration math + persistence, without touching real hardware.

Simulation must refuse to calibrate (it would write fake factors into .env).
Hardware calibration is exercised with a fake HX711/MLX so the counts-per-kg
and offset math is checked exactly.
"""
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'

import config
from config import Config
from sensor_manager import HX711Driver, SensorManager
from dotenv import dotenv_values

# Point persistence at a throwaway file so the real .env is never touched.
tmp = tempfile.NamedTemporaryFile(delete=False)
tmp.close()
config.ENV_PATH = tmp.name

SIMULATE = Config.SIMULATE_SENSORS


class FakeHX711:
    """Counts-per-kg scale: raw = offset + kg * counts_per_kg."""

    def __init__(self, offset=1000.0, counts_per_kg=40000.0):
        self.offset = offset
        self.counts_per_kg = counts_per_kg
        self.reference_unit = 0.0
        self.raw = offset  # empty scale

    def is_ready(self):
        return True

    def tare(self, times=10):
        self.offset = self.raw
        return self.offset

    def read_average(self, times=5):
        return self.raw

    def read_median(self, times=10):
        return self.raw

    def read_trimmed(self, times=12, trim=0.2):
        return self.raw

    def read_units(self, times=5):
        if self.reference_unit <= 0:
            return None
        return (self.raw - self.offset) / self.reference_unit


try:
    # ---- simulation may not calibrate (would persist fake values)
    Config.SIMULATE_SENSORS = True
    Config.HX711_REFERENCE_UNIT = 0.0
    sim = SensorManager()
    assert sim.simulate
    assert sim.tare_weight() is None
    assert sim.calibrate_weight(20.0) is None
    assert sim.calibrate_height(170.0) is None
    assert sim.calibrate_temperature(37.0) is None
    assert sim.calibrate_temperature_points([(36.0, 37.0)]) is None
    assert sim.calibrate_weight_points([(20.0, 1.0), (40.0, 2.0)]) is None
    assert sim.calibrate_height_points([(60.0, 60.0), (120.0, 120.0)]) is None
    assert sim.calibrate_temperature_points([(30.0, 31.0), (36.0, 37.0)]) is None
    assert sim.fit_spo2_curve([(0.5, 99.0), (0.8, 96.0), (1.1, 90.0)]) is None
    assert sim.restore_calibration('Weight', 'linear_fit',
                                   {'slope': 40000, 'offset': 1000}) is None
    assert Config.HX711_REFERENCE_UNIT == 0.0

    # ---- hardware mode, fake devices
    Config.SIMULATE_SENSORS = False
    Config.WEIGHT_CALIBRATION = 1.0
    Config.HEIGHT_OFFSET = 0.0
    Config.TEMPERATURE_OFFSET = 0.0
    Config.HX711_REFERENCE_UNIT = 0.0
    sm = SensorManager()
    assert not sm.simulate
    sm._read_serial_scale = lambda: None    # never probe a real USB port
    sm._hx711 = FakeHX711()

    # Uncalibrated: no weight, no tare with nothing attached? (fake is ready)
    assert sm.read_weight() is None, 'uncalibrated scale must not report kg'
    assert sm.tare_weight() == 1000.0
    vals = dotenv_values(tmp.name)
    assert vals['HX711_TARE_COUNTS'] == '1000.0', 'zero must survive reboot'

    # Untared driver (offset != persisted): refuse kg instead of phantom mass
    untared = FakeHX711(offset=0.0)
    untared.reference_unit = 40000.0
    sm._hx711 = untared
    assert sm.read_weight() is None, 'untared scale must not report kg'
    sm._hx711 = FakeHX711()
    sm.tare_weight()

    # Empty scale -> calibration must refuse (nothing to weigh)
    assert sm.calibrate_weight(20.0) is None
    # Out-of-range reference mass -> refuse
    sm._hx711.raw = 1000.0 + 20 * 40000.0
    assert sm.calibrate_weight(500.0) is None

    # 20 kg reference -> counts per kg stored and used
    assert sm.calibrate_weight(20.0) == 20.0
    assert abs(Config.HX711_REFERENCE_UNIT - 40000.0) < 1e-6
    assert sm.read_weight() == 20.0

    # Sub-kg creep (drift/noise with nothing on the scale) reads as empty
    sm._hx711.raw = 1000.0 + 0.5 * 40000.0
    assert sm.read_weight() == 0.0, 'phantom sub-kg reading with no weight'
    sm._hx711.raw = 1000.0

    # Smoothing: one drifting sample cannot land (EMA lags a real change)
    sm._hx711.raw = 1000.0 + 21.5 * 40000.0
    steady = sm.read_weight()                      # first sample after empty
    assert steady == 21.5
    sm._hx711.raw = 1000.0 + 19.0 * 40000.0
    smoothed = sm.read_weight()
    assert 19.0 < smoothed < 21.5, 'EMA must lag a single sample change'
    sm._hx711.raw = 1000.0

    # Median sampling: a single spike must not land in a reading
    reads = [40000, 40020, 999999, 39980, 40010]
    fake_raw = types.SimpleNamespace(read_raw=lambda *a, **k: reads.pop(0))
    assert HX711Driver.read_median(fake_raw, times=5) == 40010

    # Trimmed mean drops the extremes, then averages what is left
    vals = [100, 200, 300, 400, 500, 600, 700, 800, 900, 5000]
    fake_raw = types.SimpleNamespace(read_raw=lambda *a, **k: vals.pop(0))
    assert HX711Driver.read_trimmed(fake_raw, times=10) == 550.0

    # Moving mass: the two calibration reads must agree, else refuse
    class ShakyHX711(FakeHX711):
        def __init__(self):
            super().__init__()
            self.n = 0
        def read_average(self, times=5):
            self.n += 1
            return self.offset + (20 + 1.5 * self.n) * self.counts_per_kg
    sm._hx711 = ShakyHX711()
    assert sm.calibrate_weight(20.0) is None, 'moving mass must not calibrate'

    # Implausible scale factor: refuse instead of persisting noise
    sm._hx711 = FakeHX711(counts_per_kg=6.0)
    sm._hx711.raw = 1000.0 + 200 * 6.0
    assert sm.calibrate_weight(200.0) is None, 'absurd counts/kg must not store'
    sm._hx711 = FakeHX711()
    sm.tare_weight()
    sm._hx711.raw = 1000.0 + 20 * 40000.0
    sm.calibrate_weight(20.0)

    # ---- height: reads 5 cm low -> offset +5
    sm._gpio_ready = True
    sm.read_height = lambda: 165.0
    assert sm.calibrate_height(170.0) == 5.0

    # ---- temperature: reads 1 C low -> offset +1
    sm.mlx = types.SimpleNamespace(object_temperature=36.0)
    assert sm.calibrate_temperature(37.0) == 1.0

    # Recalibrating with an existing non-zero offset must not double-count
    assert sm.calibrate_temperature(37.5) == 1.5
    assert Config.TEMPERATURE_OFFSET == 1.5

    # 1-point calibrate_temperature_points
    res = sm.calibrate_temperature_points([(36.0, 37.0)])
    assert res is not None and res['points'] == 1 and res['offset'] == 1.0

    # ---- persistence round-trip (survives reboot)
    vals = dotenv_values(tmp.name)
    assert float(vals['HX711_REFERENCE_UNIT']) == 40000.0
    assert float(vals['HX711_TARE_COUNTS']) == 1000.0
    assert vals['WEIGHT_CALIBRATION'] == '1.0'
    assert vals['HEIGHT_OFFSET'] == '5.0'
    assert vals['TEMPERATURE_OFFSET'] == '1.0'

    # ---- inverted load cell (negative counts/kg) must still read kg
    neg = FakeHX711(counts_per_kg=-40000.0)
    neg.raw = 1000.0 - 20 * 40000.0
    sm._hx711 = neg
    sm._weight_ema = 0.0
    assert sm.calibrate_weight(20.0) == 20.0, 'inverted cell must calibrate'
    assert sm.read_weight() == 20.0, 'inverted cell must report kg'
    assert Config.HX711_REFERENCE_UNIT == -40000.0
finally:
    Config.SIMULATE_SENSORS = SIMULATE
    os.remove(tmp.name)

print('test_calibration OK')
