"""The BP step card must still fit the panel while the live preview is shown."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'

if not os.environ.get('DISPLAY'):
    print('test_preview_fit SKIP (no DISPLAY)')
    sys.exit(0)

import numpy as np  # noqa: E402

from main import KioskApp  # noqa: E402

if __name__ == '__main__':
    app = KioskApp()
    app.show_measurement_screen()
    step = app._measure_steps()[4]        # blood pressure: the tallest card
    app._show_step_card(5, 5, step)
    app.update()
    before = app.main_frame.winfo_reqheight()
    app._measuring = True   # the poll loop only runs mid-measurement
    app._bp_preview_frame(np.zeros((480, 640, 3), np.uint8))
    app._poll_measurements()
    app._measuring = False
    app.update()
    after = app.main_frame.winfo_reqheight()
    have = app.main_frame.winfo_height()
    print(f'card without preview {before}, with preview {after}, '
          f'panel {have}, slack {have - after}')
    assert after <= have, 'the preview must not overflow the panel'
    app.destroy()
    print('test_preview_fit OK')
