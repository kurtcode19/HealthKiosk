import requests
from config import Config


DEFAULT_TIMEOUT = 30


class APIClient:
    """Cloud API client. Kiosk uploads use the shared API key (no per-user
    credentials stored on the physical device)."""

    def __init__(self, base_url=None, api_key=None, timeout=DEFAULT_TIMEOUT):
        self.base_url = base_url or Config.API_BASE_URL
        self.api_key = api_key or Config.API_KEY
        self.timeout = timeout
        self.token = None

    def _headers(self):
        headers = {'X-API-Key': self.api_key}
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'
        return headers

    def login(self, username, password):
        """Get a JWT from the cloud API (used by web/portal clients). Returns True on success."""
        try:
            resp = requests.post(f'{self.base_url}/api/login',
                                 json={'username': username, 'password': password},
                                 timeout=self.timeout)
            if resp.status_code == 200:
                self.token = resp.json().get('token')
                return True
        except requests.RequestException:
            pass
        return False

    def fetch_user(self, username):
        """Fetch citizen user record from the cloud API via kiosk API key. Returns dict or None."""
        try:
            # 1. Try production Render endpoint: GET /api/kiosk/users?username=...
            resp = requests.get(f'{self.base_url}/api/kiosk/users',
                                params={'username': username},
                                headers=self._headers(), timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                users = data.get('users') or []
                for u in users:
                    if u.get('username', '').strip().lower() == username.strip().lower():
                        return u
                if users:
                    return users[0]

            # 2. Fallback to direct resource endpoint: GET /api/kiosk/user/...
            resp = requests.get(f'{self.base_url}/api/kiosk/user/{username}',
                                headers=self._headers(), timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                if data.get('user'):
                    return data['user']
        except requests.RequestException:
            pass
        return None

    def pull_users(self, db_manager):
        """Pull registered citizens from the cloud API so all accounts exist locally on the kiosk."""
        try:
            resp = requests.get(f'{self.base_url}/api/kiosk/users',
                                headers=self._headers(), timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                users = data.get('users') or []
                count = 0
                for u in users:
                    if u.get('username') and u.get('password_hash'):
                        ok = db_manager.import_user(
                            username=u['username'],
                            password_hash=u['password_hash'],
                            full_name=u.get('full_name', u['username']),
                            birthdate=u.get('birthdate', '2000-01-01'),
                            gender=u.get('gender', 'other'),
                            role=u.get('role', 'citizen'),
                            synced=1
                        )
                        if ok:
                            count += 1
                return count
        except requests.RequestException:
            pass
        return 0

    def upload_health_data(self, data):
        """Push one health log from the kiosk. Returns True on success."""
        try:
            resp = requests.post(f'{self.base_url}/api/kiosk/health-data', json=data,
                                 headers=self._headers(), timeout=self.timeout)
            return resp.status_code in (200, 201)
        except requests.RequestException:
            return False

    def _provision_user(self, db_manager, user_id):
        """Push a kiosk-registered user to the cloud so uploads and web login
        work (bcrypt hash passes through; never plaintext)."""
        rec = db_manager.get_user_record(user_id)
        if not rec:
            return False
        try:
            resp = requests.post(f'{self.base_url}/api/kiosk/user', json=rec,
                                 headers=self._headers(), timeout=self.timeout)
        except requests.RequestException:
            return False
        ok = resp.status_code in (200, 201) and bool(resp.json().get('ok'))
        if ok and hasattr(db_manager, 'mark_user_synced'):
            db_manager.mark_user_synced(user_id)
        return ok

    def sync_users(self, db_manager):
        """Push every unsynced local user to the cloud so web portal login works."""
        if not hasattr(db_manager, 'get_unsynced_users'):
            return 0
        synced = 0
        for uid in db_manager.get_unsynced_users():
            if self._provision_user(db_manager, uid):
                synced += 1
        return synced

    def set_citizen_consent(self, username, password=None, granted=True):
        """
        Push citizen consent to the cloud portal so BHWs can view health records.
        Returns True on success.
        """
        if self.token:
            try:
                resp = requests.post(
                    f'{self.base_url}/api/consent',
                    json={'consent_granted': bool(granted)},
                    headers={'Authorization': f'Bearer {self.token}'},
                    timeout=self.timeout
                )
                if resp.status_code == 200:
                    return True
            except requests.RequestException:
                pass

        if password:
            if self.login(username, password):
                try:
                    resp = requests.post(
                        f'{self.base_url}/api/consent',
                        json={'consent_granted': bool(granted)},
                        headers={'Authorization': f'Bearer {self.token}'},
                        timeout=self.timeout
                    )
                    if resp.status_code == 200:
                        return True
                except requests.RequestException:
                    pass

        try:
            resp = requests.post(
                f'{self.base_url}/api/kiosk/consent',
                json={'username': username, 'consent_granted': bool(granted)},
                headers=self._headers(),
                timeout=self.timeout
            )
            if resp.status_code in (200, 201):
                return True
        except requests.RequestException:
            pass

        return False

    def sync_consents(self, db_manager):
        """Push every unsynced local consent change to the cloud."""
        if not hasattr(db_manager, 'get_unsynced_consents'):
            return 0
        unsynced = db_manager.get_unsynced_consents()
        synced_count = 0
        for item in unsynced:
            username = item.get('username')
            granted = bool(item.get('consent_granted'))
            if not username:
                continue
            ok = False
            try:
                resp = requests.post(
                    f'{self.base_url}/api/kiosk/consent',
                    json={'username': username, 'consent_granted': granted},
                    headers=self._headers(),
                    timeout=self.timeout
                )
                if resp.status_code in (200, 201):
                    ok = True
            except requests.RequestException:
                pass

            if ok:
                db_manager.mark_consent_synced(item['id'])
                synced_count += 1
        return synced_count

    def sync_pending_data(self, db_manager):
        """Provision unsynced users, sync consents, and upload health logs."""
        self.sync_users(db_manager)
        self.sync_consents(db_manager)
        logs = db_manager.get_unsynced_logs()
        success = 0
        for log in logs:
            # The cloud endpoint matches citizens by username, not user_id.
            username = db_manager.get_username(log.get('user_id')) if log.get('user_id') else None
            data = {k: v for k, v in log.items() if k not in ('id', 'synced', 'user_id')}
            if not username:
                continue
            ok = self.upload_health_data({**data, 'username': username})
            if not ok:
                # 404 'unknown user' means the kiosk user isn't in the cloud yet.
                self._provision_user(db_manager, log.get('user_id'))
                ok = self.upload_health_data({**data, 'username': username})
            if ok:
                db_manager.mark_synced(log['id'])
                success += 1
        return success

    def sync_guest_data(self, db_manager):
        """Upload anonymous guest rows for community aggregates (is_guest=1,
        no name/username/birthdate - vitals + optional age band/gender only)."""
        logs = db_manager.get_unsynced_guest_logs()
        if not logs:
            return 0
        fields = ('weight', 'height', 'bmi', 'temperature', 'pulse_rate',
                  'spo2', 'systolic_bp', 'diastolic_bp', 'age_group', 'gender')
        guests = [{k: l.get(k) for k in fields} for l in logs]
        try:
            resp = requests.post(f'{self.base_url}/api/kiosk/guest-data',
                                 json={'guests': guests}, headers=self._headers(),
                                 timeout=self.timeout)
        except requests.RequestException:
            return 0
        if resp.status_code in (200, 201):
            for log in logs:
                db_manager.mark_synced(log['id'])
            return len(logs)
        return 0


if __name__ == '__main__':
    # ponytail: self-check - offline box must not crash, just return False
    import tempfile, os
    from database_manager import DatabaseManager
    client = APIClient(base_url='http://127.0.0.1:1')  # nothing listening
    db = DatabaseManager(db_path=os.path.join(tempfile.gettempdir(), 'hk_apiclient.db'))
    db.register_user('sync_test', 'pw12345', 'Sync Test', '1990-05-05', 'female')
    user = db.authenticate_user('sync_test', 'pw12345')
    db.save_health_log(user['id'], weight=60.0)
    assert client.login('sync_test', 'pw12345') is False
    assert client.upload_health_data({}) is False
    assert client.sync_pending_data(db) == 0
    print('APIClient self-check OK (offline behavior)')
    os.remove(os.path.join(tempfile.gettempdir(), 'hk_apiclient.db'))