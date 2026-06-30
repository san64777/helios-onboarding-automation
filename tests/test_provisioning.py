"""Provisioning reliability tests: retry, idempotency, 409-as-success, dead-letter.

All deterministic and offline (no credits, no real Okta). sleep is stubbed so retries are instant.
Run: PYTHONPATH=src python -m unittest discover -s tests
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from onboarding.mocks import MockFreshservice, MockOkta, MockSaaS  # noqa: E402
from onboarding.provisioning import (  # noqa: E402
    PermanentError, provision_app, provision_okta, retry_with_backoff, idempotency_key,
)
from onboarding.schemas import WorkerEvent  # noqa: E402


def _no_sleep(_seconds):
    pass


def _worker(wid="W1"):
    return WorkerEvent(wid=wid, full_name="Jane Rivera", work_email="jane@helioshr.com",
                       department="Engineering", job_title="Backend Engineer", level="IC3",
                       location="Austin", worker_type="employee", manager_email="m@helioshr.com",
                       effective_date="2026-07-15", event_type="joiner")


class Provisioning(unittest.TestCase):
    def setUp(self):
        self.processed = set()
        self.fs = MockFreshservice()

    def _provision(self, okta, attempts=3, processed=None):
        return provision_okta(_worker(), okta, processed=processed if processed is not None else self.processed,
                              freshservice=self.fs, attempts=attempts, sleep=_no_sleep)

    def test_create_success(self):
        r = self._provision(MockOkta())
        self.assertEqual(r.status, "provisioned")
        self.assertIn("created+activated", r.detail)
        self.assertEqual(self.fs.tickets, [])

    def test_idempotent_replay_skips(self):
        okta = MockOkta()
        self._provision(okta)
        r2 = self._provision(okta)                     # same processed store -> skipped
        self.assertEqual(r2.status, "skipped")

    def test_409_treated_as_success(self):
        okta = MockOkta()
        okta.create_user({"firstName": "Jane", "lastName": "Rivera",
                          "email": "jane@helioshr.com", "login": "jane@helioshr.com"})
        r = self._provision(okta, processed=set())     # fresh store -> calls create -> 409
        self.assertEqual(r.status, "provisioned")
        self.assertIn("409", r.detail)

    def test_transient_then_success(self):
        r = self._provision(MockOkta(fail_transient=2), attempts=3)
        self.assertEqual(r.status, "provisioned")
        self.assertEqual(self.fs.tickets, [])

    def test_transient_exhausted_dead_letters(self):
        r = self._provision(MockOkta(fail_transient=5), attempts=3)
        self.assertEqual(r.status, "dead-lettered")
        self.assertEqual(len(self.fs.tickets), 1)
        self.assertIn("resumable", self.fs.tickets[0]["description"])  # never deleted

    def test_permanent_dead_letters_without_retry(self):
        r = self._provision(MockOkta(fail_permanent=True), attempts=3)
        self.assertEqual(r.status, "dead-lettered")
        self.assertEqual(len(self.fs.tickets), 1)

    def test_retry_does_not_retry_permanent(self):
        calls = {"n": 0}

        def boom():
            calls["n"] += 1
            raise PermanentError("nope")

        with self.assertRaises(PermanentError):
            retry_with_backoff(boom, attempts=3, sleep=_no_sleep)
        self.assertEqual(calls["n"], 1)                # permanent error is not retried

    def test_idempotency_key_shape(self):
        self.assertEqual(idempotency_key("W1", "okta", "create_user"), "W1:okta:create_user")

    # downstream apps (google / slack / jira) reuse the same reliability primitive
    def test_app_create_success(self):
        r = provision_app(_worker(), "slack", MockSaaS("slack"),
                          processed=self.processed, freshservice=self.fs, sleep=_no_sleep)
        self.assertEqual((r.system, r.status), ("slack", "provisioned"))
        self.assertEqual(self.fs.tickets, [])

    def test_app_409_treated_as_success(self):
        client = MockSaaS("jira")
        client.create_account({"email": "jane@helioshr.com", "name": "Jane Rivera", "department": "Engineering"})
        r = provision_app(_worker(), "jira", client, processed=set(), freshservice=self.fs, sleep=_no_sleep)
        self.assertEqual(r.status, "provisioned")
        self.assertIn("409", r.detail)

    def test_app_transient_exhausted_dead_letters(self):
        r = provision_app(_worker(), "google_workspace", MockSaaS("google_workspace", fail_transient=99),
                          processed=self.processed, freshservice=self.fs, attempts=3, sleep=_no_sleep)
        self.assertEqual(r.status, "dead-lettered")
        self.assertEqual(len(self.fs.tickets), 1)


if __name__ == "__main__":
    unittest.main()
