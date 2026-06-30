"""The Access Planner: Claude proposes an access plan; a deterministic fallback runs offline.

The model earns its place on messy inputs (ambiguous titles, roles not in the table) and on
the plain-language rationale. For a known department the fallback is enough - and it is also
the safety net when the model is unavailable or returns something that will not validate.
"""

import json
import logging
import os

from .policy import CATALOG, PRIVILEGED
from .schemas import AccessPlan, RiskTier, WorkerEvent

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-sonnet-4-6"  # Sonnet 4.6 for the planning/judgment step
_TOOL_NAME = "submit_access_plan"


def fallback_plan(worker: WorkerEvent) -> AccessPlan:
    """Deterministic birthright from the catalog. Runs with no API key; the safety net.

    Returns copies, not the shared CATALOG objects, so nothing downstream can mutate policy.
    """
    items = [item.model_copy() for item in CATALOG.get(worker.department, [])]
    if items:
        rationale = f"Offline planner: deterministic birthright for {worker.department}."
    else:
        rationale = f"Offline planner: no catalog entry for '{worker.department}', proposing nothing."
    return AccessPlan(items=items, risk_tier=RiskTier.low, rationale=rationale)


# --- the live Claude call ---------------------------------------------------

_SYSTEM_PROMPT = """You are the access planner for HeliosHR employee onboarding. Given a new worker \
and the access catalog, propose the access they should receive on day one.

Rules:
- Only propose systems and groups that appear in the catalog. Do not invent groups.
- You PROPOSE access. You never decide whether a human must approve it.
- risk_tier is an advisory hint only. Use "high" when the role is ambiguous, senior, or maps
  poorly to the catalog, so a human takes a look. You can raise a flag; you cannot lower the bar.
- The sensitive groups below may be proposed only when the role clearly warrants it; including
  any of them forces human approval downstream.
- Write a one-sentence, plain-language rationale a non-technical approver could read.
- Respond only by calling submit_access_plan.

Catalog (birthright access by department):
{catalog}

Sensitive groups (proposing any of these forces human approval):
{privileged}"""


def _catalog_context() -> str:
    """The full catalog as JSON - all departments, so the model can reason about
    cross-functional or ambiguous roles (where it earns its place over a lookup table)."""
    cat = {
        dept: [
            {"system": it.system.value, "groups": it.groups, "license": it.license}
            for it in items
        ]
        for dept, items in CATALOG.items()
    }
    return json.dumps(cat, indent=2)


def _privileged_context() -> str:
    return ", ".join(
        f"{system.value}:{group}"
        for system, group in sorted(PRIVILEGED, key=lambda sg: (sg[0].value, sg[1]))
    )


def _worker_context(w: WorkerEvent) -> str:
    return (
        "New worker:\n"
        f"- name: {w.full_name}\n"
        f"- department: {w.department}\n"
        f"- job_title: {w.job_title}\n"
        f"- level: {w.level or 'unspecified'}\n"
        f"- location: {w.location}\n"
        f"- worker_type: {w.worker_type.value}\n\n"
        "Propose their day-one access."
    )


def propose_plan(worker: WorkerEvent) -> tuple[AccessPlan, str]:
    """Claude proposes a plan (tool-forced, schema-validated, one bounded repair).

    Returns (plan, source) where source is one of: claude, claude-repaired, fallback.
    The plan is always a valid AccessPlan; an unusable response degrades to the fallback,
    so a model outage never blocks onboarding.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return fallback_plan(worker), "fallback"

    try:
        from anthropic import Anthropic, AnthropicError
    except ImportError:
        # the SDK is optional (see requirements.txt); a key set without it must not crash onboarding
        logger.warning("planner: anthropic SDK not installed, using fallback")
        return fallback_plan(worker), "fallback"

    from pydantic import ValidationError

    client = Anthropic(api_key=api_key)
    model = os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL)
    system = _SYSTEM_PROMPT.format(catalog=_catalog_context(), privileged=_privileged_context())
    tool = {
        "name": _TOOL_NAME,
        "description": "Submit the proposed day-one access plan for the worker.",
        "input_schema": AccessPlan.model_json_schema(),
    }
    messages = [{"role": "user", "content": _worker_context(worker)}]

    try:
        for source in ("claude", "claude-repaired"):  # original + one bounded repair
            response = client.messages.create(
                model=model,
                max_tokens=1024,
                temperature=0,  # deterministic, auditable planning - not creative variety
                system=system,
                messages=messages,
                tools=[tool],
                tool_choice={"type": "tool", "name": _TOOL_NAME},
            )
            block = next(
                (b for b in response.content if b.type == "tool_use" and b.name == _TOOL_NAME),
                None,
            )
            if block is None:
                logger.warning("planner: model returned no %s tool call, using fallback", _TOOL_NAME)
                break
            try:
                return AccessPlan.model_validate(block.input), source
            except ValidationError as e:
                # hand the error back once; the loop's second pass is the repair
                logger.warning("planner: model plan failed validation (%s), repairing: %s", source, e)
                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": [{
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "is_error": True,
                    "content": f"Plan failed validation: {e}. Correct it and call {_TOOL_NAME} again.",
                }]})
    except AnthropicError as e:
        # degrade, never crash onboarding - but make the reason visible, never silent
        logger.warning("planner: Claude unavailable (%s), using fallback", type(e).__name__)

    return fallback_plan(worker), "fallback"

