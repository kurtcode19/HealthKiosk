import os
from dotenv import find_dotenv, load_dotenv, set_key

# Calibration writes back here, so resolve a real path even when no .env
# exists yet (find_dotenv returns '' in that case).
ENV_PATH = find_dotenv() or os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
load_dotenv(ENV_PATH)


class Config:
    # Database
    DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///kiosk_data.db')
    LOCAL_DB_PATH = os.getenv('LOCAL_DB_PATH', 'kiosk_data.db')

    # API Settings
    API_BASE_URL = os.getenv('API_BASE_URL', 'http://localhost:5000')
    API_KEY = os.getenv('API_KEY', 'change-me')
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')
    GEMINI_INTERVAL_SECONDS = float(os.getenv('GEMINI_INTERVAL_SECONDS', '6.0'))
    GEMINI_MAX_CALLS_PER_READING = int(os.getenv('GEMINI_MAX_CALLS_PER_READING', '18'))
    GEMINI_FIRST_CALL_SECONDS = float(os.getenv('GEMINI_FIRST_CALL_SECONDS', '15.0'))

    # Sensor Settings (calibration knobs - leave hardware tuning to the field)
    # HX711 counts per kg, written by the calibration screen. 0 = not calibrated
    # yet, so the kiosk shows no weight instead of a wrong one.
    HX711_REFERENCE_UNIT = float(os.getenv('HX711_REFERENCE_UNIT', '0'))
    # HX711 zero offset in counts (tare), written by the calibration screen.
    # 0 = never zeroed. Restored at boot so a phantom plate mass never reappears.
    HX711_TARE_COUNTS = float(os.getenv('HX711_TARE_COUNTS', '0') or '0')
    # Fine trim on top of the calibrated scale (1.0 = untouched).
    WEIGHT_CALIBRATION = float(os.getenv('WEIGHT_CALIBRATION', '1.0'))
    WEIGHT_SERIAL_PORT = os.getenv('WEIGHT_SERIAL_PORT', '')  # e.g. /dev/ttyUSB0 (optional)
    HEIGHT_OFFSET = float(os.getenv('HEIGHT_OFFSET', '0.0'))
    # Two-point distance calibration: true_distance = scale * measured + offset.
    HEIGHT_DISTANCE_SCALE = float(os.getenv('HEIGHT_DISTANCE_SCALE', '1.0'))
    HEIGHT_DISTANCE_OFFSET = float(os.getenv('HEIGHT_DISTANCE_OFFSET', '0.0'))
    HEIGHT_TEMP_COMPENSATION = os.getenv('HEIGHT_TEMP_COMPENSATION', '1') == '1'
    TEMPERATURE_GAIN = float(os.getenv('TEMPERATURE_GAIN', '1.0'))
    TEMPERATURE_OFFSET = float(os.getenv('TEMPERATURE_OFFSET', '0.0'))
    SENSOR_MOUNT_HEIGHT_CM = float(os.getenv('SENSOR_MOUNT_HEIGHT_CM', '225'))
    # SpO2 curve: SpO2 = A*R^2 + B*R + C. The defaults are the Maxim curve;
    # the Calibration wizard replaces them only after paired reference points.
    SPO2_CAL_A = float(os.getenv('SPO2_CAL_A', '-45.060'))
    SPO2_CAL_B = float(os.getenv('SPO2_CAL_B', '30.354'))
    SPO2_CAL_C = float(os.getenv('SPO2_CAL_C', '94.845'))
    # MAX30102 LED drive in 0.2 mA steps (36 = 7.2 mA). Written by the
    # Pulse/SpO2 row in the Calibration screen when a finger reads weak or
    # saturated. SpO2 itself is not reference-calibrated.
    MAX30102_LED_CURRENT = int(os.getenv('MAX30102_LED_CURRENT', '36'))
    # Hardware by default: a kiosk must never invent a reading. Set 1 only on
    # a dev box; simulated runs are labelled on screen and never cloud-synced.
    SIMULATE_SENSORS = os.getenv('SIMULATE_SENSORS', '0') == '1'
    # Soft gate for the on-device calibration screen (physically on the kiosk).
    CALIBRATION_PIN = os.getenv('CALIBRATION_PIN', '1234')

    @classmethod
    def set(cls, key, value):
        """Set a knob in memory AND persist it to .env (survives reboot)."""
        setattr(cls, key, value)
        set_key(ENV_PATH, key, str(value))
        return value

    # OCR Settings
    OCR_CONFIDENCE_THRESHOLD = int(os.getenv('OCR_CONFIDENCE_THRESHOLD', '60'))
    # BP monitor camera: USB webcam on the kiosk (Pi may enumerate differently)
    CAMERA_INDEX = int(os.getenv('CAMERA_INDEX', '0'))
    # Frames wider than this are downscaled before OCR (speed; digits still fill the frame)
    OCR_WORK_WIDTH = int(os.getenv('OCR_WORK_WIDTH', '640'))
    # 1 = save per-row binarized crops to debug/ for tuning (off by default)
    OCR_DEBUG = os.getenv('OCR_DEBUG', '0') == '1'

    # BP monitor Start relay: momentary contact across the monitor's Start
    # button. Same pin/polarity as the bench-test sketch: BCM 23 = header
    # pin 16, LOW = on, HIGH = off.
    RELAY_PIN = int(os.getenv('RELAY_PIN', '23'))
    RELAY_ACTIVE_LOW = os.getenv('RELAY_ACTIVE_LOW', '1') == '1'
    RELAY_PULSE_SECONDS = float(os.getenv('RELAY_PULSE_SECONDS', '5.0'))
    # The monitor clears/inflates first; only then poll for the final digits.
    BP_START_DELAY = float(os.getenv('BP_START_DELAY', '10'))
    BP_TIMEOUT = float(os.getenv('BP_TIMEOUT', '120'))
    # Seconds to put the cuff on after tapping Start BP, before the relay fires.
    BP_WEAR_SECONDS = int(os.getenv('BP_WEAR_SECONDS', '30'))

    # Security
    JWT_SECRET = os.getenv('JWT_SECRET', 'change-me-jwt-secret')
    JWT_EXPIRATION_HOURS = 24

    # Offline sync
    SYNC_INTERVAL_SECONDS = 60
    MAX_RETRY_ATTEMPTS = 5

    # UI language: English, Tagalog or Bisaya (toggled on screen, saved here)
    LANGUAGE = os.getenv('LANGUAGE', 'English')

    # Display (kiosk panel size; layout scales relative to this height)
    SCREEN_WIDTH = int(os.getenv('SCREEN_WIDTH', '1024'))
    SCREEN_HEIGHT = int(os.getenv('SCREEN_HEIGHT', '600'))
    FONT_SIZE_LARGE = int(os.getenv('FONT_SIZE_LARGE', '32'))
    FONT_SIZE_MEDIUM = int(os.getenv('FONT_SIZE_MEDIUM', '24'))
    FONT_SIZE_SMALL = int(os.getenv('FONT_SIZE_SMALL', '18'))