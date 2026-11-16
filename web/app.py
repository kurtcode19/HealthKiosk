import os
from datetime import datetime, timedelta

import bcrypt
import jwt
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request
from flask_cors import CORS
from sqlalchemy import (Column, Integer, String, Float, DateTime, ForeignKey,
                        create_engine)
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

# --------------------------------------------------------------- config

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///platform.db')
JWT_SECRET = os.getenv('JWT_SECRET', 'change-me-jwt-secret')
JWT_EXPIRATION_HOURS = int(os.getenv('JWT_EXPIRATION_HOURS', '24'))
KIOSK_API_KEY = os.getenv('API_KEY', 'change-me-kiosk-api-key')

engine = create_engine(DATABASE_URL, connect_args={'check_same_thread': False}
                       if DATABASE_URL.startswith('sqlite') else {})
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

app = Flask(__name__)
CORS(app)

# ---------------------------------------------------------------- models

class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    birthdate = Column(String(10), nullable=False)
    gender = Column(String(10), nullable=False)
    role = Column(String(10), default='citizen')
    created_at = Column(DateTime, default=datetime.utcnow)


class HealthLog(Base):
    __tablename__ = 'health_logs'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    weight = Column(Float)
    height = Column(Float)
    bmi = Column(Float)
    temperature = Column(Float)
    pulse_rate = Column(Integer)
    spo2 = Column(Integer)
    systolic_bp = Column(Integer)
    diastolic_bp = Column(Integer)
    source = Column(String(10), default='kiosk')
    # Guest rows stay anonymous: no user, optional age band/gender for stats.
    is_guest = Column(Integer, default=0)
    age_group = Column(String(20))
    gender = Column(String(10))


