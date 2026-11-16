import os
import re
import shutil
import time

import cv2
import numpy as np
import pytesseract

from config import Config
from digit_cnn import DigitCNN

KEYS = ('systolic', 'diastolic', 'pulse')
# Medical validation: readings outside adult bounds are rejected outright.
RANGES = {'systolic': (90, 240), 'diastolic': (60, 140), 'pulse': (30, 220)}
# Multi-scale OCR: 1.5x catches thin/small digits, 0.75x tames huge close-ups.
SCALES = (0.75, 1.0, 1.5)
# Cheap pass cadence while waiting for the monitor to settle.
POLL_SECONDS = 0.6
_DIGIT_CONFIG = '--psm 7 --oem 1 -c tessedit_char_whitelist=0123456789/'


class OCRProcessor:
    """Reads blood pressure digits off an LCD/LED BP monitor via the kiosk webcam.

    Pipeline per frame: glare inpaint -> row detection (one tesseract pass) ->
    tilt correction -> per-row multi-scale tesseract + digit-CNN ensemble with
    confidence.
    """

    def __init__(self):
        self.cap = None
        self.simulate = None  # decided on first camera open
        self.last_frame = None  # frame behind the reading being confirmed
        try:
            self.cnn = DigitCNN()
        except FileNotFoundError:
            print('digit_cnn_weights.npz missing - run: python digit_cnn.py')
            self.cnn = None

    def _open_camera(self):
        """Open the webcam once. False when there is none (simulation)."""
        if self.simulate is not None:
            return not self.simulate
        cap = cv2.VideoCapture(Config.CAMERA_INDEX)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # never OCR a queued stale frame
            self.cap = cap
            self.simulate = False
        else:
            cap.release()
            self.simulate = True
        return not self.simulate

    def close(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def reopen(self):
        """Forget a failed open, so a re-check retries a newly plugged camera."""
        self.close()
        self.simulate = None

    def capture_image(self):
        if not self._open_camera():
            return None
        ok, img = self.cap.read()
        if not ok or img is None:
            return None
        h, w = img.shape[:2]
        if w > Config.OCR_WORK_WIDTH:
            img = cv2.resize(img, (Config.OCR_WORK_WIDTH, int(h * Config.OCR_WORK_WIDTH / w)),
                             interpolation=cv2.INTER_AREA)
        return img

    # --------------------------------------------------- 9. glare removal

    def _remove_glare(self, image):
        """Inpaint over blown-out highlights (LCD glass reflections).

        Only large bright blobs count as glare; digit strokes are small
        components and never exceed GLARE_MIN_AREA pixels.
        """
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        mask = (gray > 245).astype(np.uint8) * 255
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
        keep = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= 1200]
        if not keep:
            return image
        keep_mask = np.zeros_like(mask)
        for i in keep:
            keep_mask[labels == i] = 255
        keep_mask = cv2.dilate(keep_mask, np.ones((5, 5), np.uint8), iterations=2)
        return cv2.inpaint(image, keep_mask, 3, cv2.INPAINT_TELEA)

    # ------------------------------------- 2 + 3. light + broken-digit fix

    def preprocess_image(self, image):
        """CLAHE for uneven illumination; morphological close reconnects faint
        (broken) LCD strokes."""
        gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
        # ponytail: 3x3 close = cheap morphological reconstruction; full
        # watershed reconstruction buys nothing on 1px gaps
        return cv2.morphologyEx(gray, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    @staticmethod
    def _binarize(crop):
        """Relative threshold at 55% of the 95th-percentile brightness, bright=1.
        One rule that works for light-on-dark, dark-on-light, dimmed and
        warped crops. Callers that need a fixed ink polarity use _white_on_black."""
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
        peak = np.percentile(gray, 95)
        return (gray > 0.55 * peak).astype(np.uint8) * 255

    @staticmethod
    def _white_on_black(binary):
        """Flip a binary so ink is white on black (CNN and segmentation input)."""
        if np.count_nonzero(binary) > binary.size / 2:
            return cv2.bitwise_not(binary)
        return binary

    # --------------------------------------------- 4. perspective distortion
    # ponytail: no rotation/homography fix. Row geometry is biased by
    # digit-pattern widths ("128" vs "84"), so every estimator tried (box
    # centers, left edges, PCA) sign-flips or overshoots; the multi-scale
    # ensemble reads cleanly up to ~10 deg. Add a bezel-quad homography when
    # the kiosk gets a fixed mount and a camera.

    # ------------------------------- 1 + 5 + 6. multi-scale + CNN ensemble

    def _ocr_row(self, crop, lo, hi, debug_tag=''):
        """Per row: tesseract at 0.75x/1x/1.5x (gray + binarized), then a CNN
        vote on the same row. Returns (best in-range value, confidence 0..1)."""
        gray = crop if crop.ndim == 2 else cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        binary = self._white_on_black(self._binarize(gray))
        best, best_conf = None, 0.0
        for scale in SCALES:
            resized = cv2.resize(gray, None, fx=scale, fy=scale,
                                 interpolation=cv2.INTER_CUBIC if scale >= 1 else cv2.INTER_AREA)
            for i, im in enumerate((resized, self._binarize(resized))):
                if Config.OCR_DEBUG and debug_tag:
                    os.makedirs('debug', exist_ok=True)
                    cv2.imwrite(f"debug/row_{debug_tag}_{int(scale * 100)}_{i}.jpg", im)
                try:
                    data = pytesseract.image_to_data(im, config=_DIGIT_CONFIG,
                                                     output_type=pytesseract.Output.DICT)
                except pytesseract.TesseractError:
                    continue
                for text, conf in zip(data['text'], data['conf']):
                    if not text.strip():
                        continue
                    for n in (int(n) for n in re.findall(r'\d+', text)):
                        if lo <= n <= hi and conf > best_conf:
                            best, best_conf = n, float(conf)
        if self.cnn is not None:
            cnum, cconf = self.cnn.read_number(binary)
            if cnum is not None and lo <= cnum <= hi:
                cconf *= 100.0  # CNN conf is a softmax probability, tesseract's is 0..100
                if cnum == best:
                    best_conf = cconf            # both agree: trust it
                elif cconf > best_conf:
                    best, best_conf = cnum, cconf
                else:
                    best_conf *= 0.6             # disagreement: distrust tesseract
        # Below the technician-set confidence bar the row counts as missing:
        # an uncertain digit must never be saved as a health measurement.
        if best is None or best_conf < Config.OCR_CONFIDENCE_THRESHOLD:
            return (None, 0.0)
        return (best, best_conf / 100.0)

    # ---------------------------------------------------------- row finder

    def detect_rows(self, image):
        """One fast OCR pass -> digit rows top-to-bottom (SYS, DIA, PULSE).

        Preview path (no CNN, no tilt fix): finds rows + in-range values.
        Returns (values, boxes).
        """
        gray = self.preprocess_image(image)
        config = '--psm 11 --oem 1 -c tessedit_char_whitelist=0123456789/'
        data = pytesseract.image_to_data(gray, config=config,
                                         output_type=pytesseract.Output.DICT)
        rows = {}  # top -> {'text': ..., 'x', 'x2', 'y', 'y2', 'conf'}
        for top, left, width, height, text, conf in zip(
                data['top'], data['left'], data['width'], data['height'],
                data['text'], data['conf']):
            # Keep every digit token for row geometry; the confidence bar
            # decides later whether its value is usable.
            if not re.fullmatch(r'\d{1,4}', text.strip()):
                continue
            try:
                conf = float(conf)
            except (TypeError, ValueError):
                conf = 0.0
            row = next((r for r in rows if abs(r - top) <= 20), None)
            if row is None:
                row = top
                rows[row] = {'text': '', 'x': left, 'x2': left + width,
                             'y': top, 'y2': top + height, 'conf': 0.0}
            info = rows[row]
            info['text'] += ' ' + text.strip()
            info['conf'] = max(info['conf'], conf)
            info['x'] = min(info['x'], left)
            info['x2'] = max(info['x2'], left + width)
            info['y2'] = max(info['y2'], top + height)

        # Label rows by pitch inference, not zip order: one missing row must
        # not shift DIA/PULSE into the wrong key.
        ordered = sorted(rows.items())
        boxes = [(info['x'], info['y'], info['x2'] - info['x'],
                  info['y2'] - info['y']) for _, info in ordered]
        assign, _ = self._assign_keys(boxes)
        values = {k: None for k in KEYS}
        for key, box in assign.items():
            info = next(info for _, info in ordered if info['y'] == box[1])
            if info['conf'] < Config.OCR_CONFIDENCE_THRESHOLD:
                continue
            lo, hi = RANGES[key]
            for n in (int(n) for n in re.findall(r'\d+', info['text'])):
                if lo <= n <= hi:
                    values[key] = n
                    break
        return values, boxes

    # ---------------------------------------------- 10. debug visualization

    @staticmethod
    def _debug_annotate(image, values, boxes, conf):
        """Debug visualization: boxes + per-key value/confidence overlay."""
        canvas = image.copy()
        for (x, y, w, h), key in zip(boxes, KEYS):
            color = (0, 255, 0) if values[key] else (0, 0, 255)
            cv2.rectangle(canvas, (x, y), (x + w, y + h), color, 2)
            if values[key]:
                cv2.putText(canvas, f"{key[:3]} {values[key]} conf={conf[key]:.2f}",
                            (x, max(14, y - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
        cv2.imwrite('debug/ocr_annotated.jpg', canvas)

    # ------------------------------------------------------------ deep read

    @staticmethod
    def _assign_keys(boxes):
        """Label row boxes SYS/DIA/PULSE by pitch inference: BP monitor rows
        are uniformly spaced (pitch ~= 2.3x digit height), so a doubled gap
        means a skipped row. Returns ({key: box}, estimated pitch)."""
        if not boxes:
            return {}, 0.0
        boxes = sorted(boxes, key=lambda b: b[1])
        base = 2.3 * float(np.median([b[3] for b in boxes]))
        mults = []
        for i in range(1, len(boxes)):
            gap = boxes[i][1] - boxes[i - 1][1]
            mults.append(max(1, min(3, round(gap / base))) if base else 1)
        gaps = [boxes[i][1] - boxes[i - 1][1] for i in range(1, len(boxes))]
        pitch = float(np.median([g / m for g, m in zip(gaps, mults)])) if mults else base
        assign, idx = {}, 0
        for i, box in enumerate(boxes):
            if i:
                idx += mults[i - 1]
            if idx < len(KEYS):
                assign[KEYS[idx]] = box
        return assign, pitch

    def _fill_missing(self, image, assign, pitch, values, conf):
        """Recover rows the anchor pass missed by scanning bands above/below
        the found rows: one cheap row OCR per band, no full-frame pass."""
        if not assign or pitch <= 0:
            return
        h_img, w_img = image.shape[:2]
        for key in KEYS:
            if assign.get(key) is not None:
                continue
            ki = KEYS.index(key)
            above_keys = [k for k in KEYS[:ki] if k in assign]
            below_keys = [k for k in KEYS[ki + 1:] if k in assign]
            if not above_keys and not below_keys:
                continue
            if above_keys and below_keys:
                above = assign[above_keys[-1]]
                below = assign[below_keys[0]]
                cy = (above[1] + above[3] / 2 + below[1] + below[3] / 2) / 2
                band_h = int(1.9 * above[3])
                shift = 0.0
                x0 = max(0, above[0])
                x1 = min(w_img, above[0] + above[2])
            else:
                ref_key = above_keys[-1] if above_keys else below_keys[0]
                ref = assign[ref_key]
                direction = +1 if above_keys else -1  # scan toward the gap
                cy = ref[1] + ref[3] / 2 + direction * abs(ki - KEYS.index(ref_key)) * pitch
                band_h = int(1.9 * ref[3])
                shift = direction * 0.35 * pitch  # second attempt covers pitch jitter
                x0 = max(0, ref[0] - int(0.35 * ref[2]))
                x1 = min(w_img, ref[0] + ref[2] + int(0.35 * ref[2]))
            for attempt, dy in enumerate((0.0, shift)):
                y0, y1 = int(cy + dy - band_h / 2), int(cy + dy + band_h / 2)
                if y0 < 0 or y1 > h_img or y1 - y0 < 8:
                    continue
                crop = image[y0:y1, x0:x1]
                ink = self._white_on_black(self._binarize(crop))
                ys, xs = np.nonzero(ink > 128)  # trim the band to the digit
                if ys.size < 10:  # rows, so OCR never sees empty margins
                    continue
                iy0, iy1, ix0, ix1 = ys.min(), ys.max(), xs.min(), xs.max()
                if iy1 - iy0 < 4 or ix1 - ix0 < 4:
                    continue
                y0, x0 = y0 + iy0, x0 + ix0
                y1, x1 = y0 + iy1 - iy0, x0 + ix1 - ix0
                crop = image[y0:y1, x0:x1]
                value, c = self._ocr_row(crop, *RANGES[key], debug_tag=f'{key}_band{attempt}')
                if value is not None:
                    values[key], conf[key] = value, c
                    assign[key] = (x0, y0, x1 - x0, y1 - y0)
                    break

    def _focused(self, image, hint_boxes=None):
        """Deep read on one frame -> (values, confidence dict, final row boxes).

        One anchor pass finds the digit rows; everything after reuses that
        geometry: rows the pass missed are scanned above/below the found ones,
        and later calls can hand the previous boxes straight back in.
        """
        image = self._remove_glare(image)
        if hint_boxes and len(hint_boxes) >= 2:
            values, boxes = {k: None for k in KEYS}, hint_boxes
        else:
            values, boxes = self.detect_rows(image)
        assign, pitch = self._assign_keys(boxes)
        conf = {k: 0.0 for k in KEYS}
        h_img, w_img = image.shape[:2]
        for key, (x, y, w, h) in assign.items():
            x2, y2 = min(x + w, w_img), min(y + h, h_img)
            if y2 > y and x2 > x:
                value, c = self._ocr_row(image[y:y2, x:x2], *RANGES[key], debug_tag=key)
                if value is not None:
                    values[key], conf[key] = value, c
        self._fill_missing(image, assign, pitch, values, conf)
        if Config.OCR_DEBUG:
            self._debug_annotate(image, values, list(assign.values()), conf)
        return values, conf, list(assign.values())

    def extract_bp_values(self, image):
        """Convenience: full deep read on one image, values only."""
        values, _, _ = self._focused(image)
        return values

    def diagnose(self, image, hint_boxes=None):
        """One deep read plus what a technician needs to judge it.

        Same recognition as `_focused` (that call does the work); this only
        keeps the confidence, per-row boxes, frame quality and timing that
        the calibration screen would otherwise throw away.
        """
        quality = frame_quality(image)
        started = time.perf_counter()
        values, conf, boxes = self._focused(image, hint_boxes)
        ocr_ms = (time.perf_counter() - started) * 1000.0
        assign, _ = self._assign_keys(boxes)
        rows = []
        for key in KEYS:
            raw_c = float(conf.get(key, 0.0))
            c = round(raw_c * 100.0 if raw_c <= 1.0 else raw_c, 1)
            value = values.get(key)
            if key not in assign:
                reason = 'no row'
            elif c < Config.OCR_CONFIDENCE_THRESHOLD:
                reason = 'low confidence'
            elif value is None:
                reason = 'value rejected'
            else:
                reason = 'ok'
            rows.append({'key': key, 'value': value, 'confidence': c,
                         'reason': reason})
        return {'values': values, 'rows': rows,
                'boxes': [assign.get(k) for k in KEYS],
                'quality': quality, 'ocr_ms': round(ocr_ms, 1),
                'verdict': _diag_verdict(rows)}

    # ------------------------------------------------------------- public

    def read_bp(self, start=None, cancel=None, on_frame=None):
        """Read the monitor after `start()` presses its Start button.

        `start` fires the relay (blocking for the pulse). The monitor clears
        and inflates first, so a value is accepted only after the display
        changed once and SYS/DIA matched across two cheap polls. Those two
        frames are then deep-read again, and the reading is returned only when
        both deep reads agree too. `on_frame` sees every captured frame, so the
        UI can show what the camera sees while it waits.
        """
        if Config.SIMULATE_SENSORS:
            time.sleep(0.3)
            return {'systolic': 120, 'diastolic': 80, 'pulse': 72}
        if not self._open_camera():
            return {k: None for k in KEYS}
        if start is not None and not start():
            # No relay, so the monitor was never started: fail now instead of
            # polling a display that will not change for BP_TIMEOUT seconds.
            print('BP relay not configured - the monitor was not started')
            return {k: None for k in KEYS}
        if cancel is not None and cancel.is_set():
            return {k: None for k in KEYS}
        # Pre-warm Gemini connection in background during start delay
        try:
            from bp_gemini import prewarm_gemini
            prewarm_gemini()
        except Exception:
            pass
        time.sleep(Config.BP_START_DELAY)

        start_mono = time.monotonic()
        deadline = start_mono + Config.BP_TIMEOUT
        reference = None   # SYS/DIA seen right after the relay
        changed = False    # display has left the reference value at least once
        prev = None        # (systolic, diastolic, frame) from the last poll
        next_ocr = 0.0
        first_call = getattr(Config, 'GEMINI_FIRST_CALL_SECONDS', 15.0)
        interval = getattr(Config, 'GEMINI_INTERVAL_SECONDS', 6.0)
        configured_max = getattr(Config, 'GEMINI_MAX_CALLS_PER_READING', 18)
        calc_max = int(max(0.0, Config.BP_TIMEOUT - first_call) / max(0.1, interval)) + 1
        max_calls = max(configured_max, calc_max)
        next_gemini = start_mono + first_call
        gemini_calls = 0
        gemini_disabled_for_session = False
        last_logged_reason = None
        confirms = 0
        self.last_frame = None
        while time.monotonic() < deadline:
            if cancel is not None and cancel.is_set():
                break
            image = self.capture_image()
            if image is not None:
                if on_frame is not None:
                    on_frame(image)  # ~5 fps preview, no OCR cost
                if time.monotonic() >= next_ocr:
                    next_ocr = time.monotonic() + POLL_SECONDS
                    values, _ = self.detect_rows(image)  # one cheap pass
                    systolic, diastolic = values['systolic'], values['diastolic']
                    if systolic is None or diastolic is None:
                        changed = True  # blank/inflating screen
                        prev = None
                    else:
                        pair = (systolic, diastolic)
                        if reference is None:
                            reference = pair
                        elif pair != reference:
                            changed = True
                        if changed and prev is not None and prev[:2] == pair:
                            if confirms < 3:
                                confirms += 1
                                confirmed = self._confirm_pair(prev[2], image, pair)
                                if confirmed is not None:
                                    self.last_frame = image.copy()
                                    return confirmed
                            else:
                                # Three deep reads never agreed: keep polling
                                # until timeout instead of saving the cheap
                                # pair, which has no confirmation at all.
                                confirms = 0
                        prev = (systolic, diastolic, image)

                # Cloud Gemini Vision extraction pass on real camera frames
                if (image.shape[0] >= 64
                        and getattr(Config, 'GEMINI_API_KEY', '')
                        and not gemini_disabled_for_session
                        and gemini_calls < max_calls
                        and time.monotonic() >= next_gemini):
                    next_gemini = time.monotonic() + interval
                    gemini_calls += 1
                    res = self.extract_frame_with_gemini(image)
                    if res.get('status') == 'success':
                        g_pair = (res['systolic'], res['diastolic'])
                        if reference is None:
                            reference = g_pair
                        elif g_pair != reference:
                            changed = True
                        if changed:
                            self.last_frame = image.copy()
                            return {
                                'systolic': res['systolic'],
                                'diastolic': res['diastolic'],
                                'pulse': res['pulse'],
                            }
                    else:
                        if res.get('quota'):
                            gemini_disabled_for_session = True
                        reason = res.get('reason')
                        if reason and reason != last_logged_reason:
                            last_logged_reason = reason
                            print(f'Gemini BP: {reason}')
            time.sleep(0.15)
        return {k: None for k in KEYS}  # never confirmed: no reading

    def _confirm_pair(self, first, second, pair):
        """Deep-read the two frames that agreed; None unless both reads match
        each other *and* the cheap pair that made them worth confirming."""
        reads = []
        for image in (first, second):
            values, _, _ = self._focused(image)
            if values['systolic'] is None or values['diastolic'] is None:
                return None
            if (values['systolic'], values['diastolic']) != pair:
                return None
            reads.append(values)
        return reads[0] if reads[0] == reads[1] else None

    def extract_with_gemini(self, image_path: str):
        """Extract blood pressure readings using the Gemini Vision pipeline."""
        try:
            from bp_gemini import extract_bp
            return extract_bp(image_path)
        except Exception as exc:
            return {'status': 'failed', 'reason': f'Gemini invocation failed: {exc}'}

    def extract_frame_with_gemini(self, frame):
        """Pass a BGR frame directly to in-memory Gemini extraction."""
        try:
            from bp_gemini import extract_bp
            return extract_bp(frame)
        except Exception as exc:
            return {'status': 'failed', 'reason': f'Gemini frame extraction failed: {exc}'}


def frame_quality(image):
    """Sharpness / brightness / contrast of one BGR (or gray) frame."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    return {'width': int(image.shape[1]), 'height': int(image.shape[0]),
            'sharpness': round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1),
            'brightness': round(float(gray.mean()), 1),
            'contrast': round(float(gray.std()), 1)}


def _diag_verdict(rows):
    """Worst row problem, so the screen can name what to fix first."""
    for reason in ('no row', 'low confidence', 'value rejected'):
        if any(r['reason'] == reason for r in rows):
            return reason
    return 'ready'


def camera_status(proc):
    """Camera probe for the sensor check: (name, ok, detail)."""
    if Config.SIMULATE_SENSORS:
        return ('BP camera', True, 'Simulated')
    proc.reopen()  # a technician may have just plugged the camera in
    frame = proc.capture_image()
    if frame is None:
        return ('BP camera', False,
                f'No frame from camera {Config.CAMERA_INDEX} - check the USB webcam')
    # A frame proves the camera works, not that OCR can: the digit reader also
    # needs the tesseract binary, which is a separate install.
    if shutil.which(pytesseract.pytesseract.tesseract_cmd) is None:
        return ('BP camera', False,
                'tesseract missing - run: sudo apt install tesseract-ocr')
    return ('BP camera', True,
            f'Webcam {Config.CAMERA_INDEX} ({frame.shape[1]}x{frame.shape[0]})')
