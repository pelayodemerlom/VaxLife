"""End-to-end smoke test for the disposable public VaxLife demo."""

import importlib
import os
import shutil
import sqlite3
import unittest
from datetime import date, timedelta
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_DATABASE = PROJECT_ROOT / "vaxlife_test.db"
shutil.copy2(PROJECT_ROOT / "vaxlife_seed.db", TEST_DATABASE)

os.environ["VAXLIFE_DEMO_MODE"] = "1"
os.environ["VAXLIFE_DATABASE_PATH"] = str(TEST_DATABASE)
os.environ["VAXLIFE_SECRET_KEY"] = "automated-test-secret"
os.environ["VAXLIFE_SECURE_COOKIES"] = "0"

vaxlife = importlib.import_module("app")


def scalar(query, parameters=()):
    """Return the first column of the first SQLite row."""

    with sqlite3.connect(TEST_DATABASE) as connection:
        return connection.execute(query, parameters).fetchone()[0]


class PublicDemoSmokeTest(unittest.TestCase):
    """Exercise the visitor journey against an isolated database copy."""

    def setUp(self):
        self.client = vaxlife.app.test_client()

    def test_vaxlife_2_public_knowledge_engine(self):
        """Verify every catalogue option reaches its Evidence Fingerprint."""

        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b"VaxLife Knowledge Engine", home.data)

        self.assertEqual(self.client.get("/knowledge").status_code, 200)
        self.assertEqual(
            self.client.get("/knowledge/search").status_code,
            200,
        )

        for path in (
            "/about",
            "/faq",
            "/healthz",
            "/safety-risks",
            "/vaccination-calendars",
            "/vaccination-record",
        ):
            self.assertEqual(self.client.get(path).status_code, 200)

        options = vaxlife.evidence_search_options
        self.assertEqual(len(options), 178)

        vaccine_ids = {option["vaccine_id"] for option in options}
        self.assertEqual(len(vaccine_ids), 21)

        for option in options:
            response = self.client.get(
                "/api/evidence-search",
                query_string={"q": option["term"]},
            )
            self.assertEqual(response.status_code, 200)

            payload = response.get_json()
            self.assertIsInstance(payload, list)
            self.assertTrue(
                all(set(result) == {"label", "url"} for result in payload)
            )
            self.assertIn(
                f"/vaccines/{option['vaccine_id']}/safety-risks",
                {result["url"] for result in payload},
            )

        for vaccine_id in vaccine_ids:
            response = self.client.get(
                f"/vaccines/{vaccine_id}/safety-risks"
            )
            self.assertEqual(response.status_code, 200)

        empty = self.client.get(
            "/api/evidence-search",
            query_string={"q": ""},
        )
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.get_json(), [])

    def test_complete_disposable_demo_journey(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b"Public demonstration environment", home.data)

        access = self.client.get("/vaccination-record")
        self.assertEqual(access.status_code, 200)
        self.assertIn(b"Start interactive demo", access.data)

        started = self.client.post("/demo/start")
        self.assertEqual(started.status_code, 302)
        self.assertTrue(started.location.endswith("/profiles/create"))
        self.assertEqual(scalar("SELECT COUNT(*) FROM accounts"), 1)

        create_page = self.client.get("/profiles/create")
        self.assertEqual(create_page.status_code, 200)
        self.assertIn(b"fictional profile", create_page.data)

        created = self.client.post(
            "/profiles/create",
            data={
                "name": "Demo Adult",
                "date_of_birth": "1960-01-01",
                "sex": "Male",
                "relationship": "Self",
                "clinical_profile_id": "2",
                "sexual_risk": "0",
                "low_cd4": "",
            },
        )
        self.assertEqual(created.status_code, 302)
        self.assertTrue(created.location.endswith("/account"))
        self.assertEqual(scalar("SELECT COUNT(*) FROM profiles"), 1)
        profile_id = scalar("SELECT id FROM profiles")

        account = self.client.get("/account")
        self.assertEqual(account.status_code, 200)
        self.assertIn(b"Demo Adult", account.data)
        self.assertNotIn(b"@demo.vaxlife.invalid", account.data)

        check_page = self.client.get(
            f"/profiles/{profile_id}/vaccinations/check"
        )
        self.assertEqual(check_page.status_code, 200)

        checked = self.client.post(
            f"/profiles/{profile_id}/vaccinations/check",
            data={"vaccine_id": "15", "dose_label": "Dose 1"},
        )
        self.assertEqual(checked.status_code, 200)
        self.assertIn(b"This vaccination may apply now", checked.data)

        fingerprint = self.client.get(
            "/vaccines/15/safety-risks?clinical_profile_id=2"
        )
        self.assertEqual(fingerprint.status_code, 200)
        self.assertIn(b"Evidence Fingerprint", fingerprint.data)

        recorded = self.client.post(
            f"/profiles/{profile_id}/vaccinations/record",
            data={
                "vaccine_id": "15",
                "dose_label": "Dose 1",
                "date_administered": date.today().isoformat(),
                "notes": "Fictional demo event",
            },
        )
        self.assertEqual(recorded.status_code, 302)
        self.assertEqual(
            scalar("SELECT COUNT(*) FROM vaccination_records"),
            1,
        )
        record_id = scalar("SELECT id FROM vaccination_records")

        reminder_date = (date.today() + timedelta(days=30)).isoformat()
        reminder = self.client.post(
            f"/profiles/{profile_id}/vaccinations/{record_id}/reminders",
            data={
                "vaccine_id": "15",
                "dose_label": "Dose 2",
                "reminder_date": reminder_date,
            },
        )
        self.assertEqual(reminder.status_code, 302)
        self.assertEqual(scalar("SELECT COUNT(*) FROM reminders"), 1)

        ended = self.client.get("/logout")
        self.assertEqual(ended.status_code, 302)
        self.assertEqual(scalar("SELECT COUNT(*) FROM reminders"), 0)
        self.assertEqual(
            scalar("SELECT COUNT(*) FROM vaccination_records"),
            0,
        )
        self.assertEqual(scalar("SELECT COUNT(*) FROM profiles"), 0)
        self.assertEqual(scalar("SELECT COUNT(*) FROM accounts"), 0)


if __name__ == "__main__":
    unittest.main()
