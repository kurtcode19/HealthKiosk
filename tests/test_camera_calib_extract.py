"""Unit tests for BP extraction testing in the camera calibration view."""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestCameraCalibExtract(unittest.TestCase):
    def test_mock_bp_extraction_success(self):
        # Create a mock HealthKiosk instance with the necessary UI elements
        app = MagicMock()
        app._cam_btns = {"extract": MagicMock()}
        app._cam_status = MagicMock()
        app._cam_diag_text = MagicMock()
        app._cam_repeat_text = MagicMock()
        app._best_frame.return_value = np.zeros((100, 100, 3), dtype=np.uint8)

        from main import KioskApp

        # Run extraction logic with mocked extract_bp returning success
        with patch("bp_gemini.extract_bp") as mock_extract, patch("threading.Thread") as mock_thread:
            # Capture the worker function and run it synchronously
            mock_thread.side_effect = lambda target, daemon: MagicMock(start=target)

            mock_extract.return_value = {
                "status": "success",
                "systolic": 110,
                "diastolic": 61,
                "pulse": 40,
            }

            # Call method directly
            KioskApp._test_bp_extraction(app)

            # Wait for queued after callback
            self.assertTrue(app.after.called)
            args, _ = app.after.call_args
            # Execute the on_done callback
            on_done_cb = args[1]
            on_done_cb()

            # Verify diag text configured with SYS 110, DIA 61, PULSE 40
            app._cam_diag_text.configure.assert_called()
            last_text = app._cam_diag_text.configure.call_args[1]["text"]
            self.assertIn("SUCCESS", last_text)
            self.assertIn("110", last_text)
            self.assertIn("61", last_text)
            self.assertIn("40", last_text)

    def test_mock_bp_extraction_failure(self):
        app = MagicMock()
        app._cam_btns = {"extract": MagicMock()}
        app._cam_status = MagicMock()
        app._cam_diag_text = MagicMock()
        app._cam_repeat_text = MagicMock()
        app._best_frame.return_value = np.zeros((100, 100, 3), dtype=np.uint8)

        from main import KioskApp

        with patch("bp_gemini.extract_bp") as mock_extract, patch("threading.Thread") as mock_thread:
            mock_thread.side_effect = lambda target, daemon: MagicMock(start=target)

            mock_extract.return_value = {
                "status": "failed",
                "reason": "Systolic out of range (300)",
            }

            KioskApp._test_bp_extraction(app)

            self.assertTrue(app.after.called)
            args, _ = app.after.call_args
            on_done_cb = args[1]
            on_done_cb()

            last_text = app._cam_diag_text.configure.call_args[1]["text"]
            self.assertIn("FAILED", last_text)
            self.assertIn("Systolic out of range (300)", last_text)


if __name__ == "__main__":
    unittest.main()
