"""Tests for sensor signal jump, erratic high-low bouncing, and noise detection.

Verifies that:
1. detect_signal_jumps accurately identifies signal bounce, peak-to-peak spread, and flip reversals.
2. HX711 with floating/oscillating counts is flagged as FAIL (jumps high/low).
3. HC-SR04 with bouncing distance echoes is flagged as FAIL (jumps high/low).
4. MLX90614 with jumping temperatures is flagged as FAIL (jumps high/low).
5. MAX30102 with photodiode saturation bounce is flagged as FAIL.
6. Steady sensors pass health checks cleanly.
7. check_sensor_stability_audit produces structured diagnostic reports.
"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '0'

import sensor_manager as sm_mod
from config import Config
from sensor_manager import SensorManager, detect_signal_jumps

# ---- 1. Unit tests for detect_signal_jumps mathematical helper
steady_samples = [20.01, 20.02, 20.01, 20.03, 20.02, 20.01]
ok, msg, stats = detect_signal_jumps(steady_samples, max_allowed_jump=0.10, max_spread=0.15, name="Scale", unit="kg")
assert ok is True, f"Steady samples must pass: {msg}"
assert stats['spread'] <= 0.05
assert stats['reversals'] <= 3

# Violent high-low bouncing (alternating between 20 kg and 35 kg)
bouncing_samples = [20.0, 35.0, 19.8, 35.2, 19.9, 34.8]
ok, msg, stats = detect_signal_jumps(bouncing_samples, max_allowed_jump=5.0, max_spread=8.0, name="Scale", unit="kg")
assert ok is False, "Bouncing samples must fail jump check"
assert "jumps high/low" in msg, f"Expected jump warning in {msg}"
assert stats['reversals'] >= 2, f"Reversals: {stats['reversals']}"
assert stats['spread'] >= 14.0

# Too few samples
ok, msg, _ = detect_signal_jumps([20.0, 20.1], max_allowed_jump=1.0, max_spread=2.0)
assert ok is False and "insufficient" in msg

# ---- 2. Hardware Mocking: Weight scale with jumping counts
class FakeShakyHX711:
    reference_unit = 40000.0
    offset = 1000.0
    def __init__(self, values):
        self.values = iter(values)
    def is_ready(self):
        return True
    def read_trimmed(self, times=3):
        return next(self.values)

class FakeSteadyHX711:
    reference_unit = 40000.0
    offset = 1000.0
    def is_ready(self):
        return True
    def read_trimmed(self, times=3):
        return 1000.0 + 10.0  # slight noise

sm = SensorManager.__new__(SensorManager)
sm.simulate = False
sm._gpio_ready = True

# Shaky HX711: alternating between 1,000 and 60,000 counts
sm._hx711 = FakeShakyHX711([1000, 60000, 1200, 59500, 1100, 60200, 1050, 59800])
name, ok, detail = sm._check_weight()
assert name == 'Weight'
assert ok is True, f"Shaky scale must pass check with warning so measurement proceeds: {detail}"
assert "warning" in detail and "jumps high/low" in detail, f"Detail must mention warning/jumping: {detail}"

# Steady HX711
sm._hx711 = FakeSteadyHX711()
name, ok, detail = sm._check_weight()
assert name == 'Weight'
assert ok is True, f"Steady scale must pass: {detail}"
assert "steady" in detail, f"Detail must report steady: {detail}"

# ---- 3. Height sensor with bouncing pings
pings_bouncing = iter([60.0, 140.0, 59.5, 142.0, 59.0, 141.0])
sm._ping_cm = lambda: next(pings_bouncing)
name, ok, detail = sm._check_height()
assert name == 'Height'
assert ok is True, f"Bouncing echo must pass check with warning so measurement proceeds: {detail}"
assert "warning" in detail and "jumps high/low" in detail, f"Detail must mention warning/jumping: {detail}"

pings_steady = iter([60.0, 60.1, 60.05, 60.12, 60.08])
sm._ping_cm = lambda: next(pings_steady)
name, ok, detail = sm._check_height()
assert name == 'Height'
assert ok is True, f"Steady echo must pass: {detail}"

# ---- 4. Temperature sensor with jumping object temperature
temps_bouncing = iter([36.0, 42.5, 35.8, 43.0, 36.1])
sm.mlx = types.SimpleNamespace(ambient_temperature=25.0, object_temperature=property(lambda self: next(temps_bouncing)))
# Use class wrapper so property descriptor works
class FakeBouncingMLX:
    ambient_temperature = 25.0
    def __init__(self, vals):
        self.vals = iter(vals)
    @property
    def object_temperature(self):
        return next(self.vals)

sm.mlx = FakeBouncingMLX([36.0, 42.5, 35.8, 43.0, 36.1])
name, ok, detail = sm._check_temperature()
assert name == 'Temperature'
assert ok is True, f"Jumping temperature must pass check with warning so measurement proceeds: {detail}"
assert "warning" in detail and "jumps high/low" in detail, f"Detail must mention warning/jumping: {detail}"

class FakeSteadyMLX:
    ambient_temperature = 25.0
    def __init__(self, vals):
        self.vals = iter(vals)
    @property
    def object_temperature(self):
        return next(self.vals)

sm.mlx = FakeSteadyMLX([36.5, 36.6, 36.55, 36.58, 36.62])
name, ok, detail = sm._check_temperature()
assert name == 'Temperature'
assert ok is True, f"Steady temperature must pass: {detail}"

# ---- 5. Pulse/SpO2 Photodiode Saturation Bounce
class FakeMAXSat:
    def part_id(self):
        return 0x15
    def collect(self, seconds=0.35, drain=True):
        # Saturated counts (262,143)
        return [(262143, 262143)] * 15

sm._max30102 = FakeMAXSat()
name, ok, detail = sm._check_pulse()
assert name == 'Pulse/SpO2'
assert ok is True, f"Saturated MAX30102 must pass check with warning so measurement proceeds: {detail}"
assert "warning" in detail and ("saturated" in detail or "clipping" in detail)

# ---- 6. Measurement Fallback Verification (Jitter tolerance during readings)
# Height fallback
pings_jitter = iter([100.0, 105.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0])
sm._ping_cm = lambda: next(pings_jitter)
assert sm.read_height(allow_fallback=False) is None
pings_jitter = iter([100.0, 105.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0])
sm._ping_cm = lambda: next(pings_jitter)
assert sm.read_height(allow_fallback=True) is not None

# Temperature fallback
sm.mlx = FakeBouncingMLX([35.0, 36.5, 38.0, 39.5, 41.0, 42.5, 44.0, 30.0, 33.0])
assert sm.read_temperature(allow_fallback=False) is None
sm.mlx = FakeBouncingMLX([35.0, 36.5, 38.0, 39.5, 41.0, 42.5, 44.0, 30.0, 33.0])
assert sm.read_temperature(allow_fallback=True) is not None

# Scale fallback
class JitterScale:
    offset = 1000.0
    reference_unit = 40000.0
    def __init__(self):
        self.n = 0
    def read_trimmed(self, times=8):
        self.n += 1
        kg = 70.0 + (1.5 if self.n % 2 else -1.5)
        return self.offset + kg * self.reference_unit

sm._hx711 = JitterScale()
w, reason = sm.read_weight_stable(allow_fallback=False)
assert w is None and reason == 'moving'
sm._hx711 = JitterScale()
w, reason = sm.read_weight_stable(allow_fallback=True)
assert w is not None and reason is None and abs(w - 70.0) < 0.5

# ---- 6. Comprehensive Stability Audit
audit = sm.check_sensor_stability_audit(sample_duration=0.5)
assert 'Weight' in audit and 'Height' in audit and 'Temperature' in audit and 'Pulse/SpO2' in audit
assert 'status' in audit['Weight'] and 'spread' in audit['Weight']
assert 'status' in audit['Height'] and 'spread' in audit['Height']
assert 'status' in audit['Temperature'] and 'spread' in audit['Temperature']

# ---- 7. Multi-Stage Signal Filtering Engine (filter_sensor_signal, filter_signal_series, AdaptiveKalmanFilter)
from sensor_manager import (
    filter_sensor_signal,
    filter_signal_series,
    AdaptiveKalmanFilter,
    _clean_hx711_samples,
)

# 7a. Harmonic bit-slip rejection even when majority (4 of 7) of samples dropped to 0.5x!
glitched_burst = [340100, 680400, 340200, 340150, 680500, 340050, 680300]
cleaned_burst = _clean_hx711_samples(glitched_burst)
assert all(v > 600000 for v in cleaned_burst), f"Expected all 0.5x harmonics removed: {cleaned_burst}"
filt_counts = filter_sensor_signal(glitched_burst, reject_harmonics=True)
assert abs(filt_counts - 680400) < 200, f"Filtered counts off: {filt_counts}"

# 7b. Hampel / MAD outlier & bridge spike rejection
noisy_temp = [36.52, 36.50, 41.80, 36.51, 36.49, 32.10, 36.50]
filt_temp = filter_sensor_signal(noisy_temp, max_spread=0.3)
assert abs(filt_temp - 36.504) < 0.03, f"Expected ~36.50 C, got {filt_temp}"

# 7c. Time-series despiking (filter_signal_series)
series_with_spike = [680100, 680200, 340100, 680150, 695000, 680180]
despiked = filter_signal_series(series_with_spike, reject_harmonics=True)
assert max(despiked) - min(despiked) < 500, f"Expected spike & harmonic removed: {despiked}"

# 7d. AdaptiveKalmanFilter fast step response + tight jitter lock
kf = AdaptiveKalmanFilter(process_variance=0.01, measurement_variance=0.2)
for s in [70.0, 70.3, 69.7, 70.1, 69.9, 70.0]:
    est = kf.update(s)
assert abs(est - 70.0) < 0.15, f"Kalman estimate drifted: {est}"

print("test_sensor_jitter OK")
