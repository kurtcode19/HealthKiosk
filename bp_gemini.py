#!/usr/bin/env python3
"""
Blood Pressure OCR extraction using Google AI Studio (Gemini) Vision API.

Designed for edge IoT devices (Raspberry Pi 4). Extracts systolic, diastolic,
and pulse readings from green seven-segment displays on Indoplas BP monitors.
"""

import argparse
import io
import json
import mimetypes
import os
import re
import sys
import threading
import time
import warnings
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

from dotenv import find_dotenv, load_dotenv

warnings.filterwarnings("ignore", category=FutureWarning)

try:
    import cv2
    import numpy as np
    HAS_OPENCV = True
except ImportError:
    HAS_OPENCV = False

# Load environment variables (.env file)
ENV_PATH = find_dotenv() or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(ENV_PATH)

SYSTEM_PROMPT = (
    "You are a precise OCR engine for an Indoplas digital blood pressure monitor. "
    "You extract exactly three numbers from a green seven-segment display. "
    "You never explain, never add units, and never include markdown. "
    "You output a single JSON object."
)

USER_PROMPT = """Read the blood pressure monitor display in this image. 

The display is a green LCD with three rows of numbers:
1. The TOP row is SYSTOLIC (SYS).
2. The MIDDLE row is DIASTOLIC (DIA).
3. The BOTTOM row is PULSE (PUL).

Ignore the printed text on the white plastic casing (SYS mmHg, DIA mmHg, PUL /min). Ignore glare or reflections on the screen. Look only at the glowing green digits.

Extract exactly three integers:
- systolic: the top number
- diastolic: the middle number
- pulse: the bottom number

Respond ONLY with this JSON, no prose, no markdown fences:
{"systolic": <integer>, "diastolic": <integer>, "pulse": <integer>, "confidence": "high"|"medium"|"low"}"""

# Biological sanity bounds for adult Indoplas BP monitors
SYS_MIN, SYS_MAX = 60, 250
DIA_MIN, DIA_MAX = 40, 150
PUL_MIN, PUL_MAX = 30, 220
API_TIMEOUT_SECONDS = float(os.getenv("GEMINI_TIMEOUT_SECONDS", "30.0"))

_cooldown_until = 0.0


def gemini_cooldown_remaining() -> float:
    """Return remaining seconds in active quota cooldown, or 0.0 if ready."""
    return max(0.0, _cooldown_until - time.monotonic())


def reset_gemini_cooldown() -> None:
    """Reset cooldown immediately (for tests or manual retry)."""
    global _cooldown_until
    _cooldown_until = 0.0


def _is_quota_error(exc: Exception) -> bool:
    """Detect 429 / RESOURCE_EXHAUSTED / quota exhaustion errors."""
    c_name = exc.__class__.__name__
    if c_name in ("ResourceExhausted", "TooManyRequests"):
        return True
    msg = str(exc).lower()
    return "429" in msg or "resource_exhausted" in msg or "quota" in msg or "rate_limit" in msg


def _quota_cooldown(err_msg: str) -> float:
    """Compute backoff seconds: dynamic retry-after if provided, else configured default."""
    m = re.search(r"retry(?:_delay)?\D*(\d+(?:\.\d+)?)\s*s", err_msg, re.IGNORECASE)
    if m:
        return float(m.group(1)) + 1.0
    if re.search(r"per\s*day|PerDay", err_msg, re.IGNORECASE):
        return float(os.getenv("GEMINI_DAILY_COOLDOWN_SECONDS", "3600.0"))
    return float(os.getenv("GEMINI_QUOTA_COOLDOWN_SECONDS", "60.0"))


