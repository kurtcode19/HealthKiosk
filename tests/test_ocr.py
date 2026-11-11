"""OCR pipeline self-check: a synthetic tilted + glared LCD frame must read
back exactly (systolic, diastolic, pulse) = (128, 84, 72).

Run: python tests/test_ocr.py
"""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from digit_cnn import render_digit  # noqa: E402
from ocr_processor import OCRProcessor, frame_quality  # noqa: E402
from config import Config  # noqa: E402
import pytesseract  # noqa: E402


def make_frame(numbers, seed=7):
    rng = np.random.default_rng(seed)
    frame = np.zeros((220, 260, 3), np.uint8)
    for i, num in enumerate(numbers):
        y0 = 8 + i * 66
        x = 30
        for ch in str(num):
            seg = (render_digit(ch, rng) * 255).astype(np.uint8)
            seg = cv2.cvtColor(seg, cv2.COLOR_GRAY2BGR)
            frame[y0:y0 + 32, x:x + 20] = np.maximum(frame[y0:y0 + 32, x:x + 20], seg)
            x += 26
    frame = cv2.GaussianBlur(frame, (0, 0), 0.8)
    m = cv2.getRotationMatrix2D((130, 110), 3.0, 1.0)  # small tilt -> skew fix
    frame = cv2.warpAffine(frame, m, (260, 220), borderMode=cv2.BORDER_REPLICATE)
    cv2.circle(frame, (232, 62), 32, (255, 255, 255), -1)  # glare spot -> inpainting
    return frame


if __name__ == '__main__':
    frame = make_frame((128, 84, 72))
    proc = OCRProcessor()
    values = proc.extract_bp_values(frame)
    print('readback:', values)
    assert values == {'systolic': 128, 'diastolic': 84, 'pulse': 72}, values

    # A confidence bar above every score makes the row missing, never a guess.
    threshold = Config.OCR_CONFIDENCE_THRESHOLD
    Config.OCR_CONFIDENCE_THRESHOLD = 101
    try:
        value, conf = proc._ocr_row(frame[8:40, 30:110], 90, 240)
        assert (value, conf) == (None, 0.0), (value, conf)
        assert proc.extract_bp_values(frame) == {'systolic': None,
                                                 'diastolic': None,
                                                 'pulse': None}
    finally:
        Config.OCR_CONFIDENCE_THRESHOLD = threshold

    # Missing DIA row: pitch inference must keep PULSE on the third key,
    # not zip the two detected rows onto SYS/DIA.
    def fake_rows(*args, **kwargs):
        return {'top': [10, 140], 'left': [30, 30], 'width': [80, 50],
                'height': [32, 32], 'text': ['128', '72'],
                'conf': ['90', '90']}

    real_rows = pytesseract.image_to_data
    pytesseract.image_to_data = fake_rows
    try:
        values, _ = proc.detect_rows(frame)
    finally:
        pytesseract.image_to_data = real_rows
    assert values == {'systolic': 128, 'diastolic': None, 'pulse': 72}, values

    # pitch inference: a doubled gap must map rows to SYS / PULSE (DIA skipped)
    assign, pitch = proc._assign_keys([(10, 10, 50, 25), (10, 140, 50, 25)])
    assert list(assign) == ['systolic', 'pulse'], assign
    assign, pitch = proc._assign_keys([(10, 10, 50, 25), (10, 75, 50, 25), (10, 140, 50, 25)])
    assert list(assign) == ['systolic', 'diastolic', 'pulse'], assign

    # above/below band scan: hide the diastolic row from the anchor pass,
    # _fill_missing must recover it by scanning between SYS and PULSE
    values = {'systolic': None, 'diastolic': None, 'pulse': None}
    conf = {k: 0.0 for k in values}
    assign = {'systolic': (30, 8, 78, 32), 'pulse': (30, 140, 44, 32)}
    proc._fill_missing(frame, dict(assign), 66.0, values, conf)
    print('band scan (DIA between):', values)
    assert values['diastolic'] == 84, values
    assert values['systolic'] is None and values['pulse'] is None, values

    # regression: 2-box anchor (SYS + DIA only) - the band scan must go
    # DOWNWARD past the reference row, not back up into the SYS row
    values = {'systolic': None, 'diastolic': None, 'pulse': None}
    conf = {k: 0.0 for k in values}
    assign = {'systolic': (30, 8, 78, 32), 'diastolic': (30, 74, 78, 32)}
    proc._fill_missing(frame, dict(assign), 66.0, values, conf)
    print('band scan (PULSE below):', values)
    assert values['pulse'] == 72, values
    assert values['systolic'] is None and values['diastolic'] is None, values

    # cross-frame hint path: re-reading with the previous boxes stays fast
    values2, conf2, boxes2 = proc._focused(frame)
    print('hint-free deep read:', values2)
    assert values2 == {'systolic': 128, 'diastolic': 84, 'pulse': 72}, values2
    # diagnostics test: frame_quality and diagnose
    q = frame_quality(frame)
    assert q['width'] == 260 and q['height'] == 220
    assert q['sharpness'] > 0 and q['brightness'] > 0 and q['contrast'] > 0
    assert q['sharpness'] > frame_quality(cv2.GaussianBlur(
        frame, (0, 0), 6))['sharpness'], 'blur must lower sharpness'

    diag = proc.diagnose(frame)
    assert diag['values'] == {'systolic': 128, 'diastolic': 84, 'pulse': 72}
    assert diag['verdict'] == 'ready', diag['verdict']
    assert len(diag['rows']) == 3
    assert all(r['reason'] == 'ok' for r in diag['rows'])
    assert all(r['confidence'] > 0 for r in diag['rows'])
    assert diag['quality']['width'] == 260 and diag['ocr_ms'] > 0

    # A confidence bar above every score names the problem, not a blank.
    Config.OCR_CONFIDENCE_THRESHOLD = 101
    try:
        low = proc.diagnose(frame)
    finally:
        Config.OCR_CONFIDENCE_THRESHOLD = threshold
    assert low['verdict'] == 'low confidence', low['verdict']
    assert all(r['reason'] == 'low confidence' for r in low['rows']), low['rows']

    # An empty scene must say "no row", not blame confidence.
    empty = proc.diagnose(np.zeros((220, 260, 3), np.uint8))
    assert empty['verdict'] == 'no row', empty['verdict']
    assert all(r['reason'] == 'no row' for r in empty['rows']), empty['rows']

    print('test_ocr OK')
