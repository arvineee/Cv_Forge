"""Regression tests for the public CVForge job-seeker research survey."""
import unittest
from uuid import uuid4

try:
    from app import create_app
    from app.models import db, User, UserSettings, SurveyResponse
    APP_AVAILABLE = True
except ImportError:
    APP_AVAILABLE = False


class SurveyTestConfig:
    SECRET_KEY = "survey-test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    TESTING = True
    GEMINI_API_KEY = ""
    INTASEND_SECRET_KEY = ""
    UPLOAD_FOLDER = "/tmp/cvforge-survey-tests"
    VISITOR_TRACKING_ASYNC = False
    MAIL_USERNAME = ""


@unittest.skipUnless(APP_AVAILABLE, "full Flask application dependencies not installed")
class JobSeekerSurveyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(SurveyTestConfig)
        cls.client = cls.app.test_client()

    def setUp(self):
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.drop_all()
        db.create_all()
        with self.client.session_transaction() as sess:
            sess.clear()

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    def _valid_answers(self):
        return {
            "q1": "Recent graduate",
            "q2": "Nairobi",
            "q3": "Bachelor's degree",
            "q4": ["Healthcare and medical", "Education"],
            "q5": "1–3 months",
            "q6": "6–10",
            "q7": "My CV does not get shortlisted",
            "q8": "Yes, occasionally",
            "q9": ["Microsoft Word", "ChatGPT or other AI tools"],
            "q10": "I have heard about them but know very little",
            "q11": ["Professional CV creation", "ATS compatibility checking"],
            "q12": "Hard to tailor applications.",
            "q13": "More relevant job recommendations.",
            "q14": "No",
            "q15": "Probably yes",
            "q16": "KSh 301–500",
            "q17": "M-Pesa",
            "q18": ["Affordable pricing", "Easy-to-use platform"],
            "q19": "Yes",
            "q20": "research@example.test",
            "research_consent": "yes",
        }

    def test_public_survey_is_indexable_and_anonymous(self):
        response = self.client.get("/research/job-seeker-survey")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Job Seeker Research Survey", response.get_data(as_text=True))
        self.assertIn("no account required", response.get_data(as_text=True).lower())

    def test_anonymous_response_is_saved_and_browser_duplicate_is_blocked(self):
        response = self.client.post("/research/job-seeker-survey", data=self._valid_answers())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(SurveyResponse.query.count(), 1)
        self.assertIsNone(SurveyResponse.query.first().user_id)

        duplicate = self.client.post("/research/job-seeker-survey", data=self._valid_answers())
        self.assertEqual(duplicate.status_code, 302)
        self.assertEqual(SurveyResponse.query.count(), 1)

    def test_research_consent_is_required(self):
        answers = self._valid_answers()
        answers.pop("research_consent")
        response = self.client.post("/research/job-seeker-survey", data=answers)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(SurveyResponse.query.count(), 0)

    def test_registered_user_can_only_submit_once(self):
        user = User(email=f"survey-{uuid4().hex}@example.test", is_verified=True)
        db.session.add(user)
        db.session.flush()
        db.session.add(UserSettings(user_id=user.id))
        db.session.commit()
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(user.id)
            sess["_fresh"] = True

        self.client.post("/research/job-seeker-survey", data=self._valid_answers())
        self.assertEqual(SurveyResponse.query.filter_by(user_id=user.id).count(), 1)


if __name__ == "__main__":
    unittest.main()