def optimize_image(
    image_input: Any,
    max_dim: int = 800,
    jpeg_quality: int = 75,
) -> Tuple[bytes, str]:
    """
    Downscale and compress the input image to optimize upload speed and latency.

    Reduces 1.5MB+ raw camera frames down to ~50-80 KB, cutting transmission
    time over Wi-Fi by >90% without degrading digit OCR accuracy.

    Args:
        image_input: File path (str/Path), numpy ndarray (OpenCV frame), or raw bytes.
        max_dim: Maximum dimension (width or height) in pixels.
        jpeg_quality: JPEG compression quality (0-100). Default 75.

    Returns:
        Tuple of (jpeg_bytes, mime_type)
    """
    # 1. File path input handling
    if isinstance(image_input, (str, Path)):
        p = Path(image_input)
        if not p.exists() or not p.is_file():
            raise FileNotFoundError(f"Image file not found: {image_input}")
        raw_bytes = p.read_bytes()
        if not raw_bytes:
            raise ValueError(f"Image file is empty: {image_input}")

        if HAS_OPENCV:
            img = cv2.imread(str(p))
            if img is not None and img.size > 0:
                h, w = img.shape[:2]
                if max(h, w) > max_dim:
                    scale = max_dim / float(max(h, w))
                    new_w = max(1, int(round(w * scale)))
                    new_h = max(1, int(round(h * scale)))
                    img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

                success, buf = cv2.imencode(
                    ".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality]
                )
                if success:
                    return buf.tobytes(), "image/jpeg"

        mime, _ = mimetypes.guess_type(str(p))
        return raw_bytes, (mime or "image/jpeg")

    # 2. Numpy ndarray (OpenCV frame)
    if HAS_OPENCV and isinstance(image_input, np.ndarray):
        img = image_input
        if img.size == 0:
            raise ValueError("Provided image frame is empty")
        h, w = img.shape[:2]
        if max(h, w) > max_dim:
            scale = max_dim / float(max(h, w))
            new_w = max(1, int(round(w * scale)))
            new_h = max(1, int(round(h * scale)))
            img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

        success, buf = cv2.imencode(
            ".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality]
        )
        if success:
            return buf.tobytes(), "image/jpeg"

    # 3. Raw bytes / bytearray
    if isinstance(image_input, (bytes, bytearray)):
        if not image_input:
            raise ValueError("Provided image bytes are empty")
        if HAS_OPENCV:
            np_arr = np.frombuffer(image_input, dtype=np.uint8)
            img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
            if img is not None and img.size > 0:
                h, w = img.shape[:2]
                if max(h, w) > max_dim:
                    scale = max_dim / float(max(h, w))
                    new_w = max(1, int(round(w * scale)))
                    new_h = max(1, int(round(h * scale)))
                    img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
                success, buf = cv2.imencode(
                    ".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality]
                )
                if success:
                    return buf.tobytes(), "image/jpeg"
        return bytes(image_input), "image/jpeg"

    raise ValueError(f"Unsupported image input type: {type(image_input)}")


def prewarm_gemini(api_key: Optional[str] = None) -> None:
    """Preload genai modules and configure client in background to avoid cold starts."""
    def _warm():
        try:
            import google.generativeai as genai
            key = api_key or os.getenv("GEMINI_API_KEY")
            if key:
                genai.configure(api_key=key)
        except Exception:
            pass
    threading.Thread(target=_warm, daemon=True).start()


def strip_markdown_fences(text: str) -> str:
    """Strip markdown code block fences (e.g., ```json ... ```) if present."""
    clean = text.strip()
    if clean.startswith("```"):
        clean = re.sub(r"^```(?:json)?\s*", "", clean, flags=re.IGNORECASE)
        clean = re.sub(r"\s*```$", "", clean)
    return clean.strip()


def validate_bp_reading(data: Dict[str, Any]) -> Tuple[bool, str, Optional[Dict[str, int]]]:
    """
    Validate the parsed dictionary from the Gemini model deterministically.

    Rules:
    - systolic must be an integer between 60 and 250.
    - diastolic must be an integer between 40 and 150.
    - pulse must be an integer between 30 and 220.
    - systolic must be greater than diastolic.
    - confidence must be "high" or "medium" (fails if "low" or unknown).

    Returns:
        (is_valid, reason_if_invalid, validated_values_dict_or_None)
    """
    if not isinstance(data, dict):
        return False, "Response is not a valid JSON dictionary", None

    for key in ("systolic", "diastolic", "pulse"):
        if key not in data or data[key] is None:
            return False, f"Missing required field: '{key}'", None
        try:
            data[key] = int(data[key])
        except (ValueError, TypeError):
            return False, f"Field '{key}' is not an integer: {data.get(key)}", None

    sys_val = data["systolic"]
    dia_val = data["diastolic"]
    pul_val = data["pulse"]

    if not (SYS_MIN <= sys_val <= SYS_MAX):
        return False, f"Systolic out of range ({sys_val})", None

    if not (DIA_MIN <= dia_val <= DIA_MAX):
        return False, f"Diastolic out of range ({dia_val})", None

    if not (PUL_MIN <= pul_val <= PUL_MAX):
        return False, f"Pulse out of range ({pul_val})", None

    if sys_val <= dia_val:
        return False, f"Systolic ({sys_val}) must be greater than diastolic ({dia_val})", None

    confidence = str(data.get("confidence", "")).strip().lower()
    if confidence == "low":
        return False, "Confidence is low", None
    if confidence not in ("high", "medium"):
        return False, f"Invalid or missing confidence level: '{confidence}'", None

    return True, "Valid", {
        "systolic": sys_val,
        "diastolic": dia_val,
        "pulse": pul_val,
    }


