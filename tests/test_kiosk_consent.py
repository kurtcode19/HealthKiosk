import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from database_manager import DatabaseManager
from api_client import APIClient


class TestKioskConsent(unittest.TestCase):
    def setUp(self):
        self.temp_db_fd, self.temp_db_path = tempfile.mkstemp(suffix=".db")
        os.close(self.temp_db_fd)
        self.db = DatabaseManager(self.temp_db_path)
        self.db.register_user("maria_clara", "secret12345", "Maria Clara", "1995-05-15", "female")
        self.user = self.db.authenticate_user("maria_clara", "secret12345")
        self.client = APIClient(base_url="http://127.0.0.1:5000", api_key="test-key")

    def tearDown(self):
        if os.path.exists(self.temp_db_path):
            try:
                os.remove(self.temp_db_path)
            except Exception:
                pass

    def test_default_consent_is_false(self):
        """Newly created user has no consent until explicitly granted."""
        self.assertFalse(self.db.get_consent(self.user["id"]))

    def test_grant_and_revoke_consent(self):
        """Granting access records consent_audit; revoking records revocation."""
        # 1. Grant
        cid1 = self.db.set_consent(self.user["id"], True)
        self.assertTrue(self.db.get_consent(self.user["id"]))
        unsynced = self.db.get_unsynced_consents()
        self.assertEqual(len(unsynced), 1)
        self.assertEqual(unsynced[0]["username"], "maria_clara")
        self.assertEqual(unsynced[0]["consent_granted"], 1)

        # 2. Mark synced
        self.db.mark_consent_synced(cid1)
        self.assertEqual(len(self.db.get_unsynced_consents()), 0)

        # 3. Revoke
        cid2 = self.db.set_consent(self.user["id"], False)
        self.assertFalse(self.db.get_consent(self.user["id"]))
        unsynced_after = self.db.get_unsynced_consents()
        self.assertEqual(len(unsynced_after), 1)
        self.assertEqual(unsynced_after[0]["consent_granted"], 0)

    @patch("requests.post")
    def test_api_client_set_citizen_consent_with_active_token(self, mock_post):
        """Client uses active session token to push consent."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"consent_granted": True}
        mock_post.return_value = mock_resp

        self.client.token = "fake-jwt-token"
        ok = self.client.set_citizen_consent("maria_clara", granted=True)
        self.assertTrue(ok)
        mock_post.assert_called_with(
            "http://127.0.0.1:5000/api/consent",
            json={"consent_granted": True},
            headers={"Authorization": "Bearer fake-jwt-token"},
            timeout=30
        )

    @patch("requests.post")
    def test_api_client_sync_consents(self, mock_post):
        """Batch sync of unsynced consents via kiosk endpoint."""
        self.db.set_consent(self.user["id"], True)
        self.assertEqual(len(self.db.get_unsynced_consents()), 1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"ok": True, "consent_granted": True}
        mock_post.return_value = mock_resp

        synced_count = self.client.sync_consents(self.db)
        self.assertEqual(synced_count, 1)
        self.assertEqual(len(self.db.get_unsynced_consents()), 0)


if __name__ == "__main__":
    unittest.main()
