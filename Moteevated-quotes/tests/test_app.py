import os
import re
import tempfile
import unittest
from pathlib import Path

TEMP_DIR = tempfile.TemporaryDirectory()
os.environ["DATABASE_PATH"] = str(Path(TEMP_DIR.name) / "test_quotes.db")
os.environ["EMAIL_LOG_PATH"] = str(Path(TEMP_DIR.name) / "emails.log")
os.environ["SECRET_KEY"] = "test-only-secret"
os.environ["ADMIN_USERNAME"] = "test-admin"
os.environ["ADMIN_PASSWORD"] = "test-password"

import app as quote_app  # noqa: E402


class QuoteAppTests(unittest.TestCase):
    def setUp(self):
        quote_app.app.config.update(TESTING=True)
        self.client = quote_app.app.test_client()
        with quote_app.app.app_context():
            db = quote_app.get_db()
            db.execute("DELETE FROM quotes")
            db.commit()

    def csrf(self, response):
        match = re.search(rb'name="_csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match, "Expected a CSRF token in the rendered form")
        return match.group(1).decode()

    def test_public_form_loads_and_static_css_is_served(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Send quote request", response.data)
        css = self.client.get("/static/style.css")
        self.assertEqual(css.status_code, 200)
        self.assertIn(b"--press-orange", css.data)

    def test_dashboard_requires_login(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_login_and_dashboard_access(self):
        page = self.client.get("/login")
        token = self.csrf(page)
        response = self.client.post(
            "/login",
            data={"_csrf_token": token, "username": "test-admin", "password": "test-password"},
        )
        self.assertEqual(response.status_code, 302)
        dashboard = self.client.get("/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Lead Dashboard", dashboard.data)

    def test_post_without_csrf_is_rejected(self):
        response = self.client.post("/login", data={"username": "test-admin", "password": "test-password"})
        self.assertEqual(response.status_code, 400)

    def test_quote_submission_is_saved(self):
        page = self.client.get("/")
        token = self.csrf(page)
        response = self.client.post("/", data={
            "_csrf_token": token,
            "name": "Test Customer",
            "email": "customer@example.com",
            "quantity": "25",
            "garment_type": "T-Shirt",
            "sizes": "25 M",
            "print_locations": ["Front"],
            "design_notes": "Automated test",
        })
        self.assertEqual(response.status_code, 302)
        with quote_app.app.app_context():
            row = quote_app.get_db().execute(
                "SELECT name, email, quantity, status FROM quotes"
            ).fetchone()
        self.assertEqual(tuple(row), ("Test Customer", "customer@example.com", 25, "New"))

    def test_invalid_quote_is_not_saved(self):
        page = self.client.get("/")
        token = self.csrf(page)
        response = self.client.post("/", data={
            "_csrf_token": token, "name": "Bad", "email": "not-an-email", "quantity": "0"
        })
        self.assertEqual(response.status_code, 400)
        with quote_app.app.app_context():
            count = quote_app.get_db().execute("SELECT COUNT(*) FROM quotes").fetchone()[0]
        self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
