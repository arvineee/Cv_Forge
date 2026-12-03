"""Coverage for JSON feeds and structured employer career pages."""
import json
import unittest
from unittest import mock
from app.services import job_discovery as jd


class _Response:
    status_code = 200
    encoding = "utf-8"
    def __init__(self, body): self.body = body
    def iter_content(self, _size): yield self.body


class MultiFormatParserTests(unittest.TestCase):
    @mock.patch("app.services.job_discovery.requests.get")
    def test_json_jobs_envelope_is_normalized(self, get):
        body = json.dumps({"jobs": [{
            "title": "Clinical Officer", "url": "https://employer.example/jobs/1",
            "description": "Provide outpatient clinical care", "company": "County Hospital",
            "location": "Nairobi", "datePosted": "2026-12-01"
        }]}).encode()
        get.return_value = _Response(body)
        entries = jd._fetch_source_entries("https://employer.example/jobs.json", "json")
        self.assertEqual(len(entries), 1)
        self.assertEqual(jd._tag_text(entries[0], ["title"]), "Clinical Officer")
        self.assertEqual(jd._entry_link(entries[0]), "https://employer.example/jobs/1")
        self.assertEqual(jd._tag_text(entries[0], ["author"]), "County Hospital")

    @mock.patch("app.services.job_discovery.requests.get")
    def test_html_jobposting_jsonld_is_normalized(self, get):
        document = {"@context": "https://schema.org", "@type": "JobPosting",
                    "title": "Registered Nurse", "description": "Nursing role",
                    "url": "https://hospital.example/careers/nurse",
                    "hiringOrganization": {"@type": "Organization", "name": "Hospital"},
                    "datePosted": "2026-12-01"}
        body = ("<html><script type='application/ld+json'>" +
                json.dumps(document) + "</script></html>").encode()
        get.return_value = _Response(body)
        entries = jd._fetch_source_entries("https://hospital.example/careers", "html")
        self.assertEqual(len(entries), 1)
        self.assertEqual(jd._tag_text(entries[0], ["title"]), "Registered Nurse")
        self.assertEqual(jd._tag_text(entries[0], ["author"]), "Hospital")

    @mock.patch("app.services.job_discovery.requests.get")
    def test_html_without_jobposting_is_rejected(self, get):
        get.return_value = _Response(b"<html><h1>Careers</h1></html>")
        with self.assertRaises(ValueError):
            jd._fetch_source_entries("https://hospital.example/careers", "html")


if __name__ == "__main__":
    unittest.main()
