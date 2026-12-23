# SPDX-License-Identifier: Apache-2.0
"""Exercise CLI subprocess and in-memory adapter seam."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from triage import timestamp, triage

ROOT = Path(__file__).resolve().parent
NOW = "2026-01-01T00:01:00Z"


def cli(path, *args, now=NOW):
    result = subprocess.run([sys.executable, str(ROOT / "triage.py"), str(path),
                             "--as-of", now, *args], capture_output=True, text=True)
    return result.returncode, json.loads(result.stdout)


class MemoryTool:
    def __init__(self, value):
        self.value = value
    def observe(self):
        return self.value


class TriageTests(unittest.TestCase):
    def setUp(self):
        self.healthy = ROOT / "fixtures/healthy.json"
        self.sample = json.loads(self.healthy.read_text())

    def test_healthy(self):
        code, value = cli(self.healthy)
        self.assertEqual((code, value["decision"]), (0, "HEALTHY_OBSERVED"))
        self.assertFalse(value["approval_gate"]["execution_allowed"])

    def test_incident(self):
        code, value = cli(ROOT / "fixtures/incident.json")
        self.assertEqual((code, value["decision"]), (2, "INVESTIGATE"))
        self.assertFalse(value["approval_gate"]["execution_allowed"])
        self.assertIn("quorum", [x["field"] for x in value["evidence"] if x["status"] == "concern"])

    def test_stale(self):
        code, value = cli(self.healthy, now="2026-01-01T00:03:00Z")
        self.assertEqual((code, value["decision"]), (2, "INSUFFICIENT_EVIDENCE"))

    def test_future(self):
        code, value = cli(self.healthy, now="2025-12-31T23:59:30Z")
        self.assertEqual((code, value["decision"]), (2, "INSUFFICIENT_EVIDENCE"))

    def test_missing_boolean_and_bool_lag(self):
        self.sample.pop("quorum")
        self.sample["lag_seconds"] = False
        result = triage(MemoryTool(self.sample), timestamp(NOW))
        self.assertEqual(result["decision"], "INSUFFICIENT_EVIDENCE")
        unknown = [x["field"] for x in result["evidence"] if x["status"] == "unknown"]
        self.assertEqual(unknown, ["quorum", "lag_seconds"])

    def test_threshold_boundary(self):
        code, value = cli(self.healthy, "--max-lag-seconds", "8")
        self.assertEqual((code, value["decision"]), (0, "HEALTHY_OBSERVED"))
        code, value = cli(self.healthy, "--max-lag-seconds", "7")
        self.assertEqual((code, value["decision"]), (2, "INVESTIGATE"))

    def test_invalid_threshold(self):
        code, value = cli(self.healthy, "--max-lag-seconds", "-1")
        self.assertEqual((code, value["decision"]), (3, "INVALID_INPUT"))
        self.assertFalse(value["approval_gate"]["execution_allowed"])

    def test_bad_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "bad.json"
            file.write_text("{")
            code, value = cli(file)
            self.assertEqual((code, value["decision"]), (3, "INVALID_INPUT"))

    def test_missing_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "missing.json"
            file.write_text("{}")
            code, value = cli(file)
            self.assertEqual((code, value["decision"]), (3, "INVALID_INPUT"))


if __name__ == "__main__":
    unittest.main()
