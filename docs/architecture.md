# Architecture

The guiding principle: **Claude proposes, deterministic policy disposes, deterministic
orchestration executes.** The LLM is a bounded decision-maker; it never holds authority over access.

```mermaid
flowchart TD
    WD["Workday HRIS - system of record"]
    WD -->|"no generic webhook: BP-outbound push or RaaS polling"| ADP["Workday Event Adapter - normalize to WorkerEvent, dedupe replays"]
    ADP --> ORC["Orchestrator - n8n flow, modeled as a Python state machine"]

    ORC -->|"1. propose"| LLM["Claude Access Planner - tool-forced, schema-validated, one bounded repair, offline fallback"]
    LLM -->|"AccessPlan proposal"| ORC

    ORC -->|"2. govern (deterministic)"| POL["Policy engine - reconcile out-of-catalog groups, then decide approval"]
    POL --> GATE{"privileged or SoD or high-risk?"}
    GATE -->|"yes"| HUM["Human approver - Slack send-and-wait"]
    GATE -->|"no - birthright"| PROV["Provisioning - idempotent, retry with backoff"]
    HUM -->|"approved"| PROV
    HUM -->|"rejected or timeout"| DL

    PROV -->|"3. execute (direct app / SCIM clients)"| OKTA["Okta create+activate - identity master"]
    PROV --> OTHERS["Google Workspace / Slack / Jira - downstream apps"]
    PROV -->|"persistent failure"| DL["Dead-letter - Freshservice ticket, mark resumable, never auto-delete"]

    ORC --> AUD["Append-only audit log - one correlation_id per run; event, plan, decision, approvals, tool calls, result"]

    MCP["MCP server (front door) - exposes get_worker, onboard_worker, get_onboarding_status, open_ticket<br/>reuses the SAME governed pipeline; real creds out of the LLM"]
    ADMIN["IT admin in Claude Desktop / Cursor"] --> MCP
    MCP -->|"runs the same governed flow"| ORC
```

## How to read it

- **Workday has no generic outbound webhook.** The adapter simulates the two real options: a
  Business-Process outbound push, or scheduled Reports-as-a-Service polling. It is effective-date
  aware (a hire entered today may start next month) and dedupes replays by worker id.
- **The LLM seam is narrow.** Claude proposes a structured `AccessPlan` and a rationale. The output
  is schema-validated; an invalid plan gets one repair attempt, then a deterministic fallback.
- **Governance is deterministic.** `reconcile` drops any group not in the policy catalog (the
  guardrail against a hallucinated entitlement). `approval` then decides - in code, never in the
  model - whether a human must sign off (privileged group, segregation-of-duties conflict, or a
  high-risk flag the model may *raise* but never lower).
- **Provisioning is idempotent and forward-progress.** A replayed event does not double-provision;
  persistent failure dead-letters to a ticket and marks the worker resumable rather than deleting
  the accounts already created.
- **The MCP server is a front door, not an egress gateway.** It exposes four tools - `get_worker`,
  `onboard_worker`, `get_onboarding_status`, `open_ticket` - that re-run the *same* governed pipeline
  the Workday trigger runs (the same plan, policy, approval, provisioning, and audit). A human in
  Claude Desktop and the automated trigger therefore share one governed path, and no AI client ever
  holds raw creds. Provisioning itself talks to the app clients directly, not through the MCP server.
- **Everything is audited.** One append-only trail per onboarding answers "who granted this access,
  why, and when."
