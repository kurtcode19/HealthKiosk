"""Camera alignment verdict and repeat-read summary.

Only three detected rows count as aligned; the repeat test must count complete
reads and the spread of each field. No camera or OCR is used.

Run: python tests/test_camera_check.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import camera_hint, repeat_summary  # noqa: E402


if __name__ == '__main__':
    text, ok = camera_hint(3)
    assert ok and text.startswith('3 of 3'), (text, ok)
    for rows in (0, 1, 2):
        text, ok = camera_hint(rows)
        assert not ok and text.startswith(f'{rows} of 3'), (rows, text)

    # Repeatability: 2 of 3 reads complete, both identical.
    summary = repeat_summary([
        {'systolic': 126, 'diastolic': 82, 'pulse': 70},
        {'systolic': 126, 'diastolic': 82, 'pulse': 70},
        {'systolic': None, 'diastolic': 82, 'pulse': 70},
    ])
    assert summary['n'] == 3 and summary['complete'] == 2, summary
    assert summary['stable'] == 2, summary
    assert summary['spans']['systolic'] == (126, 126), summary
    assert summary['spans']['pulse'] == (70, 70), summary

    # A drifting scene: complete but never identical -> stable 1, real spread.
    summary = repeat_summary([
        {'systolic': 126, 'diastolic': 82, 'pulse': 70},
        {'systolic': 128, 'diastolic': 84, 'pulse': 72},
    ])
    assert summary['complete'] == 2 and summary['stable'] == 1, summary
    assert summary['spans']['systolic'] == (126, 128), summary

    empty = repeat_summary([])
    assert empty['n'] == 0 and empty['complete'] == 0, empty
    assert empty['spans']['systolic'] is None, empty
    print('camera hint ok')
