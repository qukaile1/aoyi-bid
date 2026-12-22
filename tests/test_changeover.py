"""Synthetic timing cases for a single venue."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"
sys.path.insert(0, str(SCRIPTS))
from changeover import estimate


class ChangeoverTest(unittest.TestCase):
    finish = "2030-01-09T09:00"
    start = "2030-01-09T10:00"

    def test_delay_uses_buffer_then_defers_start(self):
        for delay, spare, late, ready, expected in [
            (0, 10, 0, "09:50", "10:00"),
            (10, 0, 0, "10:00", "10:00"),
            (12, 0, 2, "10:02", "10:02"),
        ]:
            with self.subTest(delay=delay):
                d = estimate(self.finish, self.start, [12, 13, 10], 15, delay)
                self.assertEqual(d["planned_buffer_min"], 10)
                self.assertEqual(d["remaining_buffer_min"], spare)
                self.assertEqual(d["shortfall_min"], late)
                self.assertEqual(d["latest_finish"], "2030-01-09T09:10")
                self.assertEqual(d["ready_at"], "2030-01-09T" + ready)
                self.assertEqual(d["expected_start"], "2030-01-09T" + expected)

    def test_midnight_with_existing_shortfall(self):
        d = estimate("2030-12-31T23:50", "2031-01-01T00:10", [17], 8, 2)
        self.assertEqual(d["window_min"], 20)
        self.assertEqual(d["planned_shortfall_min"], 5)
        self.assertEqual(d["shortfall_min"], 7)
        self.assertEqual(d["latest_finish"], "2030-12-31T23:45")
        self.assertEqual(d["expected_start"], "2031-01-01T00:17")

    def test_invalid_input(self):
        for t in ["09:00", "2030-01-09T9:00", "2030-02-29T09:00", self.finish + ":01", self.finish + "Z"]:
            with self.subTest(t=t), self.assertRaises(ValueError):
                estimate(t, self.start, [1], 0)
        with self.assertRaises(ValueError):
            estimate(self.start, self.finish, [1], 0)
        for steps, entry, delay in [([], 0, 0), ([3, -1], 1, 0), ([1], -1, 0), ([1], 0, -1), ([1.5], 0, 0)]:
            with self.subTest(steps=steps, entry=entry, delay=delay), self.assertRaises(ValueError):
                estimate(self.finish, self.start, steps, entry, delay)

    def test_cli_zero_and_rejected_delay(self):
        cmd = [sys.executable, "-B", str(SCRIPTS / "changeover.py"), "--finish", self.finish,
               "--next", self.finish, "--steps", "0", "--entry", "0"]
        d = json.loads(subprocess.check_output(cmd))
        self.assertEqual(d["expected_start"], self.finish)
        self.assertEqual(d["shortfall_min"], 0)
        result = subprocess.run(cmd + ["--delay", "-5"], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)
