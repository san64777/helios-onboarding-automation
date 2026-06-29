"""Append-only audit trail: who did what, to whom, with what result.

Answers "who granted this access, why, and when" for any grant, and feeds recertification.
In production this is an immutable / WORM store; here it is an in-memory append-only log we can
print or dump as JSONL. Records are frozen - once written, a record cannot be changed - and the
log exposes only append + a read-only snapshot, so the trail is append-only by construction.
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class AuditRecord:
    actor: str            # who/what acted: planner | policy | okta | approver:<email>
    action: str           # what happened: plan_proposed | approval_required | provisioned
    target: str           # what it acted on: the wid, a system, a group
    status: str           # ok | warning | blocked | failed
    correlation_id: str   # ties every record of one onboarding run together
    detail: str = ""
    ts: str = field(default_factory=_utc_now_iso)

    def to_dict(self) -> dict:
        return asdict(self)


class AuditLog:
    """Append-only: no update, no delete - only append and read."""

    def __init__(self):
        self._records: list[AuditRecord] = []

    def record(self, *, actor: str, action: str, target: str, status: str,
               correlation_id: str, detail: str = "") -> AuditRecord:
        rec = AuditRecord(actor=actor, action=action, target=target, status=status,
                          correlation_id=correlation_id, detail=detail)
        self._records.append(rec)
        return rec

    @property
    def records(self) -> tuple:
        """Read-only snapshot; returning a tuple stops callers mutating the log."""
        return tuple(self._records)

    def to_jsonl(self) -> str:
        return "\n".join(json.dumps(r.to_dict()) for r in self._records)

    def render(self) -> str:
        """Human-readable lines for the demo run summary."""
        return "\n".join(
            f"  {r.ts}  [{r.status:7}] {r.actor}: {r.action} -> {r.target}"
            + (f"  ({r.detail})" if r.detail else "")
            for r in self._records
        )
