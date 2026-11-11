"""The BP "looks right" gate: worker waits, tap decides, retake refuses.

Runs on the kiosk display; the camera is not used.
Run: python tests/test_confirm_gate.py
"""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'

if not os.environ.get('DISPLAY'):
    print('test_confirm_gate SKIP (no DISPLAY, headless environment)')
    sys.exit(0)

import numpy as np  # noqa: E402

from main import KioskApp  # noqa: E402

STEP = {'keys': ('systolic_bp', 'diastolic_bp'),
        'show': lambda g: '126/82 mmHg'}


def pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        time.sleep(0.02)


def ask(app, answer):
    """Run the worker-side wait in a thread, tap `answer`, return the verdict."""
    out = {}
    worker = threading.Thread(
        target=lambda: out.setdefault('ok', app._confirm_reading(STEP, {})),
        daemon=True)
    worker.start()
    pump(app, 1.0)
    assert app._confirm_dialog is not None, 'the photo dialog must open'
    app._answer_confirm(answer)
    worker.join(2)
    assert not worker.is_alive(), 'the worker must wake on the tap'
    assert app._confirm_dialog is None, 'the dialog must close on the tap'
    pump(app, 0.3)
    return out['ok']


if __name__ == '__main__':
    app = KioskApp()
    app.ocr_processor.last_frame = np.zeros((480, 640, 3), np.uint8)
    app.show_measurement_screen()
    app._measuring = True          # the poll loop only runs mid-measurement
    app._poll_measurements()
    assert ask(app, True) is True, 'accept must release the reading'
    assert ask(app, False) is False, 'retake must not accept the reading'
    app._measuring = False
    app.destroy()
    print('test_confirm_gate OK')
