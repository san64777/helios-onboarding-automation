"""The Access Planner: Claude proposes an access plan; a deterministic fallback runs offline.

The model earns its place on messy inputs (ambiguous titles, roles not in the table) and on
the plain-language rationale. For a known department the fallback is enough - and it is also
the safety net when the model is unavailable or returns something that will not validate.
"""

from .policy import CATALOG
from .schemas import AccessPlan, RiskTier, WorkerEvent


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
