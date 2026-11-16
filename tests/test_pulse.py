"""MAX30102 math: synthetic pulse/SpO2, and no reading from a dead signal."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'

from sensor_manager import (MAX30102_RATE_HZ, pulse_quality, pulse_spo2,
                            pulse_metrics, spo2_from_ratio)  # noqa: E402

RATE = MAX30102_RATE_HZ
SECONDS = 6
N = RATE * SECONDS


def wave(bpm, ir_dc, ir_ac, red_dc, red_ac):
    """Clean PPG: same beat in both LEDs, red AC/DC weaker than IR."""
    hz = bpm / 60.0
    red, ir = [], []
    for i in range(N):
        beat = math.sin(2 * math.pi * hz * i / RATE)
        ir.append(int(ir_dc + ir_ac * beat))
        red.append(int(red_dc + red_ac * beat))
    return red, ir


# 72 bpm, plausible finger levels: pulse lands on the beat, SpO2 in range.
red, ir = wave(72, ir_dc=100_000, ir_ac=3_000, red_dc=90_000, red_ac=1_500)
pulse, spo2, reason = pulse_quality(red, ir)
assert 70 <= pulse <= 74, pulse
assert 90 <= spo2 <= 100, spo2
assert reason is None, reason
assert pulse_spo2(red, ir) == (pulse, spo2)

# No finger: above the DC floor but no pulsatile signal -> no invented reading.
red, ir = wave(72, ir_dc=30_000, ir_ac=0, red_dc=30_000, red_ac=0)
assert pulse_spo2(red, ir) == (None, None)
assert pulse_quality(red, ir)[2] == 'weak signal'

# Saturated ADC: LED current too high -> say so instead of a wrong SpO2.
red, ir = wave(72, ir_dc=261_000, ir_ac=500, red_dc=260_500, red_ac=250)
assert pulse_quality(red, ir)[2] == 'saturated'

# Perfusion too low even though the DC level says a finger is present.
red, ir = wave(72, ir_dc=100_000, ir_ac=20, red_dc=90_000, red_ac=10)
assert pulse_quality(red, ir)[2] == 'weak signal'

# Below the DC threshold (sensor uncovered / unplugged) -> no reading.
red, ir = wave(72, ir_dc=7_000, ir_ac=300, red_dc=6_500, red_ac=150)
assert pulse_spo2(red, ir) == (None, None)
assert pulse_quality(red, ir)[2] == 'no finger'

# Too short to see four beats -> no reading, not a guess.
assert pulse_spo2(red[:RATE * 2], ir[:RATE * 2]) == (None, None)

# The raw ratio and perfusion are reported even when they are useful for
# calibration; SpO2 follows the configured curve.
red, ir = wave(72, ir_dc=100_000, ir_ac=3_000, red_dc=90_000, red_ac=1_500)
m = pulse_metrics(red, ir)
assert m['reason'] is None and m['ratio'] and m['perfusion'] > 0.1
assert m['spo2'] == round(spo2_from_ratio(m['ratio']))
assert pulse_metrics(red[:RATE * 2], ir[:RATE * 2])['ratio'] is None

# Sanity check: 75 bpm wave with a pronounced secondary dicrotic bump (2nd harmonic)
# must stabilize around 75 bpm instead of double-counting as 150 bpm.
hz_75 = 75.0 / 60.0
red_dic, ir_dic = [], []
for i in range(N):
    t = i / RATE
    # Fundamental beat + strong 2nd harmonic dicrotic wave
    beat = math.sin(2 * math.pi * hz_75 * t) + 0.55 * math.sin(4 * math.pi * hz_75 * t - 0.6)
    ir_dic.append(int(100_000 + 3_000 * beat))
    red_dic.append(int(90_000 + 1_500 * beat))
p_dic, s_dic, r_dic = pulse_quality(red_dic, ir_dic)
assert r_dic is None and 72 <= p_dic <= 78, f"Expected ~75 bpm, got {p_dic} ({r_dic})"

# Sanity check: excessive pulse >= 150 bpm (e.g. 155 bpm tremor/noise) is rejected.
red_hi, ir_hi = wave(155, ir_dc=100_000, ir_ac=3_000, red_dc=90_000, red_ac=1_500)
p_hi, s_hi, r_hi = pulse_quality(red_hi, ir_hi)
assert p_hi is None and r_hi == 'high pulse', f"Expected high pulse rejection, got {p_hi} ({r_hi})"

print('test_pulse OK')
