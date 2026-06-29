"""Canonical contracts. Bad input fails here, at the boundary, not deep in a provisioning call."""

from datetime import date
from enum import Enum

from pydantic import BaseModel


class WorkerType(str, Enum):
    employee = "employee"
    contingent = "contingent"  # separate object in Workday, different timing


class EventType(str, Enum):
    joiner = "joiner"
    mover = "mover"
    leaver = "leaver"


class WorkerEvent(BaseModel):
    wid: str                 # stable Workday id - our idempotency key
    full_name: str
    work_email: str
    department: str
    job_title: str
    level: str | None = None
    location: str
    worker_type: WorkerType
    manager_email: str
    effective_date: date     # may be in the future - hire entered now, starts later
    event_type: EventType


class System(str, Enum):
    okta = "okta"
    google_workspace = "google_workspace"
    slack = "slack"
    jira = "jira"


class RiskTier(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class AccessItem(BaseModel):
    system: System
    groups: list[str] = []
    license: str | None = None


class AccessPlan(BaseModel):
    """What Claude proposes. Schema-validated before policy ever sees it."""

    items: list[AccessItem]
    risk_tier: RiskTier   # advisory only - policy decides approval, never this field
    rationale: str
    # No approval_required by design: the model proposes, deterministic policy disposes.
