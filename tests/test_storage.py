"""Tests for HistoryStore."""

import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from devices.storage import HistoryStore


class TestHistoryStore(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.store = HistoryStore(self.tmpdir)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    # ── Basic sample recording ─────────────────────────────────────

    def test_creates_history_directory(self):
        self.assertTrue(Path(self.tmpdir).is_dir())

    def test_add_sample_creates_day_file(self):
        self.store.add_sample(time.time(), {
            "data": {"voltage": 25.0, "current": -3.0, "soc": 80.0, "power": -75.0}
        })
        files = list(Path(self.tmpdir).glob("*.json"))
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].name.startswith("20"))

    def test_add_sample_writes_valid_jsonl(self):
        self.store.add_sample(time.time(), {
            "data": {"voltage": 25.0, "current": -3.0, "soc": 80.0, "power": -75.0}
        })
        day_file = list(Path(self.tmpdir).glob("*.json"))[0]
        with open(day_file) as f:
            line = f.readline()
        sample = json.loads(line)
        self.assertIn("ts", sample)
        self.assertEqual(sample["v"], 25.0)
        self.assertEqual(sample["i"], -3.0)
        self.assertEqual(sample["soc"], 80.0)

    def test_add_multiple_samples(self):
        for i in range(5):
            self.store.add_sample(time.time() + i, {
                "data": {"voltage": 25.0 + i, "current": -3.0, "soc": 80.0, "power": -75.0}
            })
        samples = self.store.get_today_samples()
        self.assertEqual(len(samples), 5)

    def test_skips_samples_with_no_voltage_or_soc(self):
        self.store.add_sample(time.time(), {
            "data": {"current": -3.0, "power": -75.0}
        })
        samples = self.store.get_today_samples()
        self.assertEqual(len(samples), 0)

    # ── Data normalization ─────────────────────────────────────────

    def test_rounds_voltage(self):
        self.store.add_sample(time.time(), {
            "data": {"voltage": 25.123456, "soc": 80.0}
        })
        sample = self.store.get_today_samples()[0]
        self.assertEqual(sample["v"], 25.123)

    def test_rounds_current(self):
        self.store.add_sample(time.time(), {
            "data": {"voltage": 25.0, "current": -3.456789, "soc": 80.0}
        })
        sample = self.store.get_today_samples()[0]
        self.assertEqual(sample["i"], -3.457)

    def test_rounds_power(self):
        self.store.add_sample(time.time(), {
            "data": {"voltage": 25.0, "current": -3.0, "soc": 80.0, "power": -75.123}
        })
        sample = self.store.get_today_samples()[0]
        self.assertEqual(sample["p"], -75.1)

    def test_handles_none_values(self):
        self.store.add_sample(time.time(), {
            "data": {"voltage": 25.0, "current": None, "soc": 80.0, "power": None}
        })
        sample = self.store.get_today_samples()[0]
        self.assertIsNone(sample["i"])
        self.assertIsNone(sample["p"])

    # ── Summary aggregation ────────────────────────────────────────

    def test_summary_tracks_samples_count(self):
        for i in range(10):
            self.store.add_sample(time.time() + i, {
                "data": {"voltage": 25.0, "current": -3.0, "soc": 80.0, "power": -75.0}
            })
        summaries = self.store.get_daily_summaries(1)
        self.assertEqual(summaries[0]["samples"], 10)

    def test_summary_tracks_min_max_voltage(self):
        for v in [24.0, 25.5, 24.8, 26.1, 25.0]:
            self.store.add_sample(time.time(), {
                "data": {"voltage": v, "current": -3.0, "soc": 80.0, "power": -75.0}
            })
        summary = self.store.get_daily_summaries(1)[0]
        self.assertEqual(summary["min_v"], 24.0)
        self.assertEqual(summary["max_v"], 26.1)

    def test_summary_tracks_avg_voltage(self):
        for v in [24.0, 26.0]:
            self.store.add_sample(time.time(), {
                "data": {"voltage": v, "current": -3.0, "soc": 80.0, "power": -75.0}
            })
        summary = self.store.get_daily_summaries(1)[0]
        self.assertEqual(summary["avg_v"], 25.0)

    def test_summary_tracks_soc_start_end(self):
        for soc in [80.0, 79.5, 78.0]:
            self.store.add_sample(time.time(), {
                "data": {"voltage": 25.0, "current": -3.0, "soc": soc, "power": -75.0}
            })
        summary = self.store.get_daily_summaries(1)[0]
        self.assertEqual(summary["soc_start"], 80.0)
        self.assertEqual(summary["soc_end"], 78.0)

    # ── Daily summaries ────────────────────────────────────────────

    def test_get_daily_summaries_returns_requested_days(self):
        summaries = self.store.get_daily_summaries(7)
        self.assertEqual(len(summaries), 7)

    def test_get_daily_summaries_newest_first(self):
        summaries = self.store.get_daily_summaries(3)
        today = datetime.now().strftime("%Y-%m-%d")
        self.assertEqual(summaries[0]["day"], today)

    def test_empty_day_has_null_values(self):
        summaries = self.store.get_daily_summaries(1)
        self.assertIsNone(summaries[0]["min_v"])
        self.assertEqual(summaries[0]["samples"], 0)

    # ── Persistence ────────────────────────────────────────────────

    def test_data_persists_across_restart(self):
        self.store.add_sample(time.time(), {
            "data": {"voltage": 25.5, "current": -3.0, "soc": 80.0, "power": -75.0}
        })

        # Create new store pointing to same directory
        store2 = HistoryStore(self.tmpdir)
        summaries = store2.get_daily_summaries(1)
        self.assertEqual(summaries[0]["samples"], 1)
        self.assertEqual(summaries[0]["min_v"], 25.5)

    def test_loads_existing_samples(self):
        # Write raw JSONL directly
        day = datetime.now().strftime("%Y-%m-%d")
        path = Path(self.tmpdir) / f"{day}.json"
        with open(path, "w") as f:
            f.write(json.dumps({"ts": 1.0, "v": 24.0, "i": -1.0, "soc": 90.0, "p": -24.0}) + "\n")
            f.write(json.dumps({"ts": 2.0, "v": 26.0, "i": -2.0, "soc": 85.0, "p": -52.0}) + "\n")

        store = HistoryStore(self.tmpdir)
        summaries = store.get_daily_summaries(1)
        self.assertEqual(summaries[0]["samples"], 2)
        self.assertEqual(summaries[0]["min_v"], 24.0)
        self.assertEqual(summaries[0]["max_v"], 26.0)

    def test_handles_corrupt_lines_on_load(self):
        day = datetime.now().strftime("%Y-%m-%d")
        path = Path(self.tmpdir) / f"{day}.json"
        with open(path, "w") as f:
            f.write(json.dumps({"ts": 1.0, "v": 25.0, "i": -1.0, "soc": 80.0}) + "\n")
            f.write("NOT JSON\n")
            f.write(json.dumps({"ts": 2.0, "v": 25.5, "i": -1.5, "soc": 79.0}) + "\n")

        store = HistoryStore(self.tmpdir)
        summaries = store.get_daily_summaries(1)
        self.assertEqual(summaries[0]["samples"], 2)


if __name__ == "__main__":
    unittest.main()
