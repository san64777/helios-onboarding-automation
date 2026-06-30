# AI Usage Statement

*An honest account of how I used AI while building this project. I used AI deliberately, and the
more useful signal is where I verified it, overrode it, and where I deliberately did not use it.*

## How I used AI

- **Design and explanation, not bulk generation.** I used Claude as a design partner and reviewer
  and wrote the implementation myself, line by line, so I can defend every line. The point was
  understanding and ownership, not output volume.
- **Research and verification.** I used AI to gather facts about the stack (MCP, n8n, the
  provisioning APIs, Workday's trigger model) and then verified each against current docs before
  relying on it. This caught several confident but stale claims an LLM asserts from memory - for
  example that Workday has a generic webhook (it does not), that Slack SCIM is v1 (it is v2), and
  outdated Claude model names. I corrected all of them.
- **The product itself uses Claude** as the access planner, with tool-forced structured output that
  I validate against a strict schema. That validation seam - not trusting the model's raw output -
  is the core of the integration.

## Where AI judgment was checked, and corrected

- **I ran an adversarial review of my own first architecture.** It flagged the design as an
  over-engineered, twelve-component "cathedral." I cut it down to one defensible vertical slice plus
  a clear specification for the rest. Choosing to cut is the strongest judgment-over-AI signal in
  the project.
- **I ran an adversarial review against my policy engine after writing it.** It raised fourteen
  possible issues; I refuted thirteen and confirmed one by reproducing it: I had placed a
  money-movement entitlement into a department's automatic access while the same code declared that
  entitlement sensitive - so a finance hire would have silently received it with no approval. I
  verified the bug by hand, then fixed it (the entitlement is now always human-approved). I did not
  act on the AI's findings without reproducing them myself.
- **I caught a silent-failure bug during live testing.** My first version swallowed an API error and
  quietly fell back, hiding the real cause. When a live call failed on billing, I saw the symptom,
  found the swallowed error, and made the fallback log its reason - so a model outage is now visible,
  not invisible.

## Where I deliberately did not use AI

The access-governance decisions are human-owned engineering judgment, not model output: what counts
as privileged, the exact condition that forces human approval, the segregation-of-duties rules, and
the reliability model (retry then dead-letter, never auto-delete). The LLM proposes access plans; it
does not design the control flow, and it has no authority over approval, retries, or escalation.

## How I validated the work

Every model output is schema-validated with one bounded repair attempt and a deterministic fallback.
The system has 29 unit tests covering the validation and repair loop, provisioning reliability
(retry, idempotency, dead-letter), the append-only audit log, and the four end-to-end flows. The
slice runs offline with `python -m onboarding.run`. I also ran the planner against live Claude and
confirmed it reasons about ambiguous roles and flags privileged ones for human approval, exactly as
designed.

## Honest limits

The live Claude path depends on API credits and a working key; the offline fallback exists precisely
so the demo never depends on that. Four of the five target integrations are specified rather than
wired, and the orchestration is modeled as a Python state machine rather than a built n8n workflow.
These are deliberate scope choices, named in the technical writeup, not gaps I am hiding.
