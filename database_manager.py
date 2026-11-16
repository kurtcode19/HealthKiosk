import sqlite3
import bcrypt
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    birthdate TEXT NOT NULL,
    gender TEXT NOT NULL,
    role TEXT DEFAULT 'citizen',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    last_login TEXT,
    synced INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS health_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
    weight REAL, height REAL, bmi REAL, temperature REAL,
    pulse_rate INTEGER, spo2 INTEGER,
    systolic_bp INTEGER, diastolic_bp INTEGER,
    source TEXT DEFAULT 'kiosk',
    synced INTEGER DEFAULT 0,
    is_guest INTEGER DEFAULT 0,
    age_group TEXT,
    gender TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS consent_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    consent_granted INTEGER NOT NULL,
    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
    ip_address TEXT,
    user_agent TEXT,
    synced INTEGER DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS access_audit_trail (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bhw_user_id INTEGER NOT NULL,
    citizen_id INTEGER NOT NULL,
    access_timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
    action_type TEXT NOT NULL,
    ip_address TEXT,
    FOREIGN KEY (bhw_user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (citizen_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS kiosk_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    start_time TEXT DEFAULT CURRENT_TIMESTAMP,
    end_time TEXT,
    measurements_taken INTEGER DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS calibration_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
    sensor TEXT NOT NULL,
    kind TEXT NOT NULL,
    points INTEGER DEFAULT 0,
    params TEXT,
    note TEXT
);

CREATE TABLE IF NOT EXISTS validation_trials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
    metric TEXT NOT NULL,
    reference REAL NOT NULL,
    kiosk REAL NOT NULL,
    error REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS research_trials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
    subject_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    kiosk_value REAL NOT NULL,
    reference_value REAL NOT NULL,
    error REAL NOT NULL,
    notes TEXT
);
"""


def migrate_add_guest_columns(conn):
    """Idempotent migration for Guest Mode and user sync status.

    Adds is_guest/age_group/gender and, on legacy DBs, rebuilds the table so
    user_id can be NULL (SQLite can't drop NOT NULL with ALTER). Safe to run
    on every startup; does nothing once the table already matches.
    """
    user_cols = {row[1]: row for row in conn.execute('PRAGMA table_info(users)')}
    if user_cols and 'synced' not in user_cols:
        conn.execute('ALTER TABLE users ADD COLUMN synced INTEGER DEFAULT 0')

    consent_cols = {row[1]: row for row in conn.execute('PRAGMA table_info(consent_audit)')}
    if consent_cols and 'synced' not in consent_cols:
        conn.execute('ALTER TABLE consent_audit ADD COLUMN synced INTEGER DEFAULT 0')

    cols = {row[1]: row for row in conn.execute('PRAGMA table_info(health_logs)')}
    if not cols:
        return

    for name, ddl in (('is_guest', 'INTEGER DEFAULT 0'),
                      ('age_group', 'TEXT'),
                      ('gender', 'TEXT')):
        if name not in cols:
            conn.execute(f'ALTER TABLE health_logs ADD COLUMN {name} {ddl}')

    if cols['user_id'][3]:  # notnull flag == 1 on the old schema
        conn.executescript("""
            CREATE TABLE health_logs_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                weight REAL, height REAL, bmi REAL, temperature REAL,
                pulse_rate INTEGER, spo2 INTEGER,
                systolic_bp INTEGER, diastolic_bp INTEGER,
                source TEXT DEFAULT 'kiosk',
                synced INTEGER DEFAULT 0,
                is_guest INTEGER DEFAULT 0,
                age_group TEXT,
                gender TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            INSERT INTO health_logs_new (id, user_id, timestamp, weight, height, bmi,
                temperature, pulse_rate, spo2, systolic_bp, diastolic_bp, source,
                synced, is_guest, age_group, gender)
            SELECT id, user_id, timestamp, weight, height, bmi, temperature, pulse_rate,
                spo2, systolic_bp, diastolic_bp, source, synced,
                COALESCE(is_guest, 0), age_group, gender FROM health_logs;
            DROP TABLE health_logs;
            ALTER TABLE health_logs_new RENAME TO health_logs;
        """)


class DatabaseManager:
    """Local SQLite store. Offline-first: writes land here, syncs go up later."""

    def __init__(self, db_path='kiosk_data.db'):
        self.db_path = db_path
        self._init_database()

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON')
        return conn

    def _init_database(self):
        conn = self._connect()
        conn.executescript(SCHEMA)
        migrate_add_guest_columns(conn)
        conn.commit()
        conn.close()

    # -------------------------------------------------------------- users

    def register_user(self, username, password, full_name, birthdate, gender, role='citizen'):
        """Register a new user. Returns True on success, False if username taken."""
        password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        conn = self._connect()
        try:
            conn.execute(
                'INSERT INTO users (username, password_hash, full_name, birthdate, gender, role) '
                'VALUES (?, ?, ?, ?, ?, ?)',
                (username, password_hash, full_name, birthdate, gender, role))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()

    def authenticate_user(self, username, password):
        """Return user dict on success, None otherwise. Updates last_login."""
        conn = self._connect()
        user = conn.execute('SELECT * FROM users WHERE username = ? COLLATE NOCASE', (username.strip(),)).fetchone()
        if user:
            pw_hash = user['password_hash']
            if isinstance(pw_hash, str):
                pw_hash = pw_hash.encode('utf-8')
            elif isinstance(pw_hash, memoryview):
                pw_hash = pw_hash.tobytes()
            if bcrypt.checkpw(password.encode('utf-8'), pw_hash):
                conn.execute('UPDATE users SET last_login = ? WHERE id = ?',
                             (datetime.now().isoformat(), user['id']))
                conn.commit()
                conn.close()
                return dict(user)
        conn.close()
        return None

    def import_user(self, username, password_hash, full_name, birthdate, gender, role='citizen', synced=1):
        """Import or update an existing cloud user with pre-hashed bcrypt credentials."""
        if isinstance(password_hash, (bytes, memoryview)):
            password_hash = bytes(password_hash).decode('utf-8')
        conn = self._connect()
        try:
            row = conn.execute('SELECT id FROM users WHERE username = ? COLLATE NOCASE', (username.strip(),)).fetchone()
            if row:
                conn.execute(
                    'UPDATE users SET password_hash = ?, full_name = ?, birthdate = ?, '
                    'gender = ?, role = ?, synced = ? WHERE id = ?',
                    (password_hash, full_name, birthdate, gender, role, synced, row['id']))
            else:
                conn.execute(
                    'INSERT INTO users (username, password_hash, full_name, birthdate, gender, role, synced) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (username.strip(), password_hash, full_name, birthdate, gender, role, synced))
            conn.commit()
            return True
        except Exception:
            return False
        finally:
            conn.close()

    def username_taken(self, username):
        """True when the username already exists (checked on step 1)."""
        conn = self._connect()
        row = conn.execute('SELECT 1 FROM users WHERE username = ? COLLATE NOCASE',
                           (username.strip(),)).fetchone()
        conn.close()
        return row is not None

    def get_user(self, user_id):
        conn = self._connect()
        user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
        conn.close()
        return dict(user) if user else None

    # -------------------------------------------------------- health logs

    def save_health_log(self, user_id, **kwargs):
        """Insert a health log. Fields not provided stay NULL."""
        conn = self._connect()
        conn.execute(
            'INSERT INTO health_logs (user_id, weight, height, bmi, temperature, '
            'pulse_rate, spo2, systolic_bp, diastolic_bp, source) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (user_id, kwargs.get('weight'), kwargs.get('height'), kwargs.get('bmi'),
             kwargs.get('temperature'), kwargs.get('pulse_rate'), kwargs.get('spo2'),
             kwargs.get('systolic_bp'), kwargs.get('diastolic_bp'),
             kwargs.get('source', 'kiosk')))
        conn.commit()
        conn.close()

    def get_user_health_logs(self, user_id, limit=20):
        conn = self._connect()
        rows = conn.execute(
            'SELECT * FROM health_logs WHERE user_id = ? ORDER BY timestamp DESC LIMIT ?',
            (user_id, limit)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def save_guest_measurement(self, measurements, age_group=None, gender=None):
        """Anonymous guest measurement: user_id NULL, is_guest=1. Returns log_id.

        No name/username/birthdate is stored - only the vitals and the optional
        age band / gender used for BHW aggregate statistics.
        """
        conn = self._connect()
        cur = conn.execute(
            'INSERT INTO health_logs (user_id, weight, height, bmi, temperature, '
            'pulse_rate, spo2, systolic_bp, diastolic_bp, source, is_guest, '
            'age_group, gender) '
            'VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)',
            (measurements.get('weight'), measurements.get('height'),
             measurements.get('bmi'), measurements.get('temperature'),
             measurements.get('pulse_rate'), measurements.get('spo2'),
             measurements.get('systolic_bp'), measurements.get('diastolic_bp'),
             measurements.get('source', 'kiosk'), age_group, gender))
        conn.commit()
        log_id = cur.lastrowid
        conn.close()
        return log_id

    def get_guest_aggregate(self):
        """Anonymized BHW community stats: counts/averages only, never rows."""
        conn = self._connect()
        totals = dict(conn.execute(
            'SELECT COUNT(*) AS n, AVG(bmi) AS avg_bmi, AVG(temperature) AS avg_temp, '
            'AVG(pulse_rate) AS avg_pulse, AVG(spo2) AS avg_spo2, '
            'AVG(systolic_bp) AS avg_systolic, AVG(diastolic_bp) AS avg_diastolic '
            'FROM health_logs WHERE is_guest = 1').fetchone())
        groups = [dict(r) for r in conn.execute(
            'SELECT age_group, gender, COUNT(*) AS n FROM health_logs '
            'WHERE is_guest = 1 GROUP BY age_group, gender').fetchall()]
        conn.close()
        return {'totals': totals, 'by_group': groups}

    def get_unsynced_logs(self, limit=100):
        # Guest rows stay on the kiosk: they are aggregate-only and must never
        # be uploaded as an individual citizen record.
        conn = self._connect()
        rows = conn.execute(
            'SELECT * FROM health_logs WHERE synced = 0 AND is_guest = 0 '
            'ORDER BY timestamp LIMIT ?',
            (limit,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_unsynced_guest_logs(self, limit=100):
        """Anonymous guest rows for aggregate upload (no user_id, no PII)."""
        conn = self._connect()
        rows = conn.execute(
            'SELECT * FROM health_logs WHERE synced = 0 AND is_guest = 1 '
            'ORDER BY timestamp LIMIT ?', (limit,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_username(self, user_id):
        conn = self._connect()
        row = conn.execute('SELECT username FROM users WHERE id = ?',
                           (user_id,)).fetchone()
        conn.close()
        return row['username'] if row else None

    def get_user_record(self, user_id):
        """Full user row (incl. bcrypt hash) for cloud provisioning."""
        conn = self._connect()
        row = conn.execute('SELECT username, full_name, birthdate, gender, role, '
                           'password_hash FROM users WHERE id = ?', (user_id,)).fetchone()
        conn.close()
        if not row:
            return None
        rec = dict(row)
        h = rec.get('password_hash')
        if isinstance(h, bytes):
            rec['password_hash'] = h.decode('utf-8')  # sqlite may store BLOB
        return rec

    def get_unsynced_users(self, limit=100):
        """Users registered on the kiosk that have not been pushed to the cloud yet."""
        conn = self._connect()
        rows = conn.execute(
            'SELECT id FROM users WHERE COALESCE(synced, 0) = 0 ORDER BY id LIMIT ?',
            (limit,)).fetchall()
        conn.close()
        return [r['id'] for r in rows]

    def mark_user_synced(self, user_id):
        conn = self._connect()
        conn.execute('UPDATE users SET synced = 1 WHERE id = ?', (user_id,))
        conn.commit()
        conn.close()

    def mark_synced(self, log_id):
        conn = self._connect()
        conn.execute('UPDATE health_logs SET synced = 1 WHERE id = ?', (log_id,))
        conn.commit()
        conn.close()

    # ------------------------------------------------------------ consent

    def set_consent(self, user_id, granted, ip_address=None, user_agent=None):
        conn = self._connect()
        cur = conn.execute(
            'INSERT INTO consent_audit (user_id, consent_granted, ip_address, user_agent, synced) '
            'VALUES (?, ?, ?, ?, 0)', (user_id, 1 if granted else 0, ip_address, user_agent))
        consent_id = cur.lastrowid
        conn.commit()
        conn.close()
        return consent_id

    def get_consent(self, user_id):
        conn = self._connect()
        row = conn.execute(
            'SELECT consent_granted FROM consent_audit WHERE user_id = ? '
            'ORDER BY timestamp DESC, id DESC LIMIT 1', (user_id,)).fetchone()
        conn.close()
        return bool(row['consent_granted']) if row else False

    def get_unsynced_consents(self):
        """Unsynced consent events joined with username for cloud synchronization."""
        conn = self._connect()
        rows = conn.execute(
            'SELECT c.id, c.user_id, c.consent_granted, c.timestamp, u.username '
            'FROM consent_audit c '
            'JOIN users u ON c.user_id = u.id '
            'WHERE c.synced = 0 OR c.synced IS NULL '
            'ORDER BY c.id ASC'
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def mark_consent_synced(self, consent_id):
        conn = self._connect()
        conn.execute('UPDATE consent_audit SET synced = 1 WHERE id = ?', (consent_id,))
        conn.commit()
        conn.close()

    # -------------------------------------------------------------- audit

    def log_access(self, bhw_user_id, citizen_id, action_type, ip_address=None):
        conn = self._connect()
        conn.execute(
            'INSERT INTO access_audit_trail (bhw_user_id, citizen_id, action_type, ip_address) '
            'VALUES (?, ?, ?, ?)', (bhw_user_id, citizen_id, action_type, ip_address))
        conn.commit()
        conn.close()

    # ----------------------------------------------------------- sessions

    def create_session(self, user_id):
        conn = self._connect()
        cur = conn.execute('INSERT INTO kiosk_sessions (user_id) VALUES (?)', (user_id,))
        conn.commit()
        session_id = cur.lastrowid
        conn.close()
        return session_id

    def end_session(self, session_id, measurements_taken):
        conn = self._connect()
        conn.execute(
            'UPDATE kiosk_sessions SET end_time = ?, measurements_taken = ? WHERE id = ?',
            (datetime.now().isoformat(), measurements_taken, session_id))
        conn.commit()
        conn.close()

    # --------------------------------------------------- calibration audit

    def save_calibration(self, sensor, kind, params=None, points=0, note=None):
        """Remember one calibration run so a technician can see/undo history."""
        import json
        conn = self._connect()
        cur = conn.execute(
            'INSERT INTO calibration_history (sensor, kind, points, params, note) '
            'VALUES (?, ?, ?, ?, ?)',
            (sensor, kind, points,
             json.dumps(params) if params is not None else None, note))
        conn.commit()
        cal_id = cur.lastrowid
        conn.close()
        return cal_id

    def get_calibration_history(self, limit=50):
        conn = self._connect()
        rows = conn.execute(
            'SELECT * FROM calibration_history ORDER BY id DESC LIMIT ?',
            (limit,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # --------------------------------------------------- validation trials

    def save_validation_trial(self, metric, reference, kiosk):
        """Store one paired reference/kiosk reading; error is kiosk - reference."""
        reference, kiosk = float(reference), float(kiosk)
        conn = self._connect()
        cur = conn.execute(
            'INSERT INTO validation_trials (metric, reference, kiosk, error) '
            'VALUES (?, ?, ?, ?)', (metric, reference, kiosk, kiosk - reference))
        conn.commit()
        trial_id = cur.lastrowid
        conn.close()
        return trial_id

    def get_validation_trials(self, metric=None, limit=500):
        conn = self._connect()
        if metric:
            rows = conn.execute(
                'SELECT * FROM validation_trials WHERE metric = ? '
                'ORDER BY id DESC LIMIT ?', (metric, limit)).fetchall()
        else:
            rows = conn.execute(
                'SELECT * FROM validation_trials ORDER BY id DESC LIMIT ?',
                (limit,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def clear_validation_trials(self, metric=None):
        conn = self._connect()
        if metric:
            conn.execute('DELETE FROM validation_trials WHERE metric = ?', (metric,))
        else:
            conn.execute('DELETE FROM validation_trials')
        conn.commit()
        conn.close()

    # --------------------------------------------------- research trials

    def save_research_trial(self, subject_id, metric, kiosk_value, reference_value=None, notes=None):
        """Store one research/benchmarking trial comparing kiosk to reference."""
        kiosk = float(kiosk_value)
        ref = float(reference_value) if reference_value is not None else 0.0
        err = (kiosk - ref) if reference_value is not None else 0.0
        conn = self._connect()
        cur = conn.execute(
            'INSERT INTO research_trials (subject_id, metric, kiosk_value, reference_value, error, notes) '
            'VALUES (?, ?, ?, ?, ?, ?)',
            (str(subject_id).strip(), str(metric).strip(), kiosk, ref, err, notes))
        conn.commit()
        trial_id = cur.lastrowid
        conn.close()
        return trial_id

    def get_research_trials(self, subject_id=None, metric=None, limit=2000):
        conn = self._connect()
        query = 'SELECT * FROM research_trials WHERE 1=1'
        params = []
        if subject_id:
            query += ' AND subject_id = ?'
            params.append(str(subject_id).strip())
        if metric:
            query += ' AND metric = ?'
            params.append(str(metric).strip())
        query += ' ORDER BY id DESC LIMIT ?'
        params.append(limit)
        rows = conn.execute(query, tuple(params)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_next_subject_id(self):
        conn = self._connect()
        row = conn.execute(
            "SELECT subject_id FROM research_trials WHERE subject_id LIKE 'SUBJ-%' "
            "ORDER BY id DESC LIMIT 1"
        ).fetchone()
        conn.close()
        if not row:
            return 'SUBJ-001'
        last_id = row[0]
        try:
            num = int(last_id.split('-')[-1])
            return f'SUBJ-{num + 1:03d}'
        except Exception:
            return 'SUBJ-001'

    def clear_research_trials(self):
        conn = self._connect()
        conn.execute('DELETE FROM research_trials')
        conn.commit()
        conn.close()


if __name__ == '__main__':
    # ponytail: self-check in a throwaway DB
    import tempfile, os
    db = DatabaseManager(db_path=os.path.join(tempfile.gettempdir(), 'hk_selftest.db'))
    assert db.register_user('tester', 'secret123', 'Test User', '2000-01-01', 'male')
    assert not db.register_user('tester', 'secret123', 'Dup', '2000-01-01', 'male')
    user = db.authenticate_user('tester', 'secret123')
    assert user and user['role'] == 'citizen'
    assert db.authenticate_user('tester', 'wrong') is None
    db.save_health_log(user['id'], weight=65.0, height=170.0, bmi=22.5)
    logs = db.get_user_health_logs(user['id'])
    assert len(logs) == 1 and logs[0]['bmi'] == 22.5
    # Guest rows: anonymous, not linked to any user, excluded from individual
    # queries and from cloud sync, but counted in the aggregate.
    gid = db.save_guest_measurement({'weight': 70.0, 'bmi': 24.0}, age_group='31-45', gender='male')
    assert isinstance(gid, int)
    assert len(db.get_user_health_logs(user['id'])) == 1, 'guest leaked into user logs'
    assert len(db.get_unsynced_logs()) == 1, 'guest leaked into sync queue'
    assert db.get_guest_aggregate()['totals']['n'] == 1
    db.set_consent(user['id'], True)
    assert db.get_consent(user['id']) is True
    db.log_access(user['id'], user['id'], 'view')
    sid = db.create_session(user['id'])
    db.end_session(sid, 1)
    db.save_calibration('Weight', 'linear_fit', {'slope': 40000.0}, points=2)
    assert db.get_calibration_history()[0]['sensor'] == 'Weight'
    db.save_validation_trial('weight', 60.0, 60.1)
    assert db.get_validation_trials('weight')[0]['error'] == 0.1
    print('DatabaseManager self-check OK')
    os.remove(os.path.join(tempfile.gettempdir(), 'hk_selftest.db'))