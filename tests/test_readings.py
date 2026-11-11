"""Sensor sanity gate: what counts as a believable human reading."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import bad_readings

assert bad_readings({'weight': 63.4, 'height': 170.0}) == []
assert bad_readings({'temperature': 36.6, 'pulse_rate': 72, 'spo2': 98}) == []
assert bad_readings({'systolic_bp': 128, 'diastolic_bp': 84}) == []

# A failed sensor read (0.0 / None) is not a reading.
assert bad_readings({'height': 0.0}) == ['height']
assert bad_readings({'weight': 0}) == ['weight']
assert bad_readings({'temperature': None}) == []

# Impossible for a person: glare misreads, nobody on the scale.
assert bad_readings({'weight': 999.0}) == ['weight']
assert bad_readings({'height': 40.0}) == ['height']
assert bad_readings({'temperature': 82.0}) == ['temperature']
assert bad_readings({'pulse_rate': 400}) == ['pulse_rate']
assert bad_readings({'spo2': 12}) == ['spo2']

# Diastolic above systolic is a swapped/garbled OCR pair.
assert set(bad_readings({'systolic_bp': 80, 'diastolic_bp': 120})) == {
    'systolic_bp', 'diastolic_bp'}

# Keys that are not part of the measurement table are left alone.
assert bad_readings({'bmi': 999}) == []

print('test_readings: ok')
