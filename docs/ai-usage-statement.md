# AI Usage Statement

*An honest account of how I used AI to build this project. This is an AI-forward role, so I used AI
heavily and deliberately. What I want to show is the division of labor: I owned the design, the
judgment calls, and the verification; AI accelerated the production. I can speak to every part of
the result regardless of who or what typed it.*

## Tools I used

- **Claude (via Claude Code)** as the primary build environment - research, architecture
  exploration, code generation, the documentation and diagram drafts, and adversarial self-review.
- **The Claude API** inside the product itself, as the access planner (Claude Sonnet 4.6).

## What I used them for, and where the human judgment was

- **Research and verification.** I used AI to gather facts about the stack (MCP, n8n, the
  provisioning APIs, Workday's trigger model), then verified each against current docs before
  trusting it. This caught several confident but stale claims an LLM asserts from memory: that
  Workday has a generic outbound webhook (it does not), that Slack SCIM is v1 (it is v2), and
  outdated Claude model names. I corrected all of them. The verification was the point; the
  first-pass research was not load-bearing on its own.
- **Design and architecture.** The system design was developed with AI as a thinking partner, but
  the decisions are mine and I can defend them: the LLM proposes and deterministic policy disposes;
  a single agent rather than a multi-agent swarm; the saga with forward-progress and no auto-delete;
  gating on over-provisioning rather than under-provisioning. AI helped me articulate these; the
  calls were mine.
- **Code generation.** AI generated the implementation under my direction, step by step. I set the
  shape of each piece, reviewed the output, ran it, and made the engineering decisions (the schema
  as the validation seam, the `govern` single entry point, typed transient-vs-permanent errors,
  injecting the retry sleep for testability). I did not hand-type every line, and the value was not
  in typing - it was in directing, reviewing, and verifying.
- **Documentation and diagrams.** AI drafted the writeup, the executive summary, the README, and the
  Mermaid diagram; I directed the content and edited them. The non-technical executive summary in
  particular I reviewed for plain language and accuracy.

## How I validated, refined, and overrode the outputs

- **Schema-validated every model output.** The planner's output is forced through a strict Pydantic
  schema with one bounded repair attempt and a deterministic fallback, so a malformed or
  out-of-policy plan can never reach a real system. This is the core of the integration, and it is
  defensive by design.
- **Tests and a runnable demo.** 46 unit tests cover the validation and repair loop, the governance
  engine (including a regression test that fails if the ap-payments money-movement entitlement is ever
  re-added to birthright, plus the segregation-of-duties check and the reconcile guardrail for both
  groups and licenses), provisioning reliability (retry, idempotency, 409-as-success, dead-letter),
  the audit log, and the end-to-end flows. The whole slice runs offline with one command. I also ran
  the planner against live Claude and committed the transcripts (docs/llm-examples.md) showing exactly
  where the model changes the governance outcome versus the deterministic fallback.
- **Adversarial self-review, which changed the work.** I ran a skeptical review of my own first
  architecture; it flagged an over-engineered, twelve-component design, and I cut it to one
  defensible vertical slice plus a specification for the rest. I ran a second adversarial review
  against the policy engine; it raised fourteen issues, of which I refuted thirteen and confirmed
  one by reproducing it myself: I had put a money-movement entitlement into a department's automatic
  access while the same code declared that entitlement sensitive, so a finance hire would have
  silently received it with no approval. I fixed it and pinned it with a regression test
  (tests/test_policy.py) that fails if it is ever re-added, so the one bug I personally found and
  fixed cannot silently come back. I did not act on the AI's findings without reproducing them.
- **Caught a silent-failure bug.** My first version swallowed an API error and quietly fell back. When
  a live call failed, I saw the symptom, found the swallowed error, and made the degradation log its
  reason. The "make it observable" fix is mine.

## Where I deliberately did not lean on AI

The access-governance judgment is human-owned: what counts as privileged, the exact condition that
forces human approval, the segregation-of-duties rules, and the reliability model (retry then
dead-letter, never auto-delete). I also overrode AI on scope: the strongest decision in this project
was cutting an AI-suggested over-engineered design down to something that actually runs and that I
can defend. The model proposes; it does not own the control flow or the access authority, and
neither did the AI that helped me build it.

## Honest limits

AI generated most of the implementation and the first drafts of these documents; my contribution was
the direction, the design and governance decisions, the reviews, the verification, and the judgment
about scope. I own the result and can speak to any part of it. Separately, the live Claude planner
depends on API credits and a key; the offline deterministic fallback exists precisely so the demo
never depends on that.
