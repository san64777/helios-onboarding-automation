"""Real-shaped fakes standing in for external systems.

These are clearly mocks, but provisioning.py is written against them as if they were the real
Okta / Freshservice clients - so swapping in a real SDK (or the MCP tools) is a drop-in change.
"""

import os

from .provisioning import AlreadyExists, PermanentError, TransientError


class MockOkta:
    """Mimics Okta create+activate: returns a user, 409s on a duplicate login, and can be told
    to fail transiently N times (then succeed) or fail permanently - to exercise the reliability path."""

    def __init__(self, *, fail_transient: int = 0, fail_permanent: bool = False):
        self._users: dict[str, dict] = {}
        self._fail_transient = fail_transient
        self._fail_permanent = fail_permanent
        self._attempts = 0
        # creds come from the environment, never hardcoded; demo defaults keep it runnable offline
        self.org_url = os.environ.get("OKTA_ORG_URL", "https://example.okta.com")
        self._token = os.environ.get("OKTA_API_TOKEN", "demo-token")

    def create_user(self, profile: dict, activate: bool = True) -> dict:
        if self._fail_permanent:
            raise PermanentError("400 invalid profile")
        if self._attempts < self._fail_transient:
            self._attempts += 1
            raise TransientError("503 service unavailable")
        login = profile["login"]
        if login in self._users:
            raise AlreadyExists(f"409 user {login} already exists")
        user = {"id": f"00u{len(self._users) + 1:04d}",
                "status": "ACTIVE" if activate else "STAGED", "profile": profile}
        self._users[login] = user
        return user


class MockSaaS:
    """Mimics a downstream app (Google Workspace / Slack / Jira): create_account, 409 on a
    duplicate, configurable transient/permanent failure. Stands in for the app API or SCIM endpoint."""

    def __init__(self, system: str, *, fail_transient: int = 0, fail_permanent: bool = False):
        self.system = system
        self._accounts: dict[str, dict] = {}
        self._fail_transient = fail_transient
        self._fail_permanent = fail_permanent
        self._attempts = 0

    def create_account(self, account: dict) -> dict:
        if self._fail_permanent:
            raise PermanentError(f"400 invalid account for {self.system}")
        if self._attempts < self._fail_transient:
            self._attempts += 1
            raise TransientError(f"503 {self.system} unavailable")
        email = account["email"]
        if email in self._accounts:
            raise AlreadyExists(f"409 {self.system} account {email} already exists")
        rec = {"id": f"{self.system}-{len(self._accounts) + 1:04d}", "account": account}
        self._accounts[email] = rec
        return rec


class MockFreshservice:
    """Mimics Freshservice ticket creation - the dead-letter / escalation sink."""

    def __init__(self):
        self.tickets: list[dict] = []

    def open_ticket(self, *, subject: str, description: str, priority: str = "high") -> dict:
        ticket = {"id": len(self.tickets) + 1, "subject": subject,
                  "description": description, "priority": priority}
        self.tickets.append(ticket)
        return ticket
