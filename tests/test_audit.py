"""Audit log tests: ordering, append-only-ness (frozen records, read-only snapshot), JSONL.

Run: PYTHONPATH=src python -m unittest discover -s tests
"""

import dataclasses
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from onboarding.audit import AuditLog, AuditRecord  # noqa: E402


class Audit(unittest.TestCase):
    def setUp(self):
        self.log = AuditLog()

    def _seed(self):
        self.log.record(actor="planner", action="plan_proposed", target="W1",
                        status="ok", correlation_id="run-1", detail="source=claude")
        self.log.record(actor="policy", action="approval_required", target="W1",
                        status="blocked", correlation_id="run-1", detail="privileged")

    def test_append_keeps_order(self):
        self._seed()
        actions = [r.action for r in self.log.records]
        self.assertEqual(actions, ["plan_proposed", "approval_required"])

    def test_records_snapshot_is_readonly(self):
        self._seed()
        snapshot = self.log.records
        self.assertIsInstance(snapshot, tuple)          # cannot append to it
        self.assertEqual(len(snapshot), 2)
        self.log.record(actor="okta", action="provisioned", target="W1",
                        status="ok", correlation_id="run-1")
        self.assertEqual(len(snapshot), 2)              # old snapshot unaffected
        self.assertEqual(len(self.log.records), 3)

    def test_record_is_frozen(self):
        rec = self.log.record(actor="okta", action="provisioned", target="W1",
                              status="ok", correlation_id="run-1")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            rec.status = "tampered"                     # cannot rewrite history

    def test_to_jsonl_is_parseable(self):
        self._seed()
        lines = self.log.to_jsonl().splitlines()
        self.assertEqual(len(lines), 2)
        first = json.loads(lines[0])
        self.assertEqual(first["actor"], "planner")
        self.assertIn("ts", first)
        self.assertEqual(first["correlation_id"], "run-1")

    def test_record_has_timestamp(self):
        rec = AuditRecord(actor="a", action="b", target="c", status="ok", correlation_id="run-1")
        self.assertTrue(rec.ts)                          # auto-stamped, ISO 8601


if __name__ == "__main__":
    unittest.main()
