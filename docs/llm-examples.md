# Where the LLM earns its place (live Claude vs the deterministic fallback)

The demo runs offline on a deterministic fallback planner so it never depends on an API key. That
raises a fair question: if the fallback is a department lookup, what does Claude actually add?

These are **real, live runs** of the planner (Claude Sonnet 4.6) next to the fallback for the same
worker. They are honest about where the model changes the outcome and where it does not.

Reproduce with a key in `.env`:
```bash
. .venv/bin/activate && set -a && . ./.env && set +a
PYTHONPATH=src python -c "from onboarding.planner import propose_plan, fallback_plan; ..."
```

## The key insight

`reconcile()` drops any group or license not already in the catalog, so the model **cannot invent
new access** - that is a deliberate guardrail. Its real degrees of freedom are the **advisory risk
tier** (which can summon a human but never wave one off) and the **plain-language rationale**. So
the place the LLM beats the lookup table is **catching ambiguous or risky roles the table would
auto-approve, and escalating them** - exactly the "raise a flag, never lower the bar" asymmetry.

## Example 1 - a privileged-sounding title (the model escalates; the table does not)

**Worker:** Engineering / IT Administrator / IC4

| | risk | approval | groups |
|---|---|---|---|
| **Fallback** | low | **auto-approved** | okta: Everyone, eng-all; slack: #general, #engineering; jira: jira-developers |
| **Claude** | **high** | **held for a human** | (same groups) |

> Claude: *"...an IT Administrator (IC4), a role that may require elevated system privileges beyond
> standard birthright access - flagged as high risk for human review to confirm standard Engineering
> access is sufficient and no sensitive admin groups (e.g., okta-admin, google-super-admin) are
> needed."*

The fallback would silently provision an IT Administrator with standard access. Claude recognized
the title implies elevated privilege and routed it to a human. Same grant, **different governance
outcome** - and the right one.

## Example 2 - a department not in the catalog (the model catches the gap)

**Worker:** Marketing / Growth Marketer / IC3

| | risk | approval | groups |
|---|---|---|---|
| **Fallback** | low | **auto-approved** | (none - Marketing is not in the catalog) |
| **Claude** | **high** | **held for a human** | (none) |

> Claude: *"...the Marketing department, which does not exist in the access catalog, so no
> catalog-defined groups can be proposed and a human reviewer should determine the appropriate
> access."*

Both correctly propose no groups. But the fallback **silently auto-approves an empty plan** (the new
hire gets nothing, with no flag), while Claude flags it high and sends it to a human. The model turns
a silent under-provisioning into a visible decision.

## Example 3 - a genuinely ambiguous title (honest: same outcome, richer judgment)

**Worker:** Sales / Sales Engineer / IC5

| | risk | approval | groups |
|---|---|---|---|
| **Fallback** | low | auto-approved | okta: Everyone, sales-all; slack: #general, #sales; jira: jira-users |
| **Claude** | medium | auto-approved | (same groups) |

> Claude: *"...the 'Sales Engineer' title has some engineering overlap but maps clearly enough to
> Sales that no sensitive groups are warranted, though the senior IC5 level and cross-functional
> nature of the role merit a medium risk tier for human review."*

Here the model reasoned about the cross-functional title and **reached the same access** as the
fallback. The delta is the recorded judgment and the medium-risk flag in the audit trail, not a
different grant. This is the honest boundary of the LLM's value in a tightly bounded design, and it
is why the deterministic fallback is a safe default rather than a liability.

## What this means for the design

The LLM is a safety net for the messy tail (privileged titles, roles outside the catalog, senior or
cross-functional hires), not the engine for the clean middle. Pairing a deterministic fallback with
an LLM that can only escalate is the conservative, auditable choice for something as high-stakes as
access provisioning.
