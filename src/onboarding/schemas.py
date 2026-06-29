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
