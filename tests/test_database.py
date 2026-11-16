"""SQLite persistence tests (register/login/logs/consent/sync)."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database_manager import DatabaseManager

DB = os.path.join(tempfile.gettempdir(), 'hk_test.db')
if os.path.exists(DB):
    os.remove(DB)
db = DatabaseManager(DB)

assert db.register_user('alice', 'alicepw123', 'Alice Cruz', '1990-04-12', 'female')
assert not db.register_user('alice', 'pw3456789', 'Dup', '1990-04-12', 'female'), 'duplicate username allowed'

alice = db.authenticate_user('alice', 'alicepw123')
assert alice and alice['role'] == 'citizen'
assert db.authenticate_user('alice', 'wrong') is None
assert db.get_user(alice['id'])['full_name'] == 'Alice Cruz'

db.save_health_log(alice['id'], weight=62.0, height=158.0, bmi=24.8, temperature=36.6,
                   pulse_rate=75, spo2=98, systolic_bp=118, diastolic_bp=78)
logs = db.get_user_health_logs(alice['id'])
assert len(logs) == 1 and logs[0]['bmi'] == 24.8 and logs[0]['synced'] == 0

assert db.get_consent(alice['id']) is False
db.set_consent(alice['id'], True)
assert db.get_consent(alice['id']) is True

db.log_access(alice['id'], alice['id'], 'view')

sid = db.create_session(alice['id'])
db.end_session(sid, 1)

assert len(db.get_unsynced_logs()) == 1
db.mark_synced(logs[0]['id'])
assert len(db.get_unsynced_logs()) == 0

# Guest mode: anonymous, never a user log, never synced, counted in aggregate.
gid = db.save_guest_measurement({'weight': 70.0, 'bmi': 24.0},
                                age_group='31-45', gender='male')
assert isinstance(gid, int)
assert len(db.get_user_health_logs(alice['id'])) == 1, 'guest leaked into user logs'
assert len(db.get_unsynced_logs()) == 0, 'guest leaked into sync queue'
agg = db.get_guest_aggregate()
assert agg['totals']['n'] == 1 and agg['by_group'][0]['age_group'] == '31-45'

# Calibration history and validation trials survive in the same DB.
cal_id = db.save_calibration('Weight', 'linear_fit', {'slope': 40000.0},
                             points=3, note='certified masses')
assert isinstance(cal_id, int)
history = db.get_calibration_history()
assert len(history) == 1 and history[0]['sensor'] == 'Weight'
assert '"slope": 40000.0' in history[0]['params']

db.save_validation_trial('weight', 60.0, 60.1)
db.save_validation_trial('weight', 60.0, 59.7)
trials = db.get_validation_trials('weight')
assert len(trials) == 2
assert abs(trials[0]['error'] - (-0.3)) < 1e-9, 'error is kiosk - reference'
db.save_validation_trial('temperature', 36.6, 36.7)
assert len(db.get_validation_trials()) == 3
db.clear_validation_trials('weight')
assert db.get_validation_trials('weight') == []
assert len(db.get_validation_trials('temperature')) == 1

# Research trials: multi-metric, subject IDs, persistent
assert db.get_next_subject_id() == 'SUBJ-001'
db.save_research_trial('SUBJ-001', 'Weight', 70.2, 70.0, notes='Seca scale')
db.save_research_trial('SUBJ-001', 'Systolic BP', 122, 120, notes='Manual cuff')
assert db.get_next_subject_id() == 'SUBJ-002'
rt = db.get_research_trials('SUBJ-001')
assert len(rt) == 2

os.remove(DB)
print('test_database OK')