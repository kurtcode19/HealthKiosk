"""Unit tests for bp_gemini.py."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bp_gemini import (
    extract_bp,
    gemini_cooldown_remaining,
    reset_gemini_cooldown,
    strip_markdown_fences,
    validate_bp_reading,
)


class TestBPGeminiValidation(unittest.TestCase):
    def test_valid_reading_high_confidence(self):
        data = {
            "systolic": 110,
            "diastolic": 61,
            "pulse": 40,
            "confidence": "high",
        }
        ok, reason, res = validate_bp_reading(data)
        self.assertTrue(ok)
        self.assertEqual(reason, "Valid")
        self.assertEqual(res, {"systolic": 110, "diastolic": 61, "pulse": 40})

    def test_valid_reading_medium_confidence(self):
        data = {
            "systolic": "135",
            "diastolic": "85",
            "pulse": "75",
            "confidence": "medium",
        }
        ok, reason, res = validate_bp_reading(data)
        self.assertTrue(ok)
        self.assertEqual(res, {"systolic": 135, "diastolic": 85, "pulse": 75})

    def test_low_confidence_fails(self):
        data = {
            "systolic": 120,
            "diastolic": 80,
            "pulse": 70,
            "confidence": "low",
        }
        ok, reason, res = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("Confidence is low", reason)
        self.assertIsNone(res)

    def test_invalid_confidence_fails(self):
        data = {
            "systolic": 120,
            "diastolic": 80,
            "pulse": 70,
            "confidence": "maybe",
        }
        ok, reason, res = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("Invalid or missing confidence level", reason)

    def test_systolic_out_of_bounds(self):
        # Too low (< 60)
        data = {"systolic": 55, "diastolic": 50, "pulse": 60, "confidence": "high"}
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("Systolic out of range", reason)

        # Too high (> 250)
        data["systolic"] = 300
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("Systolic out of range (300)", reason)

    def test_diastolic_out_of_bounds(self):
        # Too low (< 40)
        data = {"systolic": 120, "diastolic": 35, "pulse": 70, "confidence": "high"}
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("Diastolic out of range", reason)

        # Too high (> 150)
        data["diastolic"] = 160
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("Diastolic out of range", reason)

    def test_pulse_out_of_bounds(self):
        # Too low (< 30)
        data = {"systolic": 120, "diastolic": 80, "pulse": 25, "confidence": "high"}
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("Pulse out of range", reason)

        # Too high (> 220)
        data["pulse"] = 230
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("Pulse out of range", reason)

    def test_systolic_not_greater_than_diastolic(self):
        data = {"systolic": 80, "diastolic": 80, "pulse": 60, "confidence": "high"}
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("must be greater than diastolic", reason)

        data = {"systolic": 75, "diastolic": 85, "pulse": 60, "confidence": "high"}
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("must be greater than diastolic", reason)

    def test_missing_or_non_integer_field(self):
        data = {"systolic": "abc", "diastolic": 80, "pulse": 60, "confidence": "high"}
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("not an integer", reason)

        data = {"diastolic": 80, "pulse": 60, "confidence": "high"}
        ok, reason, _ = validate_bp_reading(data)
        self.assertFalse(ok)
        self.assertIn("Missing required field", reason)


class TestMarkdownStripper(unittest.TestCase):
    def test_strips_json_fences(self):
        raw = '```json\n{"systolic": 110, "diastolic": 61, "pulse": 40, "confidence": "high"}\n```'
        cleaned = strip_markdown_fences(raw)
        self.assertEqual(
            cleaned,
            '{"systolic": 110, "diastolic": 61, "pulse": 40, "confidence": "high"}',
        )

    def test_strips_generic_fences(self):
        raw = '```\n{"test": 123}\n```'
        cleaned = strip_markdown_fences(raw)
        self.assertEqual(cleaned, '{"test": 123}')

    def test_leaves_unfenced_alone(self):
        raw = '{"test": 123}'
        self.assertEqual(strip_markdown_fences(raw), '{"test": 123}')


class TestExtractBPPipeline(unittest.TestCase):
    def test_nonexistent_file(self):
        res = extract_bp("nonexistent_test_image_9876.jpg")
        self.assertEqual(res["status"], "failed")
        self.assertIn("Image file not found", res["reason"])

    def test_empty_file(self):
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            temp_path = f.name
        try:
            res = extract_bp(temp_path)
            self.assertEqual(res["status"], "failed")
            self.assertIn("empty", res["reason"].lower())
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_missing_api_key(self):
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"fake_image_bytes")
            temp_path = f.name
        try:
            with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=True):
                res = extract_bp(temp_path, api_key="")
                self.assertEqual(res["status"], "failed")
                self.assertIn("GEMINI_API_KEY is not set", res["reason"])
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    @patch("google.generativeai.GenerativeModel")
    @patch("google.generativeai.configure")
    def test_successful_extraction(self, mock_configure, mock_model_cls):
        mock_response = MagicMock()
        mock_response.text = '{"systolic": 110, "diastolic": 61, "pulse": 40, "confidence": "high"}'
        mock_model_instance = MagicMock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model_cls.return_value = mock_model_instance

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"fake_image_bytes")
            temp_path = f.name

        try:
            res = extract_bp(temp_path, api_key="fake-test-key")
            self.assertEqual(res["status"], "success")
            self.assertEqual(res["systolic"], 110)
            self.assertEqual(res["diastolic"], 61)
            self.assertEqual(res["pulse"], 40)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    @patch("google.generativeai.GenerativeModel")
    @patch("google.generativeai.configure")
    def test_api_timeout_handling(self, mock_configure, mock_model_cls):
        mock_model_instance = MagicMock()
        mock_model_instance.generate_content.side_effect = TimeoutError("Deadline exceeded: timeout")
        mock_model_cls.return_value = mock_model_instance

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"fake_image_bytes")
            temp_path = f.name

        try:
            res = extract_bp(temp_path, api_key="fake-test-key")
            self.assertEqual(res["status"], "failed")
            self.assertIn("timed out", res["reason"].lower())
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)


    @patch("google.generativeai.GenerativeModel")
    @patch("google.generativeai.configure")
    def test_direct_numpy_frame_extraction(self, mock_configure, mock_model_cls):
        import numpy as np
        mock_response = MagicMock()
        mock_response.text = '{"systolic": 120, "diastolic": 80, "pulse": 72, "confidence": "high"}'
        mock_model_instance = MagicMock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model_cls.return_value = mock_model_instance

        # 1080p frame
        frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        res = extract_bp(frame, api_key="fake-test-key")
        self.assertEqual(res["status"], "success")
        self.assertEqual(res["systolic"], 120)
        self.assertEqual(res["diastolic"], 80)
        self.assertEqual(res["pulse"], 72)

    @patch("google.generativeai.GenerativeModel")
    @patch("google.generativeai.configure")
    def test_quota_error_triggers_cooldown(self, mock_configure, mock_model_cls):
        reset_gemini_cooldown()
        mock_model_instance = MagicMock()
        mock_model_instance.generate_content.side_effect = Exception("429 RESOURCE_EXHAUSTED: quota exceeded, retry in 10s")
        mock_model_cls.return_value = mock_model_instance

        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        res = extract_bp(frame, api_key="fake-test-key")
        self.assertEqual(res["status"], "failed")
        self.assertTrue(res.get("quota"))
        self.assertGreater(gemini_cooldown_remaining(), 5.0)

        # Subsequent call skips calling model while cooldown is active
        mock_model_instance.generate_content.reset_mock()
        res2 = extract_bp(frame, api_key="fake-test-key")
        self.assertEqual(res2["status"], "failed")
        self.assertTrue(res2.get("quota"))
        mock_model_instance.generate_content.assert_not_called()
        reset_gemini_cooldown()


class TestCLIExecution(unittest.TestCase):
    def test_cli_missing_file_stdout_json(self):
        cmd = [sys.executable, "bp_gemini.py", "--image", "nonexistent_file_xyz.jpg"]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        data = json.loads(proc.stdout.strip())
        self.assertEqual(data["status"], "failed")
        self.assertIn("Image file not found", data["reason"])


if __name__ == "__main__":
    unittest.main()