class BhwNote(Base):
    """Private BHW notes about a citizen. Never exposed via citizen endpoints."""
    __tablename__ = 'bhw_notes'
    id = Column(Integer, primary_key=True)
    citizen_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    bhw_user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    note = Column(String(1000), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class ConsentAudit(Base):
    __tablename__ = 'consent_audit'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    consent_granted = Column(Integer, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    ip_address = Column(String(45))
    user_agent = Column(String(255))


class AccessAudit(Base):
    __tablename__ = 'access_audit_trail'
    id = Column(Integer, primary_key=True)
    bhw_user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    citizen_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    access_timestamp = Column(DateTime, default=datetime.utcnow)
    action_type = Column(String(50), nullable=False)
    ip_address = Column(String(45))


Base.metadata.create_all(engine)

# ---------------------------------------------------------------- helpers

def _hash(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _check(password, hashed):
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def _token_for(user):
    payload = {'sub': str(user.id), 'role': user.role,
               'exp': datetime.utcnow() + timedelta(hours=JWT_EXPIRATION_HOURS)}
    return jwt.encode(payload, JWT_SECRET, algorithm='HS256')


def _user_from_token(db, token):
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
        return db.get(User, int(payload['sub']))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def require_role(*roles):
    """Decorator factory: user injected as first arg, gated on JWT + role."""
    def decorator(fn):
        def wrapper(*args, **kwargs):
            auth = request.headers.get('Authorization', '')
            token = auth[7:] if auth.startswith('Bearer ') else None
            if not token:
                return jsonify(error='missing token'), 401
            db = SessionLocal()
            user = _user_from_token(db, token)
            db.close()
            if not user:
                return jsonify(error='invalid token'), 401
            if user.role not in roles:
                return jsonify(error='forbidden'), 403
            return fn(user, *args, **kwargs)
        wrapper.__name__ = fn.__name__
        return wrapper
    return decorator


def _serialize_user(u):
    return {'id': u.id, 'full_name': u.full_name, 'username': u.username,
            'birthdate': u.birthdate, 'gender': u.gender}


def _seed(db):
    """Demo accounts so the dashboards work on first boot."""
    if db.query(User).count() == 0:
        db.add_all([
            User(username='admin', password_hash=_hash('admin123'), full_name='Barangay Admin',
                 birthdate='1980-01-01', gender='other', role='admin'),
            User(username='bhw1', password_hash=_hash('bhw12345'), full_name='Maria Santos',
                 birthdate='1990-06-15', gender='female', role='bhw'),
            User(username='carl', password_hash=_hash('citizen123'), full_name='Carl Mendoza',
                 birthdate='1992-11-03', gender='male'),
        ])
        db.commit()


# ---------------------------------------------------------------- auth API

@app.route('/api/register', methods=['POST'])
def register():
    body = request.get_json(silent=True) or {}
    if not all(body.get(k) for k in ('full_name', 'username', 'password', 'birthdate', 'gender')):
        return jsonify(error='missing fields'), 400
    if len(body['password']) < 8:
        return jsonify(error='password too short (min 8)'), 400
    db = SessionLocal()
    try:
        if db.query(User).filter_by(username=body['username']).first():
            return jsonify(error='username taken'), 409
        user = User(username=body['username'], password_hash=_hash(body['password']),
                    full_name=body['full_name'], birthdate=body['birthdate'],
                    gender=body['gender'], role='citizen')
        db.add(user)
        db.commit()
        if body.get('consent_granted'):
            db.add(ConsentAudit(user_id=user.id, consent_granted=1,
                                ip_address=request.remote_addr,
                                user_agent=request.user_agent.string if request.user_agent else None))
            db.commit()
        return jsonify({'ok': True}), 201
    finally:
        db.close()


@app.route('/api/login', methods=['POST'])
def login():
    body = request.get_json(silent=True) or {}
    db = SessionLocal()
    user = db.query(User).filter_by(username=body.get('username', '')).first()
    if not user or not _check(body.get('password', ''), user.password_hash):
        db.close()
        return jsonify(error='invalid credentials'), 401
    token = _token_for(user)
    db.close()
    return jsonify({'token': token, 'role': user.role, 'full_name': user.full_name})


@app.route('/api/me', methods=['GET'])
@require_role('citizen', 'bhw', 'admin')
def me(user):
    return jsonify({'id': user.id, 'username': user.username, 'full_name': user.full_name,
                    'birthdate': user.birthdate, 'gender': user.gender, 'role': user.role,
                    'created_at': user.created_at.isoformat() if user.created_at else None})


# ------------------------------------------------------------------- logout

@app.route('/api/logout', methods=['POST'])
def logout():
    """JWTs are stateless; the client clears its stored token."""
    return jsonify({'ok': True})


# ---------------------------------------------------------------- citizen

@app.route('/api/citizen/consent-history', methods=['GET'])
@require_role('citizen')
def consent_history(user):
    db = SessionLocal()
    rows = (db.query(ConsentAudit).filter_by(user_id=user.id)
            .order_by(ConsentAudit.timestamp.desc()).limit(50).all())
    db.close()
    return jsonify({'history': [{'timestamp': r.timestamp.isoformat(),
                                 'action': 'granted' if r.consent_granted else 'revoked',
                                 'ip_address': r.ip_address} for r in rows]})


@app.route('/api/citizen/profile', methods=['PUT'])
@require_role('citizen')
def update_profile(user):
    body = request.get_json(silent=True) or {}
    full_name = (body.get('full_name') or '').strip()
    birthdate = (body.get('birthdate') or '').strip()
    gender = (body.get('gender') or '').strip()
    if not full_name:
        return jsonify(error='full name is required'), 400
    try:
        datetime.strptime(birthdate, '%Y-%m-%d')
    except ValueError:
        return jsonify(error='birthdate must be YYYY-MM-DD'), 400
    db = SessionLocal()
    u = db.get(User, user.id)
    u.full_name, u.birthdate, u.gender = full_name, birthdate, gender
    db.commit()
    db.close()
    return jsonify({'ok': True})


@app.route('/api/citizen/password', methods=['PUT'])
@require_role('citizen')
def citizen_password(user):
    body = request.get_json(silent=True) or {}
    cur, new = body.get('current_password', ''), body.get('new_password', '')
    db = SessionLocal()
    u = db.get(User, user.id)
    if not _check(cur, u.password_hash):
        db.close()
        return jsonify(error='current password is incorrect'), 403
    if len(new) < 8:
        db.close()
        return jsonify(error='new password too short (min 8)'), 400
    u.password_hash = _hash(new)
    db.commit()
    db.close()
    return jsonify({'ok': True})


# ---------------------------------------------------------------- citizen

@app.route('/api/consent', methods=['GET'])
@require_role('citizen')
def get_consent(user):
    db = SessionLocal()
    row = (db.query(ConsentAudit).filter_by(user_id=user.id)
           .order_by(ConsentAudit.timestamp.desc()).first())
    granted = bool(row and row.consent_granted)
    db.close()
    return jsonify({'consent_granted': granted})


@app.route('/api/consent', methods=['POST'])
@require_role('citizen')
def set_consent(user):
    granted = 1 if (request.get_json(silent=True) or {}).get('consent_granted') else 0
    db = SessionLocal()
    db.add(ConsentAudit(user_id=user.id, consent_granted=granted,
                        ip_address=request.remote_addr,
                        user_agent=request.headers.get('User-Agent', '')[:255]))
    db.commit()
    db.close()
    return jsonify({'consent_granted': granted})


@app.route('/api/health-data', methods=['GET'])
@require_role('citizen')
def my_health_data(user):
    db = SessionLocal()
    logs = db.query(HealthLog).filter_by(user_id=user.id)
    logs = logs.order_by(HealthLog.timestamp.desc()).limit(500).all()
    db.close()
    fields = ('weight', 'height', 'bmi', 'temperature', 'pulse_rate',
              'spo2', 'systolic_bp', 'diastolic_bp')
    return jsonify({'logs': [{'id': l.id, 'timestamp': l.timestamp.isoformat(),
                              **{k: getattr(l, k) for k in fields}} for l in logs]})


# ---------------------------------------------------------------- kiosk ingest

@app.route('/api/kiosk/guest-data', methods=['POST'])
def kiosk_guest_data():
    """Bulk ingest of anonymous guest rows: no user_id, no identifiable data."""
    if request.headers.get('X-API-Key') != KIOSK_API_KEY:
        return jsonify(error='bad api key'), 401
    body = request.get_json(silent=True) or {}
    rows = body.get('guests') or []
    db = SessionLocal()
    fields = ('weight', 'height', 'bmi', 'temperature', 'pulse_rate',
              'spo2', 'systolic_bp', 'diastolic_bp')
    for r in rows:
        db.add(HealthLog(user_id=None, is_guest=1,
                         age_group=r.get('age_group'), gender=r.get('gender'),
                         **{k: r.get(k) for k in fields}))
    db.commit()
    added = len(rows)
    db.close()
    return jsonify({'ok': True, 'added': added}), 201


# ------------------------------------------------------------------ bhw

def _classify_bmi(v):
    if v is None:
        return None
    return ('Underweight' if v < 18.5 else 'Normal' if v < 25
            else 'Overweight' if v < 30 else 'Obese')


def _classify_bp(s, d):
    if s is None or d is None:
        return None
    if s >= 180 or d >= 120:
        return 'Crisis'
    if s >= 140 or d >= 90:
        return 'Stage 2'
    if s >= 130 or d >= 80:
        return 'Stage 1'
    if s >= 120:
        return 'Elevated'
    return 'Normal'


def _classify_spo2(v):
    if v is None:
        return None
    return ('Critical' if v < 90 else 'Low' if v < 95 else 'Normal')


def _is_alert(l):
    """A reading flags as an alert on fever, BP stage 1+, or SpO2 <= 90."""
    return bool(l.temperature is not None and l.temperature >= 37.9
                or l.systolic_bp is not None and l.systolic_bp >= 130
                or l.diastolic_bp is not None and l.diastolic_bp >= 80
                or l.spo2 is not None and l.spo2 <= 90)


# ------------------------------------------------------------- kiosk upload

@app.route('/api/kiosk/user', methods=['POST'])
def kiosk_provision_user():
    """Kiosk creates its citizens in the cloud so uploads + portal login work.
    password_hash passes through (bcrypt, hashed at the kiosk) - never plaintext."""
    if request.headers.get('X-API-Key') != KIOSK_API_KEY:
        return jsonify(error='bad api key'), 401
    body = request.get_json(silent=True) or {}
    if not body.get('username'):
        return jsonify(error='missing username'), 400
    db = SessionLocal()
    exists = db.query(User).filter_by(username=body['username']).first()
    if exists:
        db.close()
        return jsonify({'ok': True, 'existed': True})
    pw = body.get('password_hash') or _hash(os.urandom(16).hex())
    user = User(username=body['username'], password_hash=pw,
                full_name=body.get('full_name', body['username']),
                birthdate=body.get('birthdate', '2000-01-01'),
                gender=body.get('gender', 'other'), role='citizen')
    db.add(user)
    db.commit()
    log_id = user.id
    db.close()
    return jsonify({'ok': True, 'existed': False, 'id': log_id}), 201

@app.route('/api/kiosk/users', methods=['GET'])
def kiosk_get_users():
    """List or search users for kiosk sync (matches Render production API)."""
    if request.headers.get('X-API-Key') != KIOSK_API_KEY:
        return jsonify(error='bad api key'), 401
    username = request.args.get('username')
    db = SessionLocal()
    query = db.query(User).filter(User.role == 'citizen')
    if username:
        query = query.filter(User.username.ilike(username.strip()))
    users = query.all()
    user_list = [{
        'id': u.id,
        'username': u.username,
        'password_hash': u.password_hash,
        'full_name': u.full_name,
        'birthdate': u.birthdate,
        'gender': u.gender,
        'role': u.role,
        'updated_at': u.created_at.isoformat() if u.created_at else None
    } for u in users]
    db.close()
    return jsonify({'server_time': datetime.utcnow().isoformat(), 'users': user_list})


@app.route('/api/kiosk/user/<username>', methods=['GET'])
def kiosk_get_user(username):
    """Kiosk queries citizen credentials and profile so web-registered accounts can log in."""
    if request.headers.get('X-API-Key') != KIOSK_API_KEY:
        return jsonify(error='bad api key'), 401
    db = SessionLocal()
    user = db.query(User).filter_by(username=username).first()
    if not user:
        db.close()
        return jsonify(error='user not found'), 404
    user_data = {
        'id': user.id,
        'username': user.username,
        'password_hash': user.password_hash,
        'full_name': user.full_name,
        'birthdate': user.birthdate,
        'gender': user.gender,
        'role': user.role,
    }
    db.close()
    return jsonify({'ok': True, 'user': user_data})

@app.route('/api/kiosk/health-data', methods=['POST'])
def kiosk_upload():
    if request.headers.get('X-API-Key') != KIOSK_API_KEY:
        return jsonify(error='bad api key'), 401
    body = request.get_json(silent=True) or {}
    db = SessionLocal()
    user = db.query(User).filter_by(username=body.get('username')).first()
    if not user:
        db.close()
        return jsonify(error='unknown user'), 404
    log = HealthLog(user_id=user.id, weight=body.get('weight'), height=body.get('height'),
                    bmi=body.get('bmi'), temperature=body.get('temperature'),
                    pulse_rate=body.get('pulse_rate'), spo2=body.get('spo2'),
                    systolic_bp=body.get('systolic_bp'), diastolic_bp=body.get('diastolic_bp'),
                    source=body.get('source', 'kiosk'))
    db.add(log)
    db.commit()
    log_id = log.id
    db.close()
    return jsonify({'ok': True, 'id': log_id}), 201


@app.route('/api/kiosk/consent', methods=['POST'])
def kiosk_set_consent():
    """Kiosk updates citizen consent so BHWs can view records (X-API-Key authenticated)."""
    if request.headers.get('X-API-Key') != KIOSK_API_KEY:
        return jsonify(error='bad api key'), 401
    body = request.get_json(silent=True) or {}
    username = body.get('username')
    if not username:
        return jsonify(error='missing username'), 400
    db = SessionLocal()
    user = db.query(User).filter_by(username=username).first()
    if not user:
        db.close()
        return jsonify(error='unknown user'), 404
    granted = 1 if body.get('consent_granted') else 0
    db.add(ConsentAudit(user_id=user.id, consent_granted=granted,
                        ip_address=request.remote_addr,
                        user_agent='HealthKiosk-API'))
    db.commit()
    db.close()
    return jsonify({'ok': True, 'consent_granted': bool(granted)}), 200


# -------------------------------------------------------------------- bhw

def _has_consent(db, user_id):
    row = (db.query(ConsentAudit).filter_by(user_id=user_id)
           .order_by(ConsentAudit.timestamp.desc()).first())
    return bool(row and row.consent_granted)


@app.route('/api/bhw/dashboard', methods=['GET'])
@require_role('bhw', 'admin')
def bhw_dashboard(bhw):
    """Aggregate, anonymized community analytics. Returns totals/distributions
    only - never individual rows - so anonymous data can be shown publicly."""
    days = request.args.get('days', '30', type=str)
    db = SessionLocal()
    total_measurements = db.query(HealthLog).count()
    users = db.query(User).count()
    consented = 0
    latest = {}
    for r in db.query(ConsentAudit).order_by(ConsentAudit.timestamp.asc()).all():
        latest[r.user_id] = r.consent_granted
    consented = sum(1 for v in latest.values() if v)
    guest_measurements = db.query(HealthLog).filter(HealthLog.is_guest == 1).count()

    logs = db.query(HealthLog).all()  # capstone scale: classify in python
    window = None
    if days != 'all':
        try:
            window = datetime.utcnow() - timedelta(days=int(days))
        except ValueError:
            window = datetime.utcnow() - timedelta(days=30)
    recent = [l for l in logs if window is None or (l.timestamp and l.timestamp >= window)]

    alerts = sum(1 for l in recent if _is_alert(l))
    dists = {'bmi': {}, 'bp': {}, 'spo2': {}}
    fever_by_day = {}
    for l in recent:
        c = _classify_bmi(l.bmi)
        if c:
            dists['bmi'][c] = dists['bmi'].get(c, 0) + 1
        c = _classify_bp(l.systolic_bp, l.diastolic_bp)
        if c:
            dists['bp'][c] = dists['bp'].get(c, 0) + 1
        c = _classify_spo2(l.spo2)
        if c:
            dists['spo2'][c] = dists['spo2'].get(c, 0) + 1
        if l.temperature is not None and l.temperature >= 37.9 and l.timestamp:
            day = l.timestamp.strftime('%Y-%m-%d')
            fever_by_day[day] = fever_by_day.get(day, 0) + 1

    # Top health concerns, most numerous first.
    concerns = [
        ('Stage 2 Hypertension', sum(1 for l in recent if _classify_bp(l.systolic_bp, l.diastolic_bp) == 'Stage 2')),
        ('Hypertensive Crisis BP', sum(1 for l in recent if _classify_bp(l.systolic_bp, l.diastolic_bp) == 'Crisis')),
        ('High Fever', sum(1 for l in recent if l.temperature is not None and l.temperature >= 37.9)),
        ('Low SpO2', sum(1 for l in recent if l.spo2 is not None and l.spo2 < 90)),
        ('Obesity (BMI 30+)', sum(1 for l in recent if _classify_bmi(l.bmi) == 'Obese')),
        ('Underweight', sum(1 for l in recent if _classify_bmi(l.bmi) == 'Underweight')),
    ]
    db.close()
    return jsonify({
        'totals': {
            'measurements': total_measurements,
            'users': users,
            'consent_grants': consented,
            'guest_measurements': guest_measurements,
            'alerts': alerts,
        },
        'distributions': dists,
        'fever_trend': sorted(fever_by_day.items()),
        'top_concerns': [[name, n] for name, n in concerns if n > 0],
    })


@app.route('/api/bhw/citizens', methods=['GET'])
@require_role('bhw', 'admin')
def bhw_search_citizens(bhw):
    """Every citizen is listed so BHWs can see who has NOT consented - the
    consent badge blocks their records, and the gate is enforced server-side."""
    q = (request.args.get('search', '', type=str) or '').strip().lower()
    db = SessionLocal()
    out = []
    for u in db.query(User).filter(User.role == 'citizen').all():
        if q and q not in u.full_name.lower() and q not in u.username.lower():
            continue
        last = (db.query(HealthLog.timestamp).filter(HealthLog.user_id == u.id)
                .order_by(HealthLog.timestamp.desc()).first())
        out.append({'id': u.id, 'full_name': u.full_name, 'username': u.username,
                    'birthdate': u.birthdate, 'gender': u.gender,
                    'last_measurement': last[0].isoformat() if last else None,
                    'consent': _has_consent(db, u.id)})
    db.close()
    return jsonify({'citizens': out})


@app.route('/api/admin/citizens', methods=['GET'])
@require_role('bhw', 'admin')
def list_citizens(bhw):
    """Only citizens who granted consent appear here (consent gate)."""
    db = SessionLocal()
    citizens = db.query(User).filter_by(role='citizen').all()
    rows = [u for u in citizens if _has_consent(db, u.id)]
    db.close()
    return jsonify({'citizens': [_serialize_user(u) for u in rows]})


def _citizen_health_impl(user, citizen_id):
    """BHW sees one citizen's data only with consent; every view is audited."""
    db = SessionLocal()
    if not _has_consent(db, citizen_id):
        db.close()
        return jsonify(error='citizen has not granted consent'), 403
    citizen = db.get(User, citizen_id)
    if not citizen:
        db.close()
        return jsonify(error='unknown citizen'), 404
    consent_ts = (db.query(ConsentAudit).filter_by(user_id=citizen_id)
                  .order_by(ConsentAudit.timestamp.desc()).first())
    # Snapshot everything into plain dicts before commit() expires the ORM objects.
    profile = {'id': citizen.id, 'full_name': citizen.full_name,
               'username': citizen.username, 'birthdate': citizen.birthdate,
               'gender': citizen.gender}
    consent = {'granted': True,
               'timestamp': consent_ts.timestamp.isoformat() if consent_ts else None}
    logs = (db.query(HealthLog).filter_by(user_id=citizen_id)
            .order_by(HealthLog.timestamp.desc()).limit(500).all())
    result = [{'timestamp': l.timestamp.isoformat(), 'weight': l.weight,
               'height': l.height, 'bmi': l.bmi, 'temperature': l.temperature,
               'pulse_rate': l.pulse_rate, 'spo2': l.spo2,
               'systolic_bp': l.systolic_bp, 'diastolic_bp': l.diastolic_bp}
              for l in logs]
    db.add(AccessAudit(bhw_user_id=user.id, citizen_id=citizen_id,
                       action_type='view_health_data', ip_address=request.remote_addr))
    db.commit()
    db.close()
    return jsonify({'citizen': profile, 'consent': consent, 'logs': result})


@app.route('/api/admin/citizens/<int:citizen_id>/health', methods=['GET'])
@require_role('bhw', 'admin')
def citizen_health(user, citizen_id):
    return _citizen_health_impl(user, citizen_id)


@app.route('/api/bhw/citizen/<int:citizen_id>/health-logs', methods=['GET'])
@require_role('bhw', 'admin')
def bhw_citizen_health(user, citizen_id):
    return _citizen_health_impl(user, citizen_id)


@app.route('/api/bhw/citizen/<int:citizen_id>/notes', methods=['GET', 'POST'])
@require_role('bhw', 'admin')
def citizen_notes(user, citizen_id):
    """Private BHW notes. Consent-gated and never shown in citizen endpoints."""
    db = SessionLocal()
    if not _has_consent(db, citizen_id):
        db.close()
        return jsonify(error='citizen has not granted consent'), 403
    if request.method == 'POST':
        body = request.get_json(silent=True) or {}
        note = (body.get('note') or '').strip()
        if not note:
            db.close()
            return jsonify(error='note is empty'), 400
        db.add(BhwNote(citizen_id=citizen_id, bhw_user_id=user.id, note=note[:1000]))
    notes = (db.query(BhwNote).filter_by(citizen_id=citizen_id)
             .order_by(BhwNote.created_at.desc()).limit(50).all())
    authors = {u.id: u.full_name for u in db.query(User).filter(User.role.in_(['bhw', 'admin']))}
    # Snapshot before commit() — ORM objects expire on commit.
    out = [{'note': n.note, 'bhw': authors.get(n.bhw_user_id, 'BHW'),
            'timestamp': n.created_at.isoformat()} for n in notes]
    db.add(AccessAudit(bhw_user_id=user.id, citizen_id=citizen_id,
                       action_type='add_note' if request.method == 'POST' else 'view_notes',
                       ip_address=request.remote_addr))
    db.commit()
    db.close()
    return jsonify({'notes': out})


@app.route('/api/bhw/citizen/<int:citizen_id>/refer', methods=['POST'])
@require_role('bhw', 'admin')
def citizen_refer(bhw, citizen_id):
    """Log a referral to the Rural Health Unit (append-only audit action)."""
    db = SessionLocal()
    body = request.get_json(silent=True) or {}
    db.add(AccessAudit(bhw_user_id=bhw.id, citizen_id=citizen_id,
                       action_type='refer_to_rhu', ip_address=request.remote_addr))
    if (body.get('note') or '').strip():
        db.add(BhwNote(citizen_id=citizen_id, bhw_user_id=bhw.id,
                       note='Referral to RHU: ' + body['note'].strip()[:900]))
    db.commit()
    db.close()
    return jsonify({'ok': True}), 201


def _audit_impl(user):
    """Append-only access trail. Filters: ?from=YYYY-MM-DD&to=...&bhw=name."""
    db = SessionLocal()
    q = db.query(AccessAudit)
    frm, to = request.args.get('from'), request.args.get('to')
    if frm:
        q = q.filter(AccessAudit.access_timestamp >= f'{frm} 00:00:00')
    if to:
        q = q.filter(AccessAudit.access_timestamp <= f'{to} 23:59:59')
    rows = q.order_by(AccessAudit.access_timestamp.desc()).limit(500).all()
    names = {u.id: u.full_name for u in db.query(User).all()}
    db.close()
    out = []
    bhw_filter = (request.args.get('bhw') or '').lower()
    for a in rows:
        bhw_name, citizen_name = names.get(a.bhw_user_id, '?'), names.get(a.citizen_id, '?')
        if bhw_filter and bhw_name.lower() != bhw_filter:
            continue
        out.append({'bhw': a.bhw_user_id, 'citizen': a.citizen_id,
                    'bhw_name': bhw_name, 'citizen_name': citizen_name,
                    'action': a.action_type, 'ip': a.ip_address,
                    'time': a.access_timestamp.isoformat()})
        if len(out) >= 500:
            break
    return jsonify({'audit': out})


@app.route('/api/admin/audit', methods=['GET'])
@require_role('bhw', 'admin')
def audit_trail(user):
    return _audit_impl(user)


@app.route('/api/bhw/audit-trail', methods=['GET'])
@require_role('bhw', 'admin')
def bhw_audit_trail(user):
    return _audit_impl(user)


# ----------------------------------------------------------------- reports

@app.route('/api/bhw/reports', methods=['GET'])
@require_role('bhw', 'admin')
def bhw_reports(user):
    """CSV downloads, or ?format=print for a browser-printable PDF view."""
    rtype = request.args.get('type', 'summary')
    frm, to = request.args.get('from'), request.args.get('to')
    db = SessionLocal()
    logs_q = db.query(HealthLog)
    if frm:
        logs_q = logs_q.filter(HealthLog.timestamp >= f'{frm} 00:00:00')
    if to:
        logs_q = logs_q.filter(HealthLog.timestamp <= f'{to} 23:59:59')
    logs = logs_q.order_by(HealthLog.timestamp).all()
    window_note = f'{frm or "start"} to {to or "now"}'

    # RA 10173: reports carry aggregates; only rows of consented citizens get names.
    consented = set()
    latest = {}
    for r in db.query(ConsentAudit).order_by(ConsentAudit.timestamp.asc()).all():
        latest[r.user_id] = bool(r.consent_granted)
    consented = {uid for uid, ok in latest.items() if ok}
    names = {u.id: u.full_name for u in db.query(User).all()}
    users = db.query(User).count()

    if rtype == 'consent':
        granted, denied = 0, 0
        for u in db.query(User).filter(User.role == 'citizen').all():
            granted += 1 if _has_consent(db, u.id) else 0
            denied += 0 if _has_consent(db, u.id) else 1
        data = [['category', 'count'], ['citizens_with_consent', granted],
                ['citizens_without_consent', denied], ['total_citizens', granted + denied]]
    elif rtype == 'audit':
        rows = db.query(AccessAudit).order_by(AccessAudit.access_timestamp.desc()).limit(1000).all()
        audit_names = {u.id: u.full_name for u in db.query(User).all()}
        if frm:
            rows = [r for r in rows if r.access_timestamp.isoformat()[:10] >= frm]
        if to:
            rows = [r for r in rows if r.access_timestamp.isoformat()[:10] <= to]
        data = [['time', 'bhw', 'citizen_accessed', 'action', 'ip']]
        data += [[r.access_timestamp.isoformat(), audit_names.get(r.bhw_user_id, '?'),
                  audit_names.get(r.citizen_id, '?'), r.action_type, r.ip_address] for r in rows]
    elif rtype == 'alerts':
        data = [['time', 'who', 'alert_type', 'value']]
        for l in logs:
            who = ('Guest (Anonymous)' if l.is_guest else
                   names.get(l.user_id, '') if l.user_id in consented else 'Withheld (no consent)')
            if l.temperature is not None and l.temperature >= 37.9:
                data.append([l.timestamp.isoformat(), who, 'High fever', l.temperature])
            if l.systolic_bp is not None and l.systolic_bp >= 130 or l.diastolic_bp is not None and l.diastolic_bp >= 80:
                data.append([l.timestamp.isoformat(), who, 'Blood pressure',
                             f'{l.systolic_bp}/{l.diastolic_bp}'])
            if l.spo2 is not None and l.spo2 <= 90:
                data.append([l.timestamp.isoformat(), who, 'Low SpO2', l.spo2])
    else:  # summary
        alerts = sum(1 for l in logs if _is_alert(l))
        data = [['metric', 'value'],
                ['period', window_note],
                ['total_measurements', len(logs)],
                ['unique_registered_users', users],
                ['citizens_with_consent', len(consented)],
                ['guest_measurements', sum(1 for l in logs if l.is_guest)],
                ['alerts', alerts],
                ['underweight_bmi', sum(1 for l in logs if _classify_bmi(l.bmi) == 'Underweight')],
                ['normal_bmi', sum(1 for l in logs if _classify_bmi(l.bmi) == 'Normal')],
                ['overweight_bmi', sum(1 for l in logs if _classify_bmi(l.bmi) == 'Overweight')],
                ['obese_bmi', sum(1 for l in logs if _classify_bmi(l.bmi) == 'Obese')],
                ['hypertension_stage2', sum(1 for l in logs
                                            if _classify_bp(l.systolic_bp, l.diastolic_bp) == 'Stage 2')],
                ['bp_crisis', sum(1 for l in logs
                                  if _classify_bp(l.systolic_bp, l.diastolic_bp) == 'Crisis')]]
    db.close()

    if request.args.get('format') == 'print':
        head, *rows = data
        tr = ''.join('<tr>' + ''.join(f'<td>{v}</td>' for v in r) + '</tr>' for r in rows)
        return (f'''<!DOCTYPE html><html><head><meta charset="utf-8">
<title>{rtype} report</title><style>body{{font-family:Arial;max-width:800px;margin:40px auto}}
h1{{font-size:1.3rem}}table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #cbd5e1;padding:8px;text-align:left}}
th{{background:#e2e8f0}}@media print{{button{{display:none}}}}</style></head>
<body><h1>Smart Barangay Health Kiosk - {rtype} report</h1>
<p>Period: {window_note}<br>Generated: {datetime.utcnow().isoformat()}</p>
<table><thead><tr>{''.join(f'<th>{h}</th>' for h in head)}</tr></thead><tbody>{tr}</tbody></table>
<button onclick="window.print()">Save as PDF (Print)</button></body></html>''')

    import csv as _csv
    import io as _io
    buf = _io.StringIO()
    _csv.writer(buf).writerows(data)
    return Response(buf.getvalue(), mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename={rtype}_report.csv'})


# ---------------------------------------------------------------- pages

@app.route('/')
@app.route('/<path:page>')
def spa(page='index.html'):
    """One-page-app static site: web/static/{index,citizen/*,bhw/*,css,js}."""
    return app.send_static_file(page)


if __name__ == '__main__':
    with SessionLocal() as db:
        _seed(db)
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', '5000')), debug=False)