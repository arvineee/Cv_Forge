"""Regression tests for paid career tools and free job discovery."""
import unittest
from datetime import datetime, timedelta, timezone

try:
    from app import create_app
    from app.models import db, User
    APP_AVAILABLE = True
except ImportError:
    APP_AVAILABLE = False


class _Config:
    SECRET_KEY = "paid-tool-test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    TESTING = True
    GEMINI_API_KEY = ""
    GEMINI_DAILY_LIMIT = 1000
    GEMINI_FREE_USER_DAILY_LIMIT = 3
    UPLOAD_FOLDER = "/tmp/cvforge-paid-tool-tests"


@unittest.skipUnless(APP_AVAILABLE, "full app dependencies not installed")
class PaidToolAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(_Config)
        cls.app.config["TESTING"] = True
        with cls.app.app_context():
            db.create_all()
            free = User(email="free-tools@example.com", is_verified=True)
            free.set_password("test-password-123")
            paid = User(email="paid-tools@example.com", is_verified=True, plan="basic",
                        plan_expires_at=datetime.now(timezone.utc) + timedelta(days=30))
            paid.set_password("test-password-123")
            db.session.add_all([free, paid])
            db.session.commit()
            cls.free_id, cls.paid_id = free.id, paid.id

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.drop_all()

    def client_for(self, user_id=None):
        client = self.app.test_client()
        if user_id:
            with client.session_transaction() as session:
                session["_user_id"] = str(user_id)
                session["_fresh"] = True
        return client

    def test_free_account_is_blocked_from_paid_tool_routes(self):
        client = self.client_for(self.free_id)
        for path in ("/cv/start", "/cv/new", "/ats/", "/cover-letter/new", "/career/match",
                     "/career/jobs/999/interview-prep", "/career/applications"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.headers["Location"].endswith("/billing/plans"))

    def test_paid_account_can_open_tool_entry_points(self):
        client = self.client_for(self.paid_id)
        self.assertEqual(client.get("/ats/").status_code, 200)

    def test_jobs_and_employer_application_path_remain_public(self):
        client = self.client_for()
        self.assertEqual(client.get("/career/jobs").status_code, 200)
        self.assertEqual(client.get("/free-ats-checker").status_code, 200)


if __name__ == "__main__":
    unittest.main()
