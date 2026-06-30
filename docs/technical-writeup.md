# Technical Writeup

## What this is

An AI-assisted employee-onboarding automation for HeliosHR. When Workday marks a worker active,
the system derives a normalized hire event, asks Claude to propose an access plan, validates and
reconciles that plan against a deterministic policy catalog, routes privileged or conflicting
access to a human, provisions the approved access idempotently across the SaaS stack, dead-letters
persistent failures to a Freshservice ticket, and records an append-only audit trail of every
decision and action. The same governed actions are exposed to AI tooling through an MCP server.

The whole design follows one principle: **Claude proposes, deterministic policy disposes,
deterministic orchestration executes.** The LLM is a bounded decision-maker, never the authority
over access.

## Key design decisions (and why)

**The LLM is a planner, not a controller.** Claude maps messy worker attributes to a structured
`AccessPlan` and writes a plain-language rationale - genuine judgment on ambiguous titles, levels,
and roles not in the table. It does *not* decide approval, retries, or escalation. The `AccessPlan`
schema has no `approval_required` field, so the model is structurally incapable of authorizing its
own access; that decision lives in deterministic code. The model output is validated with Pydantic;
an invalid plan triggers one bounded repair attempt, then a deterministic fallback that grants only
birthright access. A model outage therefore never blocks onboarding.

**A single agent, not a swarm.** Onboarding is a bounded, mostly-deterministic process. One agent
calling tools in sequence is simpler, cheaper, and easier to defend than a multi-agent system,
which would add coordination cost for no parallelism benefit.

**Governance is deterministic and two-tiered.** A versioned catalog defines birthright access
(automatic by department) and privileged access (requestable, always human-approved). `reconcile`
drops any group the model proposed that is not in the catalog - the guardrail against a hallucinated
entitlement - and records a warning. `approval` then requires a human if the plan touches a
privileged group, hits a segregation-of-duties conflict, or carries a high-risk flag. The model may
*raise* the risk flag to summon a human but can never lower the bar; we gate to prevent
over-provisioning (the security risk), not under-provisioning (a help-desk follow-up).

**The MCP server is one governed gateway with two consumers.** It holds the real credentials out of
the LLM's context, validates inputs, makes each call idempotent, and audits every call. Both the
automated pipeline and a human in Claude Desktop call the *same* tools, which is exactly the
"expose to AI tooling securely" requirement satisfied with a runnable artifact rather than a
description.

**SCIM via Okta is the intended provisioning pattern.** Driving provisioning through Okta as the
identity master means managing identity in one place rather than calling five app APIs directly;
direct app APIs are the fallback. The prototype provisions all four systems against real-shaped
mocks (Okta create+activate as the master, Google Workspace / Slack / Jira as downstream apps);
swapping the mocks for the live APIs and SCIM-via-Okta is the remaining step.

**Workday has no generic webhook.** This is stated honestly: the adapter simulates a Business-
Process outbound push or scheduled Reports-as-a-Service polling, is effective-date aware, and
dedupes replays.

## Reliability and data integrity

- **Idempotency** on a stable `wid:system:action` key plus catching the provider's 409, so a
  replayed hire event cannot create a duplicate account.
- **Retries** of transient errors (429/5xx/timeout) with capped exponential backoff; permanent
  errors (4xx) are never retried.
- **Saga with forward-progress, not rollback.** Onboarding is a multi-system transaction with no
  single commit. On persistent failure we retry, then dead-letter to a Freshservice ticket and mark
  the worker resumable. We never delete an account we just created.

## Governance and audit

Every onboarding writes an append-only trail: the plan and its source, reconcile warnings, the
approval decision and reasons, each provisioning call and its result, and the final state - all
threaded by one correlation id. Records are immutable once written and the log exposes only append
and a read-only snapshot, so it is append-only by construction (a WORM store in production). This
answers "who granted this access, why, and when" for any grant and feeds access recertification.

## What is wired vs specified

**Wired:** schemas, the Claude planner (live + offline), the policy engine, idempotent provisioning
across all four systems (Okta plus Google Workspace / Slack / Jira) with retry and dead-letter, the
audit log, the orchestrator, and the MCP server. 34 unit tests pass; `python -m onboarding.run` runs
four scenarios end to end offline, including a partial-failure case where one system dead-letters
while the others still provision.

**Specified, not wired (if I had another day):** swapping the real-shaped mocks for the live app
APIs and SCIM-via-Okta, the importable n8n workflow, the Mover and Leaver lifecycle, scheduled drift
reconciliation and access recertification, a secrets vault, and observability dashboards.

## What changes at scale

The Joiner path generalizes to Mover (grant new birthright and *revoke* stale entitlements to
control privilege creep) and Leaver (deactivate on the last working day with a retention window). A
scheduled reconciliation job re-polls Workday as the source of truth to catch missed events and
drift, and feeds periodic access recertification. The policy catalog becomes a versioned policy
service; the audit log becomes an immutable store; secrets move to a vault.

## Assumptions

No live credentials or sandboxed SaaS tenants; all targets are realistic mocks. Workday is the authoritative source for the worker lifecycle. Role-to-access
policy is predefined per department; a real deployment uses a versioned policy service.
