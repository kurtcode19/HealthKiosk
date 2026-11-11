#!/usr/bin/env python3
"""Live OCR preview: kiosk webcam -> realtime BP digits overlay.

Digit rows are detected automatically (one OCR pass, grouped by y) and
drawn as SYS / DIA / PULSE boxes top-to-bottom. Aim so three rows show.
Values are stabilized by majority vote over the last 3 reads.
"""
import sys
from collections import Counter

import cv2

from config import Config
from ocr_processor import OCRProcessor

KEYS = ('systolic', 'diastolic', 'pulse')
LABELS = ('SYS', 'DIA', 'PULSE')


def stabilize(history, key, value, maxlen=3):
    history[key].append(value)
    history[key] = history[key][-maxlen:]
    present = [v for v in history[key] if v]
    if not present:
        return None
    return Counter(present).most_common(1)[0][0]


def main():
    cap = cv2.VideoCapture(Config.CAMERA_INDEX)
    if not cap.isOpened():
        sys.exit(f"Can't open webcam {Config.CAMERA_INDEX}. Is it plugged in?")
    ocr = OCRProcessor()
    history = {key: [] for key in KEYS}
    vals = {key: None for key in KEYS}
    boxes = []
    counter = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            print("Lost video stream.")
            break
        h, w = frame.shape[:2]
        if w > Config.OCR_WORK_WIDTH:
            frame = cv2.resize(frame, (Config.OCR_WORK_WIDTH, int(h * Config.OCR_WORK_WIDTH / w)),
                               interpolation=cv2.INTER_AREA)
        counter += 1
        if counter % 25 == 0:
            raw, boxes = ocr.detect_rows(frame)
            for key in KEYS:
                vals[key] = stabilize(history, key, raw[key])
            print(f"SYS {vals['systolic']} | DIA {vals['diastolic']} | PULSE {vals['pulse']} | rows {len(boxes)}")

        for (name, key), (x, y, w, h) in zip(zip(LABELS, KEYS), boxes):
            ok = vals.get(key) is not None
            color = (0, 255, 0) if ok else (100, 100, 255)
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 3)
            cv2.putText(frame, name, (x - 70, y + h // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        0.8, color, 2)

        if not all(vals.values()):
            hint = "ALIGN: show the 3 digit rows (SYS / DIA / PULSE)"
            hx = 10
        else:
            hint = "READING LOCKED - keep steady"
            hx = boxes[0][0] if boxes else 10
        cv2.putText(frame, hint, (hx, max(30, (boxes[0][1] - 15) if boxes else 30)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0) if hint.startswith("READ") else (100, 100, 255), 2)

        label = (f"SYS {vals.get('systolic') or '?'}   "
                 f"DIA {vals.get('diastolic') or '?'}   "
                 f"PULSE {vals.get('pulse') or '?'}   [q] quit")
        cv2.rectangle(frame, (0, 0), (700, 60), (0, 0, 0), -1)
        cv2.putText(frame, label, (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        cv2.namedWindow('BP Reader - align monitor', cv2.WINDOW_NORMAL)
        cv2.resizeWindow('BP Reader - align monitor', 960, 540)
        cv2.imshow('BP Reader - align monitor', frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    cap.release()
    cv2.destroyAllWindows()


if __name__ == '__main__':
    main()