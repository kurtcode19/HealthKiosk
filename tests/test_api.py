"""API tests for the web backend (Flask test client, temp sqlite DB)."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ['DATABASE_URL'] = 'sqlite:///' + os.path.join(tempfile.gettempdir(), 'hk_api_test.db')
os.environ['JWT_SECRET'] = 'test-secret-0123456789abcdef0123456789abcdef'
os.environ['API_KEY'] = 'test-api-key'

TEST_DB = os.path.join(tempfile.gettempdir(), 'hk_api_test.db')
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)  # clean slate before the engine imports/creates it

import web.app as webapp
with webapp.SessionLocal() as db:
    webapp._seed(db)

app = webapp.app
app.testing = True
c = app.test_client()


def login(u, p):
    r = c.post('/api/login', json={'username': u, 'password': p})
    assert r.status_code == 200, r.data
    return {'Authorization': 'Bearer ' + r.get_json()['token']}


# citizen registers + logs in
r = c.post('/api/register', json={'full_name': 'Juan Test', 'username': 'juan',
                                  'password': 'juanpass123', 'birthdate': '1995-02-02',
                                  'gender': 'male'})
assert r.status_code == 201
carl = login('carl', 'citizen123')
bhw = login('bhw1', 'bhw12345')
admin = login('admin', 'admin123')

# kiosk upload with API key
r = c.post('/api/kiosk/health-data',
           json={'username': 'carl', 'weight': 70.0, 'height': 170.0, 'bmi': 24.2,
                 'temperature': 36.6, 'pulse_rate': 72, 'spo2': 98,
                 'systolic_bp': 120, 'diastolic_bp': 80},
           headers={'X-API-Key': 'test-api-key'})
assert r.status_code == 201
assert c.post('/api/kiosk/health-data', json={},
              headers={'X-API-Key': 'wrong'}).status_code == 401

# kiosk provisions a locally-registered user into the cloud (bcrypt hash passes)
import bcrypt as _bcrypt
pw_hash = _bcrypt.hashpw(b'kioskpass123', _bcrypt.gensalt()).decode()
r = c.post('/api/kiosk/user', json={'username': 'kiostest', 'password_hash': pw_hash,
                                    'full_name': 'Kiosk User', 'birthdate': '1985-05-05',
                                    'gender': 'female'}, headers={'X-API-Key': 'test-api-key'})
assert r.status_code == 201 and r.get_json()['existed'] is False
assert c.post('/api/login', json={'username': 'kiostest', 'password': 'kioskpass123'}).status_code == 200
assert c.post('/api/kiosk/user', json={'username': 'kiostest'},
              headers={'X-API-Key': 'test-api-key'}).get_json()['existed'] is True

# citizen sees own data
logs = c.get('/api/health-data', headers=carl).get_json()['logs']
assert len(logs) == 1 and logs[0]['bmi'] == 24.2

# BHW: consent gate blocks first...
assert c.get('/api/admin/citizens', headers=bhw).get_json()['citizens'] == []
assert c.get('/api/admin/citizens/3/health', headers=bhw).status_code == 403

# ...then the citizen grants consent and the BHW gains access
c.post('/api/consent', json={'consent_granted': True}, headers=carl)
assert any(x['id'] == 3 for x in
           c.get('/api/admin/citizens', headers=bhw).get_json()['citizens'])
assert c.get('/api/admin/citizens/3/health', headers=bhw).status_code == 200

# audit trail written on access, visible only to bhw/admin (citizen -> 403)
audit = c.get('/api/admin/audit', headers=admin).get_json()['audit']
assert any(a['action'] == 'view_health_data' for a in audit)
assert c.get('/api/admin/audit', headers=carl).status_code == 403
assert c.get('/api/bhw/audit-trail', headers=bhw).status_code == 200
assert any(a['bhw_name'] and a['citizen_name'] for a in
           c.get('/api/bhw/audit-trail', headers=bhw).get_json()['audit'])

# ---------- new citizen endpoints ----------
r = c.get('/api/citizen/consent-history', headers=carl)
assert r.status_code == 200 and r.get_json()['history'][0]['action'] == 'granted'
r = c.put('/api/citizen/profile', json={'full_name': 'Carl M.', 'birthdate': '1992-11-03',
                                        'gender': 'male'}, headers=carl)
assert r.status_code == 200
assert c.put('/api/citizen/profile', json={'full_name': 'x', 'birthdate': 'bad'}, headers=carl).status_code == 400
assert c.put('/api/citizen/password', json={'current_password': 'wrong', 'new_password': 'newpass123'},
             headers=carl).status_code == 403
assert c.put('/api/citizen/password', json={'current_password': 'citizen123', 'new_password': 'newpass123'},
             headers=carl).status_code == 200
assert c.post('/api/login', json={'username': 'carl', 'password': 'newpass123'}).status_code == 200
assert c.post('/api/logout', headers=carl).status_code == 200

# ---------- bhw dashboard: aggregates, anonymized ----------
dash = c.get('/api/bhw/dashboard', headers=bhw).get_json()
assert dash['totals']['measurements'] == 1
assert 'Normal' in dash['distributions']['bmi']
blob = str(dash)
assert 'Juan' not in blob and 'Carl' not in blob, 'dashboard leaked names'
assert not c.get('/api/bhw/dashboard', headers=login('carl', 'newpass123')).status_code == 200

# ---------- bhw citizen search lists everyone + consent ----------
found = c.get('/api/bhw/citizens', headers=bhw).get_json()['citizens']
assert any(x['id'] == 3 and x['consent'] for x in found)
assert len(found) >= 2 and any(not x['consent'] for x in found)
assert c.get('/api/bhw/citizens?search=carl', headers=bhw).get_json()['citizens']

# ---------- guest ingest (API keyed, anonymous) ----------
r = c.post('/api/kiosk/guest-data',
           json={'guests': [{'weight': 60.0, 'bmi': 22.0, 'temperature': 38.5,
                             'spo2': 88, 'age_group': '31-45', 'gender': 'male'}]},
           headers={'X-API-Key': 'test-api-key'})
assert r.status_code == 201
assert c.post('/api/kiosk/guest-data', json={'guests': []},
              headers={'X-API-Key': 'nope'}).status_code == 401
dash = c.get('/api/bhw/dashboard', headers=bhw).get_json()
assert dash['totals']['guest_measurements'] == 1
# guests never appear in citizen search results
names = str(c.get('/api/bhw/citizens', headers=bhw).get_json())
assert 'Guest' not in names

# ---------- notes + referral (consent-gated, audited) ----------
cid = 3
assert c.get('/api/bhw/citizen/%d/notes' % cid, headers=bhw).status_code == 200
assert c.post('/api/bhw/citizen/%d/notes' % cid, json={'note': 'follow-up'},
              headers=bhw).status_code == 200
assert c.post('/api/bhw/citizen/%d/refer' % cid, json={'note': 'RHU'},
              headers=bhw).status_code == 201
assert c.get('/api/bhw/citizen/99/notes', headers=bhw).status_code == 403

# ana (id 5') never consented: both health + notes blocked
assert c.get('/api/bhw/citizen/5/notes', headers=bhw).status_code == 403
assert c.get('/api/bhw/citizen/5/health-logs', headers=bhw).status_code == 403

# ---------- reports ----------
rep = c.get('/api/bhw/reports?type=summary&from=2000-01-01&to=2100-01-01', headers=bhw)
assert rep.status_code == 200 and 'text/csv' in rep.headers['Content-Type']
csv = rep.get_data(as_text=True)
assert 'alerts' in csv and 'guest_measurements' in csv
alerts = c.get('/api/bhw/reports?type=alerts', headers=bhw).get_data(as_text=True)
assert 'Withheld' in alerts or 'Guest' in alerts
print_rep = c.get('/api/bhw/reports?type=summary&format=print', headers=bhw)
assert print_rep.status_code == 200 and '<table' in print_rep.get_data(as_text=True)

# kiosk queries citizen user created on web (both singular and plural endpoints)
r = c.get('/api/kiosk/user/carl', headers={'X-API-Key': 'test-api-key'})
assert r.status_code == 200
u = r.get_json()['user']
assert u['username'] == 'carl' and 'password_hash' in u
assert c.get('/api/kiosk/user/carl', headers={'X-API-Key': 'wrong'}).status_code == 401
assert c.get('/api/kiosk/user/nonexistent', headers={'X-API-Key': 'test-api-key'}).status_code == 404

# kiosk queries users list (matches Render API)
r_users = c.get('/api/kiosk/users', headers={'X-API-Key': 'test-api-key'})
assert r_users.status_code == 200
data_users = r_users.get_json()
assert 'users' in data_users and len(data_users['users']) >= 1
assert 'server_time' in data_users

# kiosk queries user by username query param
r_filtered = c.get('/api/kiosk/users?username=carl', headers={'X-API-Key': 'test-api-key'})
assert r_filtered.status_code == 200
filtered_users = r_filtered.get_json()['users']
assert len(filtered_users) == 1
assert filtered_users[0]['username'] == 'carl'

os.remove(TEST_DB)
print('test_api OK')