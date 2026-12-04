import unittest

from fastapi.testclient import TestClient

from app import app


class LocalAppTests(unittest.TestCase):
    def test_home_loads_without_session(self):
        response = TestClient(app).get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Reversal Desk", response.text)

    def test_no_sign_in_route(self):
        self.assertEqual(TestClient(app).get("/api/auth/config").status_code, 404)
