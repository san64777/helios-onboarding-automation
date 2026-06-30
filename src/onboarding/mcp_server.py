"""provisioning-mcp: a thin MCP server exposing the governed onboarding tools over stdio.

Why MCP (the governance argument, and the answer to "why not just a Python function"):
this server is the single place that holds the real credentials OUT of the LLM's context,
validates inputs against policy, makes each action idempotent, and audits every call. The same
governed tools are reused by the automated pipeline AND by a human in Claude Desktop / Cursor
("rerun onboarding for WID 1234", "what is W1002's status"). No AI client ever holds raw
Okta / Freshservice keys - that is the security boundary a plain function call would not give.

Transport: stdio (local; creds from the environment, no OAuth). We never write to stdout - it
would corrupt the JSON-RPC stream - so all logging goes to stderr. Run:
    PYTHONPATH=src python -m onboarding.mcp_server
"""

import logging
import sys
from dataclasses import asdict

from mcp.server.fastmcp import FastMCP

from .mocks import MockFreshservice, MockOkta, MockSaaS
from .orchestrator import Onboarder
from .schemas import System, WorkerEvent

logging.basicConfig(level=logging.INFO, stream=sys.stderr)  # stderr only, never stdout
logger = logging.getLogger("provisioning-mcp")

mcp = FastMCP("provisioning-mcp")

# Shared service state - holds the real clients out of the LLM's reach (mocks here, real SDKs in prod).
_okta = MockOkta()
_freshservice = MockFreshservice()
_apps = {System.google_workspace: MockSaaS("google_workspace"),
         System.slack: MockSaaS("slack"),
         System.jira: MockSaaS("jira")}
_onboarder = Onboarder(okta=_okta, freshservice=_freshservice, apps=_apps)


def _seed_worker(wid, dept, title):
    return WorkerEvent(wid=wid, full_name="Jordan Lee", work_email=f"{wid.lower()}@helioshr.com",
                       department=dept, job_title=title, level="IC3", location="Austin",
                       worker_type="employee", manager_email="manager@helioshr.com",
                       effective_date="2026-07-15", event_type="joiner")


# Stands in for the Workday adapter's normalized records.
_WORKERS = {
    "W1001": _seed_worker("W1001", "Engineering", "Backend Engineer"),
    "W1002": _seed_worker("W1002", "Finance", "Financial Analyst"),
}


@mcp.tool()
def get_worker(wid: str) -> dict:
    """Fetch the normalized worker record for a Workday ID."""
    worker = _WORKERS.get(wid)
    if worker is None:
        return {"error": f"no worker {wid}"}
    return worker.model_dump(mode="json")


@mcp.tool()
def onboard_worker(wid: str) -> dict:
    """Run the governed onboarding pipeline for a worker: plan -> govern -> approval gate ->
    provision -> audit. Privileged / SoD / high-risk plans are held for a human, not auto-provisioned."""
    worker = _WORKERS.get(wid)
    if worker is None:
        return {"error": f"no worker {wid}"}
    result = _onboarder.onboard(worker)
    return {"wid": result.wid, "correlation_id": result.correlation_id,
            "plan_source": result.plan_source, "status": result.status,
            "results": [asdict(r) for r in result.results]}


@mcp.tool()
def get_onboarding_status(wid: str) -> dict:
    """Read the per-worker provisioning state: every audited step for this worker's run."""
    cid = f"onb-{wid}"
    steps = [r.to_dict() for r in _onboarder.audit.records if r.correlation_id == cid]
    return {"wid": wid, "correlation_id": cid, "steps": steps}


@mcp.tool()
def open_ticket(subject: str, description: str) -> dict:
    """Open a Freshservice escalation ticket (manual follow-up / dead-letter)."""
    return _freshservice.open_ticket(subject=subject, description=description)


def main():
    logger.info("starting provisioning-mcp over stdio")
    mcp.run()  # stdio transport by default


if __name__ == "__main__":
    main()
