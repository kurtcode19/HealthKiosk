"""Missing readings must render as text, not crash or print 'None'."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from health_classifier import assess_health, format_bp, format_value

assert format_value(None, "cm") == "No reading"
assert format_value(0, "cm") == "No reading"
assert format_value(0.0, "kg") == "No reading"
assert format_value(36.6, "\u00b0C") == "36.6 \u00b0C"
assert format_value(72, "bpm", 0) == "72 bpm"
assert format_bp(None, None) == "No reading"
assert format_bp(120, None) == "No reading"
assert format_bp(120, 80) == "120/80"

# A failed height read leaves bmi=None; this used to raise on the results screen.
empty = {'height': 0.0, 'weight': 0.0, 'bmi': None, 'temperature': None,
         'pulse_rate': None, 'spo2': None, 'systolic_bp': None, 'diastolic_bp': None}
assessment = assess_health(empty)
assert assessment['status'] == "No readings", assessment
assert assessment['abnormal_findings'] == 0
assert not assessment['concerns']

partial = {'bmi': None, 'systolic_bp': None, 'diastolic_bp': None,
           'temperature': 36.6, 'pulse_rate': 72, 'spo2': 98}
assert assess_health(partial)['status'] == "Good"

print("test_results_format: ok")
