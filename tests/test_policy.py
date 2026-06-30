"""Governance tests: the deterministic heart of the system, pinned so it cannot silently regress.

Includes the regression test for the ap-payments bug an adversarial review caught (a money-movement
entitlement that must never be auto-granted), the SoD conflict, the reconcile guardrail for both
groups and licenses, and the escalate-only risk rule.
Run: PYTHONPATH=src python -m unittest discover -s tests
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from onboarding.policy import CATALOG, PRIVILEGED, approval, govern, reconcile  # noqa: E402
from onboarding.schemas import AccessItem, AccessPlan, System  # noqa: E402


def _plan(items, risk="low"):
    return AccessPlan(items=items, risk_tier=risk, rationale="test")


class Catalog(unittest.TestCase):
    def test_ap_payments_is_privileged_never_birthright(self):
        # regression for the adversarial-review bug: ap-payments is money-movement and must be
        # requestable-privileged, never automatic birthright in any department.
        birthright = {(it.system, g) for items in CATALOG.values() for it in items for g in it.groups}
        self.assertNotIn((System.okta, "ap-payments"), birthright)
        self.assertIn((System.okta, "ap-payments"), PRIVILEGED)

    def test_plain_finance_hire_gets_no_money_movement(self):
        # behavioral regression: re-adding ap-payments to Finance birthright would fail this.
        decision = govern(_plan(CATALOG["Finance"]))
        granted = {g for item in decision.plan.items for g in item.groups}
        self.assertNotIn("ap-payments", granted)
        self.assertFalse(decision.needs_approval)


class Approval(unittest.TestCase):
    def test_clean_birthright_auto_approves(self):
        decision = govern(_plan(CATALOG["Engineering"]))
        self.assertFalse(decision.needs_approval)
        self.assertEqual(decision.warnings, [])

    def test_privileged_group_requires_approval(self):
        needs, reasons = approval(_plan([AccessItem(system="okta", groups=["Everyone", "okta-admin"])]))
        self.assertTrue(needs)
        self.assertTrue(any("privileged" in r for r in reasons))

    def test_sod_conflict_requires_approval(self):
        needs, reasons = approval(_plan([AccessItem(system="okta", groups=["ap-payments", "ap-approvers"])]))
        self.assertTrue(needs)
        self.assertTrue(any("segregation-of-duties" in r for r in reasons))

    def test_high_risk_escalates_low_does_not(self):
        item = [AccessItem(system="okta", groups=["Everyone"])]
        self.assertTrue(approval(_plan(item, risk="high"))[0])     # model can raise a flag
        self.assertFalse(approval(_plan(item, risk="low"))[0])     # but low never gates


class Reconcile(unittest.TestCase):
    def test_drops_out_of_catalog_group(self):
        clean, warnings = reconcile(_plan([AccessItem(system="okta", groups=["Everyone", "production_root"])]))
        groups = {g for item in clean.items for g in item.groups}
        self.assertIn("Everyone", groups)
        self.assertNotIn("production_root", groups)
        self.assertTrue(any("production_root" in w for w in warnings))

    def test_drops_hallucinated_license(self):
        clean, warnings = reconcile(_plan([AccessItem(system="google_workspace", license="Enterprise Plus (bogus)")]))
        self.assertNotIn("Enterprise Plus (bogus)", [it.license for it in clean.items])
        self.assertTrue(any("license" in w for w in warnings))

    def test_valid_license_survives(self):
        clean, warnings = reconcile(_plan([AccessItem(system="google_workspace", license="Business Standard")]))
        self.assertEqual([it.license for it in clean.items], ["Business Standard"])
        self.assertEqual(warnings, [])

    def test_drops_item_left_with_nothing(self):
        clean, _ = reconcile(_plan([AccessItem(system="jira", groups=["not-a-real-group"])]))
        self.assertEqual(clean.items, [])

    def test_govern_reconciles_then_approves(self):
        # one plan that exercises both layers: a hallucinated group dropped AND a privileged one gated
        decision = govern(_plan([AccessItem(system="okta", groups=["production_root", "okta-admin"])]))
        groups = {g for item in decision.plan.items for g in item.groups}
        self.assertNotIn("production_root", groups)     # reconciled out
        self.assertIn("okta-admin", groups)             # valid privileged, kept
        self.assertTrue(decision.needs_approval)        # then gated for a human


if __name__ == "__main__":
    unittest.main()