def extract_bp(image_input: Any, api_key: Optional[str] = None) -> Dict[str, Any]:
    """
    Extract blood pressure readings from an image or frame using Gemini Vision.

    Args:
        image_input: Path to JPEG/PNG image, OpenCV numpy frame, or raw image bytes.
        api_key: Optional Gemini API key (defaults to GEMINI_API_KEY from env).

    Returns:
        Dict matching either success schema:
            {"status": "success", "systolic": int, "diastolic": int, "pulse": int}
        or failure schema:
            {"status": "failed", "reason": str}
    """
    # 1. Optimize image (downscale large frames and compress to JPEG ~70KB)
    try:
        image_bytes, mime_type = optimize_image(image_input)
        if not image_bytes:
            return {"status": "failed", "reason": "Image file is empty"}
    except (FileNotFoundError, ValueError) as exc:
        return {"status": "failed", "reason": str(exc)}
    except Exception as exc:
        return {"status": "failed", "reason": f"Failed to prepare image: {exc}"}

    # 2. Retrieve and check API key
    key = api_key or os.getenv("GEMINI_API_KEY")
    if not key:
        return {
            "status": "failed",
            "reason": "GEMINI_API_KEY is not set in environment or .env file",
        }

    # 3. Check quota cooldown
    cooldown_rem = gemini_cooldown_remaining()
    if cooldown_rem > 0:
        return {
            "status": "failed",
            "quota": True,
            "reason": f"Gemini quota cooldown active ({cooldown_rem:.0f}s remaining)",
        }

    # 4. Configure Gemini API
    try:
        import google.generativeai as genai
    except ImportError:
        return {
            "status": "failed",
            "reason": "google-generativeai SDK is not installed. Run: pip install google-generativeai",
        }

    # 5. Call model with timeout
    try:
        genai.configure(api_key=key)
        generation_config = {
            "temperature": 0.0,
            "response_mime_type": "application/json",
        }
        model_name = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
        model = genai.GenerativeModel(
            model_name=model_name,
            system_instruction=SYSTEM_PROMPT,
            generation_config=generation_config,
        )

        image_part = {
            "mime_type": mime_type,
            "data": image_bytes,
        }

        response = model.generate_content(
            [image_part, USER_PROMPT],
            request_options={"timeout": API_TIMEOUT_SECONDS},
        )

        raw_text = response.text or ""
    except Exception as exc:
        err_msg = str(exc)
        if _is_quota_error(exc):
            backoff = _quota_cooldown(err_msg)
            global _cooldown_until
            _cooldown_until = time.monotonic() + backoff
            return {
                "status": "failed",
                "quota": True,
                "reason": f"Gemini quota exceeded ({backoff:.0f}s cooldown): {err_msg[:160]}",
            }
        if "timeout" in err_msg.lower() or "deadline" in err_msg.lower():
            return {"status": "failed", "reason": f"API request timed out ({API_TIMEOUT_SECONDS}s limit)"}
        return {"status": "failed", "reason": f"Gemini API request failed: {err_msg}"}

    # 5. Strip markdown fences and parse JSON
    cleaned_json_text = strip_markdown_fences(raw_text)
    try:
        parsed_data = json.loads(cleaned_json_text)
    except json.JSONDecodeError as exc:
        return {
            "status": "failed",
            "reason": f"Failed to parse JSON response: {exc}",
        }

    # 6. Deterministic biological sanity validation
    is_valid, reason, validated = validate_bp_reading(parsed_data)
    if not is_valid or validated is None:
        return {"status": "failed", "reason": reason}

    return {
        "status": "success",
        "systolic": validated["systolic"],
        "diastolic": validated["diastolic"],
        "pulse": validated["pulse"],
    }


def main() -> None:
    """CLI entry point for bp_gemini.py."""
    parser = argparse.ArgumentParser(
        description="Extract Blood Pressure readings via Google AI Studio (Gemini 1.5 Flash)."
    )
    parser.add_argument(
        "--image",
        required=True,
        help="Path to the captured blood pressure monitor image",
    )
    args = parser.parse_args()

    result = extract_bp(args.image)
    # Output pure JSON to stdout
    print(json.dumps(result))

    # Exit with code 0 on success, 1 on failure
    sys.exit(0 if result.get("status") == "success" else 1)


if __name__ == "__main__":
    main()
