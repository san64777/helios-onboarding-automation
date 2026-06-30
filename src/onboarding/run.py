"""Runnable demo:  python -m onboarding.run

Drives the four onboarding scenarios offline (no API key, no real Okta) and prints, for each,
a one-line outcome plus the append-only audit trail. This is the n8n flow, executed.
"""

from .mocks import MockFreshservice, MockOkta, MockSaaS
from .orchestrator import Onboarder
from .schemas import AccessItem, AccessPlan, RiskTier, System, WorkerEvent

_INSTANT = lambda _seconds: None  # no real backoff sleeps in the demo


def _apps():
    """The downstream app clients (Google Workspace / Slack / Jira), as real-shaped mocks."""
    return {System.google_workspace: MockSaaS("google_workspace"),
            System.slack: MockSaaS("slack"),
            System.jira: MockSaaS("jira")}


def _worker(wid, dept, title, name="Jordan Lee"):
    return WorkerEvent(wid=wid, full_name=name, work_email=f"{wid.lower()}@helioshr.com",
                       department=dept, job_title=title, level="IC3", location="Austin",
                       worker_type="employee", manager_email="manager@helioshr.com",
                       effective_date="2026-07-15", event_type="joiner")


def _privileged_planner(worker):
    """Stand-in for what live Claude flagged on an 'IT Administrator': a plan touching okta-admin."""
    plan = AccessPlan(
        items=[AccessItem(system=System.okta, groups=["Everyone", "eng-all", "okta-admin"])],
        risk_tier=RiskTier.low,
        rationale="IT Administrator may need elevated Okta access (simulated offline).",
    )
    return plan, "demo-craft"


def _show(title, onboarder, result):
    print("\n" + "=" * 78)
    print(title)
    print(f"  outcome: {result.status}   (plan source: {result.plan_source}, run {result.correlation_id})")
    print("  audit trail:")
    print(onboarder.audit.render())


def main():
    # 1. clean joiner: birthright only, auto-approved, provisioned across all four systems
    o = Onboarder(okta=MockOkta(), freshservice=MockFreshservice(), apps=_apps(), sleep=_INSTANT)
    r = o.onboard(_worker("W1001", "Engineering", "Backend Engineer"))
    _show("1. CLEAN JOINER - Engineering birthright, auto-approved across 4 systems", o, r)

    # 2. privileged: plan touches okta-admin -> held for a human, NOT provisioned
    o = Onboarder(okta=MockOkta(), freshservice=MockFreshservice(), apps=_apps(),
                  planner=_privileged_planner, sleep=_INSTANT)
    r = o.onboard(_worker("W1002", "Engineering", "IT Administrator"))
    _show("2. PRIVILEGED - plan touches okta-admin, held for human approval", o, r)

    # 3. replay: the same hire event arrives twice -> second pass is idempotent
    o = Onboarder(okta=MockOkta(), freshservice=MockFreshservice(), apps=_apps(), sleep=_INSTANT)
    w = _worker("W1003", "Sales", "Account Executive")
    o.onboard(w)
    r = o.onboard(w)
    _show("3. REPLAY - same event again, idempotent (second pass skips every system)", o, r)

    # 4. partial failure: Okta keeps failing -> dead-letter, but the other apps still provision
    o = Onboarder(okta=MockOkta(fail_transient=99), freshservice=MockFreshservice(), apps=_apps(),
                  sleep=_INSTANT)
    r = o.onboard(_worker("W1004", "Finance", "Financial Analyst"))
    _show("4. PARTIAL FAILURE - Okta dead-letters, other apps succeed (never deleted)", o, r)
    print(f"\n  Freshservice ticket opened: \"{o.freshservice.tickets[-1]['subject']}\"")


if __name__ == "__main__":
    main()
