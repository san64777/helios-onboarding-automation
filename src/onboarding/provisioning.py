"""Provisioning with reliability: idempotency, capped retry, and dead-letter (never auto-delete).

Written against an injected client (the mock today, a real Okta / MCP client in production).
Forward-progress over rollback: on persistent failure we open a ticket and mark the worker
resumable - we never delete an account we just created.
"""

import time
from dataclasses import dataclass

from .schemas import WorkerEvent


class TransientError(Exception):
    """Retryable: 429 / 5xx / timeout."""


class PermanentError(Exception):
    """Not retryable: a 4xx that will not get better on its own (bad request, forbidden)."""


class AlreadyExists(Exception):
    """409: the resource already exists. Idempotent success, not a failure."""


def idempotency_key(wid: str, system: str, action: str) -> str:
    """Stable per (worker, system, action) so a replayed event does not double-provision."""
    return f"{wid}:{system}:{action}"


def retry_with_backoff(fn, *, attempts: int = 3, base_delay: float = 0.5,
                       max_delay: float = 5.0, sleep=time.sleep):
    """Call fn(); retry on TransientError with capped exponential backoff.

    PermanentError is never retried. sleep is injectable so tests run instantly.
    """
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except TransientError:
            if attempt == attempts:
                raise
            sleep(min(base_delay * 2 ** (attempt - 1), max_delay))


@dataclass(frozen=True)
class ProvisioningResult:
    system: str
    status: str          # provisioned | skipped | dead-lettered
    detail: str
    idempotency_key: str


def _okta_profile(worker: WorkerEvent) -> dict:
    first, _, last = worker.full_name.partition(" ")
    return {"firstName": first, "lastName": last or first,
            "email": worker.work_email, "login": worker.work_email}


def provision_okta(worker: WorkerEvent, okta, *, processed: set, freshservice,
                   attempts: int = 3, sleep=time.sleep) -> ProvisioningResult:
    """Idempotently create+activate the Okta user; retry transient, dead-letter on persistent failure."""
    key = idempotency_key(worker.wid, "okta", "create_user")
    if key in processed:                       # check-then-create: our own idempotency store
        return ProvisioningResult("okta", "skipped", "already provisioned (idempotent)", key)

    try:
        try:
            user = retry_with_backoff(lambda: okta.create_user(_okta_profile(worker)),
                                      attempts=attempts, sleep=sleep)
            detail = f"created+activated user {user['id']}"
        except AlreadyExists:                  # catch-409-and-fetch: also idempotent
            detail = "user already exists (409), treated as success"
        processed.add(key)
        return ProvisioningResult("okta", "provisioned", detail, key)
    except (TransientError, PermanentError) as e:
        ticket = freshservice.open_ticket(
            subject=f"Onboarding failed: Okta provisioning for {worker.full_name} ({worker.wid})",
            description=(f"Okta create_user failed after retries: {e}. "
                         "Worker marked partially provisioned and resumable; no account deleted."),
        )
        return ProvisioningResult("okta", "dead-lettered", f"ticket #{ticket['id']}: {e}", key)
