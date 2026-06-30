"""Orchestrator end-to-end tests: the four flows, plus the approval-then-proceed path.

Run: PYTHONPATH=src python -m unittest discover -s tests
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from onboarding.mocks import MockFreshservice, MockOkta, MockSaaS  # noqa: E402
from onboarding.orchestrator import Onboarder  # noqa: E402
from onboarding.schemas import AccessItem, AccessPlan, RiskTier, System, WorkerEvent  # noqa: E402


def _no_sleep(_seconds):
    pass


def _worker(wid="W1", dept="Engineering", title="Backend Engineer"):
    return WorkerEvent(wid=wid, full_name="Jordan Lee", work_email="j@helioshr.com",
                       department=dept, job_title=title, level="IC3", location="Austin",
                       worker_type="employee", manager_email="m@helioshr.com",
                       effective_date="2026-07-15", event_type="joiner")


def _privileged_planner(worker):
    plan = AccessPlan(items=[AccessItem(system=System.okta, groups=["Everyone", "okta-admin"])],
                      risk_tier=RiskTier.low, rationale="needs admin")
    return plan, "demo-craft"


def _make(**kw):
    return Onboarder(okta=kw.pop("okta", MockOkta()), freshservice=MockFreshservice(),
                     sleep=_no_sleep, **kw)


class Orchestrator(unittest.TestCase):
    def test_clean_joiner_completed(self):
        o = _make()
        r = o.onboard(_worker())
        self.assertEqual(r.status, "completed")
        self.assertTrue(any(x.status == "provisioned" for x in r.results))

    def test_privileged_is_held_and_not_provisioned(self):
        o = _make(planner=_privileged_planner)
        r = o.onboard(_worker(dept="Engineering", title="IT Administrator"))
        self.assertEqual(r.status, "held_for_approval")
        self.assertEqual(r.results, [])                 # provisioning never started
        self.assertEqual(o.freshservice.tickets, [])

    def test_approved_privileged_proceeds(self):
        o = _make(planner=_privileged_planner, approver=lambda w, reasons: True)
        r = o.onboard(_worker())
        self.assertEqual(r.status, "completed")
        self.assertTrue(any(x.status == "provisioned" for x in r.results))

    def test_replay_is_idempotent(self):
        o = _make()
        w = _worker(wid="W7")
        o.onboard(w)
        r2 = o.onboard(w)                               # replay -> Okta create skipped
        self.assertTrue(any(x.status == "skipped" for x in r2.results))

    def test_forced_failure_dead_letters(self):
        o = _make(okta=MockOkta(fail_transient=99))
        r = o.onboard(_worker())
        self.assertEqual(r.status, "dead_lettered")
        self.assertEqual(len(o.freshservice.tickets), 1)

    def test_all_four_systems_provisioned(self):
        apps = {System.google_workspace: MockSaaS("google_workspace"),
                System.slack: MockSaaS("slack"),
                System.jira: MockSaaS("jira")}
        o = Onboarder(okta=MockOkta(), freshservice=MockFreshservice(), apps=apps, sleep=_no_sleep)
        r = o.onboard(_worker())
        provisioned = {x.system for x in r.results if x.status == "provisioned"}
        self.assertEqual(provisioned, {"okta", "google_workspace", "slack", "jira"})
        self.assertEqual(r.status, "completed")

    def test_partial_failure_dead_letters_but_apps_succeed(self):
        apps = {System.google_workspace: MockSaaS("google_workspace"),
                System.slack: MockSaaS("slack"),
                System.jira: MockSaaS("jira")}
        o = Onboarder(okta=MockOkta(fail_transient=99), freshservice=MockFreshservice(),
                      apps=apps, sleep=_no_sleep)
        r = o.onboard(_worker())
        self.assertEqual(r.status, "dead_lettered")                    # okta failed
        self.assertTrue(any(x.system == "slack" and x.status == "provisioned" for x in r.results))

    def test_audit_threaded_by_one_correlation_id(self):
        o = _make()
        r = o.onboard(_worker(wid="W9"))
        cids = {rec.correlation_id for rec in o.audit.records}
        self.assertEqual(cids, {"onb-W9"})              # one run, one id


if __name__ == "__main__":
    unittest.main()
