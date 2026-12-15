"""Paid ATS checker landing-page and access-policy regression tests."""
import unittest

try:
    from app import create_app
    from app.models import db
    APP_AVAILABLE = True
except ImportError:
    APP_AVAILABLE = False


class _Config:
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    DEBUG = False
    GEMINI_API_KEY = ""
    LIPANA_API_KEY = ""
    INTASEND_SECRET_KEY = ""
    UPLOAD_FOLDER = "/tmp/cvforge-test-uploads"
    SITE_URL = ""


@unittest.skipUnless(APP_AVAILABLE, "full app dependencies not installed")
class PaidAtsPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(_Config)
        cls.app.config["TESTING"] = True
        cls.ctx = cls.app.app_context()
        cls.ctx.push()
        db.create_all()
        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        db.session.remove()
        db.drop_all()
        cls.ctx.pop()

    def test_landing_page_explains_paid_tool_and_free_jobs(self):
        resp = self.client.get("/free-ats-checker")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("ATS Resume Checker", html)
        self.assertIn("Unlock the ATS checker", html)
        self.assertIn("View plans", html)
        self.assertIn("Browse free jobs", html)
        self.assertNotIn('name="cv_text"', html)

    def test_post_cannot_run_free_ats_analysis(self):
        resp = self.client.post("/free-ats-checker", data={"cv_text": "This must not run for free."})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.headers["Location"], "/billing/plans")

    def test_public_job_board_stays_accessible(self):
        self.assertEqual(self.client.get("/career/jobs").status_code, 200)


if __name__ == "__main__":
    unittest.main()
