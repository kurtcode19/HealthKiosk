"""Agreement gates and calibration fits, without touching real hardware.

Weight, height and temperature gates are exercised with fakes; the new
multi-point fits and validation stats are pure math. No real hardware.
"""
import os
import sys
import tempfile
import math
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'

import config  # noqa: E402
from config import Config  # noqa: E402
from sensor_manager import (SensorManager, agreeing_median, stable_weight,
                            linear_fit, quadratic_fit, validation_stats,
                            spo2_from_ratio, WEIGHT_STEADY_MIN,
                            WEIGHT_EMPTY_WINDOWS, PULSE_STABLE_READS)  # noqa: E402
from dotenv import dotenv_values  # noqa: E402

# Persistence goes to a throwaway file, never the real .env.
tmp = tempfile.NamedTemporaryFile(delete=False)
tmp.close()
config.ENV_PATH = tmp.name


class FakeMLX:
    def __init__(self, values):
        self.values = iter(values)

    @property
    def object_temperature(self):
        return next(self.values)


class FakeScale:
    """Counts = offset + kg * counts_per_kg."""

    def __init__(self, counts_per_kg=40000.0, offset=1000.0):
        self.offset = offset
        self.reference_unit = 0.0
        self.counts_per_kg = counts_per_kg
        self.raw = offset

    def is_ready(self):
        return True

    def read_trimmed(self, times=12, trim=0.2):
        return self.raw


def bare_manager():
    """SensorManager without touching GPIO/I2C at construction."""
    sm = SensorManager.__new__(SensorManager)
    sm.simulate = False
    return sm


