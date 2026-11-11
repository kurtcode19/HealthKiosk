#!/usr/bin/env python3
"""Webcam BP capture test: kiosk camera -> existing OCR -> BP values.

Run: ./venv/bin/python test_camera.py
Aim the webcam at the monitor with all three digit rows visible.
"""
import os
import sys
from datetime import datetime

import cv2

from health_classifier import classify_bp
from ocr_processor import OCRProcessor


def main():
    os.makedirs('images', exist_ok=True)
    os.makedirs('output', exist_ok=True)

    print("[1/3] Capturing from webcam ...")
    proc = OCRProcessor()
    img = proc.capture_image()
    proc.close()
    if img is None:
        sys.exit("FAILED: no webcam frame. Check CAMERA_INDEX and that the camera is plugged in.")
    print(f"OK: {img.shape[1]}x{img.shape[0]}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    capture_file = f"images/capture_{stamp}.jpg"
    cv2.imwrite(capture_file, img)
    print(f"Saved capture to {capture_file}")

    print("[2/3] Running OCR (reuses OCRProcessor)...")
    result = proc.extract_bp_values(img)
    systolic, diastolic, pulse = result['systolic'], result['diastolic'], result['pulse']

    print("[3/3] Classifying (reuses health_classifier)...")
    line = (f"Systolic: {systolic or '?'} mmHg | Diastolic: {diastolic or '?'} mmHg "
            f"| Pulse: {pulse or '?'} bpm")
    print(line)
    if systolic and diastolic:
        ind = classify_bp(systolic, diastolic)
        print(f"BP: {ind.status} - {ind.note}")
    else:
        print("No BP digits recognized. Check focus/lighting/glare on the display;")
        print("save e.g. logs and inspect the preprocessed image.")

    out = f"output/results_{stamp}.txt"
    with open(out, 'w') as f:
        f.write(f"{datetime.now()} {line}\n")
        f.write(f"OCR raw: {result}\n")
    print(f"Saved results to {out}")


if __name__ == '__main__':
    main()
