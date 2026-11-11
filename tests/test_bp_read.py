"""BP webcam read loop: relay order, stale-display guard, cheap poll + deep
confirmation, and no fallback to an unconfirmed cheap pair.

No camera and no OCR are used; frames, the cheap poll and the deep read are
all stubbed.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

import ocr_processor  # noqa: E402
from config import Config  # noqa: E402
from ocr_processor import OCRProcessor, KEYS  # noqa: E402

NONE_READ = {k: None for k in KEYS}
FRAME = np.zeros((8, 8, 3), np.uint8)
OLD = {'systolic': 128, 'diastolic': 84, 'pulse': 72}
NEW = {'systolic': 126, 'diastolic': 82, 'pulse': 70}
OTHER = {'systolic': 150, 'diastolic': 95, 'pulse': 60}

# Short timings so the test runs in seconds.
BP_START_DELAY, BP_TIMEOUT = Config.BP_START_DELAY, Config.BP_TIMEOUT
POLL = ocr_processor.POLL_SECONDS
SIMULATE = Config.SIMULATE_SENSORS
Config.BP_START_DELAY, Config.BP_TIMEOUT, Config.SIMULATE_SENSORS = 0, 3, False
ocr_processor.POLL_SECONDS = 0.01


def make_proc(rows, deep):
    """rows = cheap poll results, deep = deep-read results (2 per confirm)."""
    proc = OCRProcessor()
    proc.simulate = False          # pretend the webcam opened
    proc.capture_image = lambda: FRAME
    rows, deep = list(rows), list(deep)

    def detect_rows(image):
        return (rows.pop(0) if rows else NONE_READ), []

    def focused(image, hint_boxes=None):
        return (deep.pop(0) if deep else NONE_READ), {k: 1.0 for k in KEYS}, []

    proc.detect_rows = detect_rows
    proc._focused = focused
    return proc


try:
    # ---- relay fires once, stale value ignored, stable new value returned
    events = []
    proc = make_proc([OLD, NONE_READ, NEW, NEW, NEW, NEW], [NEW, NEW])
    proc.capture_image = lambda: events.append('capture') or FRAME
    out = proc.read_bp(start=lambda: events.append('relay') or True)
    assert events[:2] == ['relay', 'capture'], events
    assert out == NEW, out
    assert proc.last_frame is not None, 'the confirming frame must be kept'

    # ---- deep reads that never agree never fall back to the cheap pair
    proc = make_proc([OLD, NONE_READ] + [NEW] * 8, [OTHER] * 6)
    out = proc.read_bp(start=lambda: True)
    assert out == NONE_READ, out

    # ---- a deep read that finds nothing is never accepted as a reading
    proc = make_proc([OLD, NONE_READ] + [NEW] * 8, [NONE_READ] * 12)
    out = proc.read_bp(start=lambda: True)
    assert out == NONE_READ, out  # no confirmed deep read, no reading

    # ---- relay never actually started the monitor: old value must not be saved
    Config.BP_TIMEOUT = 1
    proc = make_proc([OLD] * 10, [OLD] * 10)
    out = proc.read_bp(start=lambda: True)
    assert out == NONE_READ, out

    # ---- relay not configured: fail at once instead of polling a dead screen
    Config.BP_TIMEOUT = 30
    proc = make_proc([], [])
    captures = []
    proc.capture_image = lambda: captures.append(1) or FRAME
    out = proc.read_bp(start=lambda: False)
    assert out == NONE_READ, out
    assert captures == [], 'polled the display without pressing Start'

    # ---- every captured frame reaches on_frame for the live preview
    seen = []
    proc = make_proc([OLD, NONE_READ, NEW, NEW, NEW, NEW], [NEW, NEW])
    proc.capture_image = lambda: FRAME
    out = proc.read_bp(start=lambda: True, on_frame=seen.append)
    assert out == NEW, out
    assert seen and all(f is FRAME for f in seen), len(seen)

    # ---- hardware mode, no webcam: no fake BP, relay not fired
    proc = OCRProcessor()
    proc.simulate = True
    called = []
    out = proc.read_bp(start=lambda: called.append(1))
    assert out == NONE_READ, out
    assert called == [], 'relay fired without a camera'

    # ---- simulation mode: fixed values, relay not fired
    Config.SIMULATE_SENSORS = True
    called = []
    out = OCRProcessor().read_bp(start=lambda: called.append(1))
    assert out == {'systolic': 120, 'diastolic': 80, 'pulse': 72}, out
    assert called == [], 'relay fired in simulation mode'
finally:
    Config.BP_START_DELAY, Config.BP_TIMEOUT = BP_START_DELAY, BP_TIMEOUT
    Config.SIMULATE_SENSORS = SIMULATE
    ocr_processor.POLL_SECONDS = POLL

print('test_bp_read OK')