try:
    # ---- weight: quiet platform accepted, movement/empty/too few rejected
    assert stable_weight([70.0] * 13) == 70.0
    assert stable_weight([70.0, 71.0, 72.0, 73.0, 74.0]) is None
    assert stable_weight([70.0] * 12) is None
    assert stable_weight([0.2] * 13) is None
    # A few shifted windows no longer discard an otherwise still person.
    assert stable_weight([70.0] * 16 + [85.0] * 2) == 70.0
    assert stable_weight([70.0] * 10 + [85.0] * 8) is None

    sm = bare_manager()
    sm._hx711 = type('H', (), {
        'offset': 1000.0, 'reference_unit': 40000.0,
        'read_trimmed': lambda self, times=5: 1000.0 + 70.0 * 40000.0,
    })()
    Config.WEIGHT_CALIBRATION = 1.0
    assert sm.read_weight_stable() == (70.0, None)

    # A steady platform ends the read early instead of waiting for all 18.
    class SteadyScale:
        offset = 1000.0
        reference_unit = 40000.0

        def __init__(self):
            self.calls = 0

        def read_trimmed(self, times=8):
            self.calls += 1
            return self.offset + 70.0 * self.reference_unit

    steady = SteadyScale()
    sm._hx711 = steady
    assert sm.read_weight_stable() == (70.0, None)
    assert steady.calls == WEIGHT_STEADY_MIN, steady.calls

    # The live callback shows the weight while the read is still running.
    shown = []
    sm._hx711 = SteadyScale()
    assert sm.read_weight_stable(shown.append) == (70.0, None)
    assert shown and shown[-1] == (70.0, None), shown

    # ---- pulse: only three agreeing live evaluations are captured
    def pulse_samples(bpm=72, n=600, rate=100):
        hz = bpm / 60.0
        return [(int(90_000 + 1_500 * math.sin(2 * math.pi * hz * i / rate)),
                 int(100_000 + 3_000 * math.sin(2 * math.pi * hz * i / rate)))
                for i in range(n)]

    class FakeMAX:
        def __init__(self, chunks):
            self.chunks = chunks
            self.calls = 0

        def drain(self):
            pass

        def collect(self, seconds=1.0, drain=True):
            assert drain is False, "live reads must keep the FIFO running"
            self.calls += 1
            return self.chunks[(self.calls - 1) % len(self.chunks)]

    seen = []
    sm._max30102 = FakeMAX([pulse_samples()])
    pulse, spo2, reason = sm.read_pulse_stable(seen.append)
    assert reason is None and 70 <= pulse <= 74, (pulse, spo2, reason)
    assert len(seen) == PULSE_STABLE_READS, len(seen)

    # Alternating pulse never agrees three times: refuse instead of guessing.
    sm._max30102 = FakeMAX([pulse_samples(60), pulse_samples(90)])
    assert sm.read_pulse_stable() == (None, None, 'unstable')

    # Cancel stops the live read before it captures anything.
    cancel = threading.Event()
    cancel.set()
    sm._max30102 = FakeMAX([pulse_samples()])
    assert sm.read_pulse_stable(cancel=cancel) == (None, None, 'cancelled')

    # One slow window must not abort the whole measurement.
    class FlakyScale:
        offset = 1000.0
        reference_unit = 40000.0

        def __init__(self):
            self.calls = 0

        def read_trimmed(self, times=8):
            self.calls += 1
            if self.calls == 5:
                return None
            return self.offset + 70.0 * self.reference_unit

    sm._hx711 = FlakyScale()
    assert sm.read_weight_stable() == (70.0, None)

    # Two bad windows do not force the full 18-window cap.
    class SpikyScale:
        offset = 1000.0
        reference_unit = 40000.0

        def __init__(self):
            self.calls = 0

        def read_trimmed(self, times=8):
            self.calls += 1
            kg = 1.0 if self.calls in (3, 7) else 70.0
            return self.offset + kg * self.reference_unit

    spiky = SpikyScale()
    sm._hx711 = spiky
    assert sm.read_weight_stable() == (70.0, None)
    assert spiky.calls == WEIGHT_STEADY_MIN + 2, spiky.calls  # 6 good + 2 bad

    # The reason names the fault instead of the generic "stand still" hint.
    sm._hx711 = type('H', (), {'offset': 0.0, 'reference_unit': 40000.0})()
    assert sm.read_weight_stable() == (None, 'not zeroed')
    sm._hx711 = type('H', (), {'offset': 1000.0, 'reference_unit': 0.0})()
    assert sm.read_weight_stable() == (None, 'not calibrated')

    # An empty platform gives up early instead of running the full cap.
    class EmptyScale:
        offset = 1000.0
        reference_unit = 40000.0

        def __init__(self):
            self.calls = 0

        def read_trimmed(self, times=8):
            self.calls += 1
            return self.offset

    empty = EmptyScale()
    sm._hx711 = empty
    assert sm.read_weight_stable() == (None, 'no weight')
    assert empty.calls == WEIGHT_EMPTY_WINDOWS, empty.calls

    class MovingScale:
        offset = 1000.0
        reference_unit = 40000.0

        def __init__(self):
            self.n = 0

        def read_trimmed(self, times=8):
            self.n += 1
            kg = 69.0 if self.n % 2 else 71.0
            return self.offset + kg * self.reference_unit

    sm._hx711 = MovingScale()
    assert sm.read_weight_stable() == (None, 'moving')

    # ---- temperature: cluster accepted, a wide spread rejected
    assert agreeing_median([36.0, 36.0, 36.0, 36.1, 40.0], 0.3) == 36.0
    assert agreeing_median([35.0, 36.5, 38.0, 39.5, 41.0], 0.3) is None

    Config.TEMPERATURE_GAIN = 1.0
    Config.TEMPERATURE_OFFSET = 0.0
    sm.mlx = FakeMLX([36.0] * 8 + [40.0])
    assert sm.read_temperature() == 36.0
    sm.mlx = FakeMLX([35.0, 36.5, 38.0, 39.5, 41.0, 42.5, 44.0, 30.0, 33.0])
    assert sm.read_temperature() is None

    # ---- height: agreeing pings accepted, a wide spread rejected
    Config.HEIGHT_OFFSET = 0.0
    Config.HEIGHT_DISTANCE_SCALE = 1.0
    Config.HEIGHT_DISTANCE_OFFSET = 0.0
    Config.SENSOR_MOUNT_HEIGHT_CM = 225.0
    sm._gpio_ready = True
    pings = iter([100.0, 100.2, 100.1, 100.15, 100.05, 100.1, 100.0, 100.2, 100.1])
    sm._ping_cm = lambda: next(pings)
    assert sm.read_height() == 124.9, sm.read_height

    pings = iter([100.0, 105.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0])
    sm._ping_cm = lambda: next(pings)
    assert sm.read_height() is None

    pings = iter([None] * 9)
    sm._ping_cm = lambda: next(pings)
    assert sm.read_height() is None

    # Calibration refuses three disagreeing height reads.
    heights = iter([160.0, 166.0, 161.0])
    sm.read_height = lambda: next(heights)
    assert sm.calibrate_height(170.0) is None

    # ---- fit math
    assert linear_fit([(0, 1), (2, 5)]) == (2.0, 1.0)
    assert linear_fit([(1, 1), (1, 2)]) is None
    assert linear_fit([(1, 2)]) is None
    a, b, c = quadratic_fit([(0, 2), (1, 5), (2, 12)])  # 2 + x + 2x^2
    assert abs(a - 2) < 1e-9 and abs(b - 1) < 1e-9 and abs(c - 2) < 1e-9
    assert quadratic_fit([(1, 2), (1, 3), (1, 4)]) is None

    # ---- multi-point weight fit: slope and zero come from the masses
    sm._hx711 = FakeScale()
    points = [(20.0, 1000 + 20 * 40000), (40.0, 1000 + 40 * 40000),
              (60.0, 1000 + 60 * 40000)]
    fit = sm.calibrate_weight_points(points)
    assert fit and abs(Config.HX711_REFERENCE_UNIT - 40000) < 1e-3
    assert abs(Config.HX711_TARE_COUNTS - 1000) < 1e-3
    assert fit['residual_kg'] < 1e-6

    # A slipping mass makes the three points disagree -> refuse.
    bad = [(20.0, 1000 + 20 * 40000), (40.0, 1000 + 40 * 40000),
           (60.0, 1000 + 61 * 40000)]
    assert sm.calibrate_weight_points(bad) is None

    # ---- two-point height fit (sensor reads 5 % long)
    hfit = sm.calibrate_height_points([(63.0, 60.0), (126.0, 120.0)])
    assert hfit and abs(Config.HEIGHT_DISTANCE_SCALE - 120 / 126) < 1e-4
    assert abs(Config.HEIGHT_DISTANCE_OFFSET) < 1e-3

    # True distances 5 cm apart can measure 4 cm apart before calibration;
    # the fit must still be accepted (separation is checked on true cm).
    hfit = sm.calibrate_height_points([(50.0, 60.0), (54.0, 65.0)])
    assert hfit and abs(Config.HEIGHT_DISTANCE_SCALE - 1.25) < 1e-4
    assert abs(Config.HEIGHT_DISTANCE_OFFSET + 2.5) < 1e-3

    # ---- one-point temperature offset fit
    Config.TEMPERATURE_GAIN = 1.0
    Config.TEMPERATURE_OFFSET = 0.0
    t1fit = sm.calibrate_temperature_points([(36.0, 36.8)])
    assert t1fit and t1fit['points'] == 1 and abs(Config.TEMPERATURE_OFFSET - 0.8) < 1e-6
    assert abs(t1fit['offset'] - 0.8) < 1e-6 and abs(t1fit['gain'] - 1.0) < 1e-6
    # absurd offset is refused
    assert sm.calibrate_temperature_points([(20.0, 45.0)]) is None
    # out of range temperature is refused
    assert sm.calibrate_temperature_points([(15.0, 36.0)]) is None

    # ---- two-point temperature gain + offset
    tfit = sm.calibrate_temperature_points([(35.0, 37.0), (41.0, 43.0)])
    assert tfit and abs(Config.TEMPERATURE_GAIN - 1.0) < 1e-6
    assert abs(Config.TEMPERATURE_OFFSET - 2.0) < 1e-6

    # ---- SpO2 curve: recover a known quadratic from paired points
    real = [(-40.0, 30.0, 95.0)]
    pts = []
    for ratio in (0.5, 0.8, 1.1):
        ref = real[0][0] * ratio ** 2 + real[0][1] * ratio + real[0][2]
        pts.append((ratio, round(ref, 2)))
    sfit = sm.fit_spo2_curve(pts)
    assert sfit and abs(Config.SPO2_CAL_A + 40.0) < 0.1
    assert abs(spo2_from_ratio(0.8) - (real[0][0] * 0.64
                                       + real[0][1] * 0.8 + real[0][2])) < 0.05

    # ---- restoring a saved fit writes the same knobs back
    sm._hx711 = FakeScale()
    assert sm.restore_calibration('Weight', 'linear_fit',
                                  {'slope': 12345.0, 'offset': 500.0}) is not None
    assert Config.HX711_REFERENCE_UNIT == 12345.0
    assert Config.HX711_TARE_COUNTS == 500.0
    assert Config.WEIGHT_CALIBRATION == 1.0
    assert sm.restore_calibration('Height', 'distance_fit',
                                  {'scale': 0.99, 'offset': 1.2}) is not None
    assert Config.HEIGHT_DISTANCE_SCALE == 0.99
    assert sm.restore_calibration('Height', 'height_offset',
                                  {'offset': 3.5}) is not None
    assert Config.HEIGHT_OFFSET == 3.5
    assert sm.restore_calibration('Height', 'height_offset', {'offset': 999}) is None
    assert sm.restore_calibration('Temperature', 'gain_offset',
                                  {'gain': 1.02, 'offset': -0.3}) is not None
    assert Config.TEMPERATURE_GAIN == 1.02
    assert sm.restore_calibration('Temperature', 'temp_offset',
                                  {'offset': 0.75}) is not None
    assert Config.TEMPERATURE_OFFSET == 0.75
    assert sm.restore_calibration('Temperature', 'temp_offset',
                                  {'offset': 99.0}) is None
    assert sm.restore_calibration('SpO2', 'quadratic_fit',
                                  {'a': -40, 'b': 30, 'c': 95}) is not None
    assert Config.SPO2_CAL_A == -40.0
    assert sm.restore_calibration('Weight', 'nonsense', {}) is None
    assert sm.restore_calibration('Weight', 'linear_fit', {'slope': 0}) is None

    # ---- sensor check probes the device now, not a cached connection
    class LivePulse:
        def part_id(self):
            return 0x15

    class DeadPulse:
        def part_id(self):
            raise OSError('unplugged')

    sm._max30102 = LivePulse()
    assert sm._check_pulse()[1] is True
    sm._max30102 = DeadPulse()
    assert sm._check_pulse()[1] is False

    class LiveMLX:
        ambient_temperature = 25.0
        object_temperature = 36.5

    class DeadMLX:
        @property
        def ambient_temperature(self):
            raise OSError('unplugged')

    sm.mlx = LiveMLX()
    assert sm._check_temperature()[1] is True
    sm.mlx = DeadMLX()
    assert sm._check_temperature()[1] is False

    sm._hx711 = FakeScale()
    sm._hx711.reference_unit = 40000.0
    sm._hx711.raw = 0  # load cells unplugged: ADC sits at zero
    assert sm._check_weight()[1] is False
    sm._hx711.raw = -1  # dead bridge on this Pi: no counts to weigh
    assert sm._check_weight()[1] is False
    sm._hx711.raw = 1000.0 + 70.0 * 40000.0
    assert sm._check_weight()[1] is True

    # ---- validation stats
    st = validation_stats([0.1, -0.2, 0.4], 0.2)
    assert st['n'] == 3 and abs(st['bias'] - 0.1) < 1e-9
    assert st['max'] == 0.4 and abs(st['pass_rate'] - 2 / 3) < 1e-3
    assert validation_stats([], 0.2)['n'] == 0

    # ---- pulse LED current: applied at once and persisted
    class FakePulse:
        def __init__(self):
            self.value = None

        def set_led_current(self, value):
            self.value = int(value)
            return self.value

    sm._max30102 = FakePulse()
    Config.MAX30102_LED_CURRENT = 36
    assert sm.set_pulse_led_current(63) == 63
    assert Config.MAX30102_LED_CURRENT == 63
    assert dotenv_values(tmp.name)['MAX30102_LED_CURRENT'] == '63'
finally:
    os.remove(tmp.name)

print('test_stability OK')
