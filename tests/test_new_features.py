"""Unit test verifying:
1. Two-way user account sync: cloud user fetch -> SQLite import_user -> authenticate_user.
2. Temperature reading stability: convergence gate <= 0.3 C, forehead presence, progress callback.
3. Recognized biomedical standards: RESEARCH_METRICS, VALIDATION_METRICS, auto BMI calculation.
4. Pulse weak signal fixes: buffer ramp-up settling, adaptive peak detection.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'

from database_manager import DatabaseManager
from sensor_manager import (SensorManager, pulse_quality, _peaks,
                            MAX30102_RATE_HZ, TEMPERATURE_AGREEMENT_C)
from main import KioskApp
import bcrypt

# ----------------- 1. Database Manager & User Import -----------------
tmp_db = os.path.join(tempfile.gettempdir(), 'hk_test_features.db')
if os.path.exists(tmp_db):
    os.remove(tmp_db)

db = DatabaseManager(db_path=tmp_db)
pw_hash = bcrypt.hashpw(b'CloudPass123!', bcrypt.gensalt()).decode('utf-8')

# Import a web-registered citizen
ok = db.import_user('cloudcitizen', pw_hash, 'Cloud Citizen', '1995-04-12', 'female', 'citizen', synced=1)
assert ok is True, "import_user failed"

# Authenticate with plain password (including case-insensitive check)
user = db.authenticate_user('cloudcitizen', 'CloudPass123!')
assert user is not None, "Failed to authenticate imported cloud user"
assert user['username'] == 'cloudcitizen'
assert user['full_name'] == 'Cloud Citizen'
assert user['synced'] == 1

user_caps = db.authenticate_user('CloudCitizen', 'CloudPass123!')
assert user_caps is not None, "Failed case-insensitive authentication"
assert db.username_taken('CLOUDCITIZEN') is True

# Wrong password refused
assert db.authenticate_user('cloudcitizen', 'WrongPassword!') is None

# Test APIClient fetch_user with users array and user object responses
from unittest.mock import patch, MagicMock
from api_client import APIClient

client = APIClient(base_url='http://mock-cloud.test', api_key='mock-key')

# Mock GET /api/kiosk/users?username=testuser returning plural users list
mock_resp_plural = MagicMock()
mock_resp_plural.status_code = 200
mock_resp_plural.json.return_value = {
    'server_time': '2026-11-16T00:00:00',
    'users': [{'username': 'testuser', 'password_hash': pw_hash, 'full_name': 'Test User', 'birthdate': '1990-01-01', 'gender': 'male', 'role': 'citizen'}]
}

with patch('requests.get', return_value=mock_resp_plural):
    fetched = client.fetch_user('testuser')
    assert fetched is not None and fetched['username'] == 'testuser'
    
    # Test bulk pull_users
    imported_count = client.pull_users(db)
    assert imported_count == 1
    assert db.username_taken('testuser') is True
    assert db.authenticate_user('testuser', 'CloudPass123!') is not None

# ----------------- 2. Temperature Stability -----------------
from config import Config
Config.TEMPERATURE_OFFSET = 0.0
Config.TEMPERATURE_GAIN = 1.0

sm = SensorManager()
sm.simulate = True
progress_events = []

def on_progress(p):
    progress_events.append(p)

temp, reason = sm.read_temperature_stable(progress=on_progress)
assert reason is None, f"Simulated temperature failed: {reason}"
assert 35.0 <= temp <= 38.5, f"Temperature out of range: {temp}"
assert len(progress_events) >= 2, "Progress callback not invoked"
assert progress_events[-1][1] == 'stable'

# Test convergence with mock hardware
sm_mock = SensorManager()
sm_mock.simulate = False
class MockMLX:
    def __init__(self, vals):
        self._vals = iter(vals)
    @property
    def object_temperature(self):
        return next(self._vals)

# Forehead detected and settles within 0.3 C
sm_mock.mlx = MockMLX([24.0, 26.0, 32.0, 36.4, 36.5, 36.5, 36.4, 36.5, 36.4])
t_val, t_err = sm_mock.read_temperature_stable(timeout=2.0)
assert t_err is None, f"Mocked MLX failed to settle: {t_err}"
assert 36.3 <= t_val <= 36.6, f"Mocked MLX value unexpected: {t_val}"

# ----------------- 3. Pulse Buffer Ramp-up & Adaptive Peaks -----------------
# First 1-2 seconds of data must report 'settling', NOT 'weak signal'
short_red = [100000] * (MAX30102_RATE_HZ * 2)
short_ir = [100000] * (MAX30102_RATE_HZ * 2)
p, s, r_reason = pulse_quality(short_red, short_ir)
assert r_reason == 'settling', f"Short buffer must report 'settling', got {r_reason}"

# Adaptive peaks with a large motion spike
# 5 clean pulses of amplitude 1000, and one spike of 8000 at the start
signal = [0] * 300
signal[10] = 8000  # spike
for beat_pos in [60, 120, 180, 240]:
    signal[beat_pos] = 1200
    signal[beat_pos - 1] = 600
    signal[beat_pos + 1] = 600

peaks = _peaks(signal, rate=100)
assert len(peaks) >= 4, f"Adaptive peak detection missed beats due to spike: {peaks}"

# ----------------- 4. Recognized Standards & Tolerances -----------------
assert TEMPERATURE_AGREEMENT_C == 0.3, "Temperature agreement must match ASTM E1965-98 (0.3 C)"

# Verify Main app metrics
assert any(m[0] == 'BMI' for m in KioskApp.RESEARCH_METRICS), "BMI missing from RESEARCH_METRICS"
assert 'BMI' in KioskApp.VALIDATION_METRICS, "BMI missing from VALIDATION_METRICS"
assert KioskApp.VALIDATION_METRICS['Weight'][2] == 0.5, "Weight validation tolerance must be 0.5 kg (OIML R 76-1)"
assert KioskApp.VALIDATION_METRICS['Height'][2] == 1.0, "Height validation tolerance must be 1.0 cm (WHO TR 854)"
assert KioskApp.VALIDATION_METRICS['Temperature'][2] == 0.3, "Temp validation tolerance must be 0.3 C (ASTM E1965-98)"
assert KioskApp.VALIDATION_METRICS['Pulse'][2] == 5.0, "Pulse validation tolerance must be 5.0 bpm (ANSI/AAMI EC13)"

# Cleanup
if os.path.exists(tmp_db):
    os.remove(tmp_db)

print('test_new_features OK')
