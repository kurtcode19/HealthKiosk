"""BP / OCR diagnostics screen: Adjust never runs OCR, Read/Capture do, and
the repeat test reports what it saw.

Runs on the kiosk display (needs one); the camera and OCR are stubbed.
Run: python tests/test_camera_modes.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'

if not os.environ.get('DISPLAY'):
    print('test_camera_modes SKIP (no DISPLAY, headless environment)')
    sys.exit(0)

import numpy as np  # noqa: E402

from main import KioskApp  # noqa: E402

diag_calls = []


def pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        time.sleep(0.02)


def fake_diag(image, hint_boxes=None):
    diag_calls.append(1)
    rows = [{'key': 'systolic', 'value': 126, 'confidence': 90.0, 'reason': 'ok'},
            {'key': 'diastolic', 'value': 82, 'confidence': 88.0, 'reason': 'ok'},
            {'key': 'pulse', 'value': 70, 'confidence': 85.0, 'reason': 'ok'}]
    return {'values': {'systolic': 126, 'diastolic': 82, 'pulse': 70},
            'rows': rows,
            'boxes': [(1, 1, 10, 10), (1, 20, 10, 10), (1, 40, 10, 10)],
            'quality': {'width': 640, 'height': 480, 'sharpness': 150.0,
                        'brightness': 120.0, 'contrast': 40.0},
            'ocr_ms': 210.0, 'verdict': 'ready'}


if __name__ == '__main__':
    app = KioskApp()
    app.sensor_manager.simulate = False          # pretend the camera is there
    app.ocr_processor.reopen = lambda: None
    app.ocr_processor.capture_image = lambda: np.zeros((480, 640, 3), np.uint8)
    app.ocr_processor.diagnose = fake_diag

    app.show_camera_check_screen()
    pump(app, 1.0)
    assert not diag_calls, 'Adjust mode must not run OCR'
    assert app._cam_status.cget('text') == 'Video only - fastest for aiming', \
        app._cam_status.cget('text')
    assert app._cam_image_label.cget('image'), 'Adjust mode must show video'
    assert 'tap Read' in app._cam_diag_text.cget('text'), \
        app._cam_diag_text.cget('text')

    app._set_cam_mode(True)
    pump(app, 2.0)
    assert diag_calls, 'Read mode must run OCR'
    panel = app._cam_diag_text.cget('text')
    assert 'SYS 126' in panel and 'conf' in panel and 'ready' in panel, panel
    assert app._cam_status.cget('text') != 'Video only - fastest for aiming'

    # Capture: one deep read, and the still is held on screen.
    app._take_shot()
    pump(app, 2.0)
    assert app._cam_status.cget('text').startswith('Read 126 / 82'), \
        app._cam_status.cget('text')
    assert app._cam_hold.is_set(), 'a captured still must stay up'

    # Repeat x5: five deep reads, one identical triple, spread reported.
    diag_calls.clear()
    app._repeat_reads()
    pump(app, 3.0)
    assert len(diag_calls) == 5, diag_calls
    summary = app._cam_repeat_text.cget('text')
    assert summary.startswith('Repeat: 5/5 complete, 5/5 identical'), summary
    assert 'SYS 126-126' in summary, summary

    app._set_cam_mode(False)
    pump(app, 0.5)
    assert not app._cam_hold.is_set(), 'Adjust must resume the live view'

    app.show_calibration_screen()  # leaving must stop the preview thread
    assert app._cam_stop is None
    app.destroy()
    print('camera modes OK')
