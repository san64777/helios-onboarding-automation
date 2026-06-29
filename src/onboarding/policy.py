"""Deterministic governance: the authority the LLM is deliberately not trusted with.

reconcile() drops anything the model proposed that policy does not allow.
approval() decides - in code, never in the model - whether a human must sign off.
Call reconcile() first, then approval() on the cleaned plan.
"""

from dataclasses import dataclass

from .schemas import AccessItem, AccessPlan, RiskTier, System

# Birthright: granted automatically by department, no approval. The auto tier.
# Production = a versioned policy service; here = owned, reviewable data.
CATALOG: dict[str, list[AccessItem]] = {
    "Engineering": [
        AccessItem(system=System.okta, groups=["Everyone", "eng-all"]),
        AccessItem(system=System.google_workspace, license="Business Standard"),
        AccessItem(system=System.slack, groups=["#general", "#engineering"]),
        AccessItem(system=System.jira, groups=["jira-developers"]),
    ],
    "Sales": [
        AccessItem(system=System.okta, groups=["Everyone", "sales-all"]),
        AccessItem(system=System.google_workspace, license="Business Standard"),
        AccessItem(system=System.slack, groups=["#general", "#sales"]),
        AccessItem(system=System.jira, groups=["jira-users"]),
    ],
    "Finance": [
        AccessItem(system=System.okta, groups=["Everyone", "finance-all"]),
        AccessItem(system=System.google_workspace, license="Business Standard"),
        AccessItem(system=System.slack, groups=["#general", "#finance"]),
        AccessItem(system=System.jira, groups=["jira-users"]),
    ],
}

# Valid to request, but always route to a human. Survive reconcile; trigger approval.
PRIVILEGED: set[tuple[System, str]] = {
    (System.okta, "okta-admin"),
    (System.okta, "ap-payments"),   # money-movement: requestable, never birthright
    (System.okta, "ap-approvers"),
    (System.jira, "jira-administrators"),
    (System.google_workspace, "google-super-admin"),
}

# Toxic combinations: one person must not hold both at once (segregation of duties).
SOD_CONFLICTS: list[tuple[str, str]] = [
    ("ap-payments", "ap-approvers"),  # raise payments AND approve them
]


def _allowlist() -> set[tuple[System, str]]:
    """Every (system, group) policy permits: birthright plus requestable-privileged."""
    allowed = set(PRIVILEGED)
    for items in CATALOG.values():
        for item in items:
            for group in item.groups:
                allowed.add((item.system, group))
    return allowed


def reconcile(plan: AccessPlan) -> tuple[AccessPlan, list[str]]:
    """Drop any (system, group) not in the allowlist. The guardrail vs a hallucinated grant."""
    allowed = _allowlist()
    warnings: list[str] = []
    clean_items: list[AccessItem] = []
    for item in plan.items:
        kept = [g for g in item.groups if (item.system, g) in allowed]
        for g in item.groups:
            if (item.system, g) not in allowed:
                warnings.append(f"dropped out-of-catalog group {item.system.value}:{g}")
        clean_items.append(item.model_copy(update={"groups": kept}))
    return plan.model_copy(update={"items": clean_items}), warnings


def approval(plan: AccessPlan) -> tuple[bool, list[str]]:
    """Deterministic: does a human have to sign off? The model never decides this."""
    reasons: list[str] = []

    # 1. any privileged group present
    for item in plan.items:
        for g in item.groups:
            if (item.system, g) in PRIVILEGED:
                reasons.append(f"privileged group: {item.system.value}:{g}")

    # 2. any segregation-of-duties pair both held
    held = {g for item in plan.items for g in item.groups}
    for a, b in SOD_CONFLICTS:
        if a in held and b in held:
            reasons.append(f"segregation-of-duties conflict: {a} + {b}")

    # 3. the model may ESCALATE via its advisory risk hint, but never de-escalate
    if plan.risk_tier == RiskTier.high:
        reasons.append("planner flagged high risk")

    return (len(reasons) > 0, reasons)


@dataclass(frozen=True)
class Decision:
    """The governed result. `plan` is the cleaned plan - the only one safe to provision."""

    plan: AccessPlan
    warnings: list[str]      # out-of-catalog groups dropped, for the audit trail
    needs_approval: bool
    reasons: list[str]


def govern(plan: AccessPlan) -> Decision:
    """The single safe entry point: reconcile THEN approve, so the order can't be wrong."""
    clean, warnings = reconcile(plan)
    needs, reasons = approval(clean)
    return Decision(plan=clean, warnings=warnings, needs_approval=needs, reasons=reasons)
