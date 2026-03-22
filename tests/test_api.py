"""Tests for API endpoints."""

import json
import os
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class TestAPIEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp()
        # Patch HistoryStore before importing server
        with patch("server.HistoryStore") as MockStore:
            from devices.storage import HistoryStore
            cls.real_store = HistoryStore(cls.tmpdir)
            MockStore.return_value = cls.real_store

            # Re-import to pick up the mock
            import importlib
            import server
            importlib.reload(server)
            cls.app = server.app
            server.history_store = cls.real_store

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def setUp(self):
        # Clear store and files for each test
        self.real_store._summaries.clear()
        for f in os.listdir(self.tmpdir):
            os.remove(os.path.join(self.tmpdir, f))

    def _add_sample(self, v=25.0, i=-3.0, soc=80.0, p=-75.0):
        self.real_store.add_sample(time.time(), {
            "data": {"voltage": v, "current": i, "soc": soc, "power": p}
        })

    # ── GET /api/history ───────────────────────────────────────────

    def test_history_returns_json(self):
        client = TestClient(self.app)
        resp = client.get("/api/history")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIsInstance(data, list)

    def test_history_returns_requested_days(self):
        client = TestClient(self.app)
        resp = client.get("/api/history?days=3")
        data = resp.json()
        self.assertEqual(len(data), 3)

    def test_history_contains_today_with_samples(self):
        self._add_sample()
        client = TestClient(self.app)
        resp = client.get("/api/history?days=1")
        data = resp.json()
        self.assertEqual(data[0]["samples"], 1)
        self.assertEqual(data[0]["min_v"], 25.0)

    def test_history_empty_days_have_nulls(self):
        client = TestClient(self.app)
        resp = client.get("/api/history?days=1")
        data = resp.json()
        self.assertEqual(data[0]["samples"], 0)
        self.assertIsNone(data[0]["min_v"])

    def test_history_validates_days_min(self):
        client = TestClient(self.app)
        resp = client.get("/api/history?days=0")
        self.assertEqual(resp.status_code, 422)

    def test_history_validates_days_max(self):
        client = TestClient(self.app)
        resp = client.get("/api/history?days=366")
        self.assertEqual(resp.status_code, 422)

    # ── GET /api/history/today ─────────────────────────────────────

    def test_today_returns_json_array(self):
        client = TestClient(self.app)
        resp = client.get("/api/history/today")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIsInstance(data, list)

    def test_today_returns_samples(self):
        self._add_sample(v=26.0, i=-4.0, soc=75.0)
        self._add_sample(v=25.5, i=-3.5, soc=74.5)
        client = TestClient(self.app)
        resp = client.get("/api/history/today")
        data = resp.json()
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["v"], 26.0)
        self.assertEqual(data[1]["v"], 25.5)

    def test_today_empty_when_no_data(self):
        client = TestClient(self.app)
        resp = client.get("/api/history/today")
        data = resp.json()
        self.assertEqual(len(data), 0)

    def test_today_samples_have_required_fields(self):
        self._add_sample()
        client = TestClient(self.app)
        resp = client.get("/api/history/today")
        sample = resp.json()[0]
        self.assertIn("ts", sample)
        self.assertIn("v", sample)
        self.assertIn("i", sample)
        self.assertIn("soc", sample)
        self.assertIn("p", sample)

    # ── GET / ──────────────────────────────────────────────────────

    def test_index_returns_html(self):
        client = TestClient(self.app)
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/html", resp.headers["content-type"])
        self.assertIn("ROVER", resp.text)

    def test_index_contains_trends_elements(self):
        client = TestClient(self.app)
        resp = client.get("/")
        self.assertIn("trends-section", resp.text)
        self.assertIn("reload-btn", resp.text)
        self.assertIn("LIVE", resp.text)
        self.assertIn("TRENDS", resp.text)


if __name__ == "__main__":
    unittest.main()
