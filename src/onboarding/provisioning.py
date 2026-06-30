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


def _account(worker: WorkerEvent) -> dict:
    """A generic SCIM-style account payload for a downstream app (Google / Slack / Jira)."""
    return {"email": worker.work_email, "name": worker.full_name, "department": worker.department}


def _provision(worker: WorkerEvent, system: str, action: str, create, describe, *,
               processed: set, freshservice, attempts: int = 3, sleep=time.sleep) -> ProvisioningResult:
    """The shared reliability flow for any system: check-then-create (idempotent), retry transient,
    treat 409 as success, dead-letter on persistent failure. Never deletes a created account."""
    key = idempotency_key(worker.wid, system, action)
    if key in processed:                       # our own idempotency store
        return ProvisioningResult(system, "skipped", "already provisioned (idempotent)", key)

    try:
        try:
            resource = retry_with_backoff(create, attempts=attempts, sleep=sleep)
            detail = describe(resource)
        except AlreadyExists:                  # catch-409-and-fetch: also idempotent
            detail = "already exists (409), treated as success"
        processed.add(key)
        return ProvisioningResult(system, "provisioned", detail, key)
    except (TransientError, PermanentError) as e:
        ticket = freshservice.open_ticket(
            subject=f"Onboarding failed: {system} provisioning for {worker.full_name} ({worker.wid})",
            description=(f"{system} {action} failed after retries: {e}. "
                         "Worker marked partially provisioned and resumable; no account deleted."),
        )
        return ProvisioningResult(system, "dead-lettered", f"ticket #{ticket['id']}: {e}", key)


def provision_okta(worker: WorkerEvent, okta, *, processed: set, freshservice,
                   attempts: int = 3, sleep=time.sleep) -> ProvisioningResult:
    """Idempotently create+activate the Okta user (the identity master)."""
    return _provision(worker, "okta", "create_user",
                      lambda: okta.create_user(_okta_profile(worker)),
                      lambda user: f"created+activated user {user['id']}",
                      processed=processed, freshservice=freshservice, attempts=attempts, sleep=sleep)


def provision_app(worker: WorkerEvent, system: str, client, *, processed: set, freshservice,
                  attempts: int = 3, sleep=time.sleep) -> ProvisioningResult:
    """Idempotently provision a downstream app account (Google Workspace / Slack / Jira)."""
    return _provision(worker, system, "create",
                      lambda: client.create_account(_account(worker)),
                      lambda rec: f"created {system} account {rec['id']}",
                      processed=processed, freshservice=freshservice, attempts=attempts, sleep=sleep)
