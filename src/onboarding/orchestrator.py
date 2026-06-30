"""The orchestrator: the n8n flow as a small, readable Python state machine.

event -> plan -> govern (reconcile + approval) -> approval gate -> provision -> audit -> notify.
Deterministic control flow lives here, never in the model. Dependencies are injected so the demo
and the tests can drive each path. One correlation_id per run threads the whole story together.
"""

import time
from dataclasses import dataclass, field

from .audit import AuditLog
from .planner import propose_plan
from .policy import govern
from .provisioning import ProvisioningResult, provision_app, provision_okta
from .schemas import System, WorkerEvent


@dataclass
class RunResult:
    wid: str
    correlation_id: str
    plan_source: str
    status: str                                      # completed | held_for_approval | dead_lettered
    results: list = field(default_factory=list)      # list[ProvisioningResult]


class Onboarder:
    """Runs one worker through the pipeline. Holds the shared state (processed store, audit, clients)
    so a replayed event hits the same idempotency store and the trail accumulates across runs."""

    def __init__(self, *, okta, freshservice, apps=None, planner=propose_plan, approver=None,
                 audit=None, sleep=time.sleep):
        self.okta = okta
        self.freshservice = freshservice
        self.apps = apps or {}            # {System: client} for downstream apps (google/slack/jira)
        self.planner = planner            # (worker) -> (AccessPlan, source); injectable for the demo
        self.approver = approver          # (worker, reasons) -> bool; None means "hold for a human"
        self.audit = audit or AuditLog()
        self.sleep = sleep                # retry backoff sleep; injectable so tests/demo run instant
        self.processed: set = set()

    def onboard(self, worker: WorkerEvent) -> RunResult:
        cid = f"onb-{worker.wid}"
        log = self.audit

        # 1. PLAN - the model (or fallback) proposes
        plan, source = self.planner(worker)
        log.record(actor="planner", action="plan_proposed", target=worker.wid, status="ok",
                   correlation_id=cid, detail=f"source={source} risk={plan.risk_tier.value}")

        # 2. GOVERN - reconcile out-of-catalog groups, then decide approval (deterministic)
        decision = govern(plan)
        for warning in decision.warnings:
            log.record(actor="policy", action="reconcile_dropped", target=worker.wid, status="warning",
                       correlation_id=cid, detail=warning)

        # 3. APPROVAL GATE - provisioning never starts before approval
        if decision.needs_approval:
            log.record(actor="policy", action="approval_required", target=worker.wid, status="blocked",
                       correlation_id=cid, detail="; ".join(decision.reasons))
            approved = self.approver(worker, decision.reasons) if self.approver else False
            if not approved:
                log.record(actor="approver", action="held", target=worker.wid, status="blocked",
                           correlation_id=cid, detail="awaiting human approval")
                return RunResult(worker.wid, cid, source, "held_for_approval")
            log.record(actor="approver", action="approved", target=worker.wid, status="ok",
                       correlation_id=cid, detail="human approved")

        # 4. PROVISION - only the reconciled, approved plan; Okta as identity master, the rest as apps
        results: list[ProvisioningResult] = []
        for item in decision.plan.items:
            if item.system == System.okta:
                result = provision_okta(worker, self.okta, processed=self.processed,
                                        freshservice=self.freshservice, sleep=self.sleep)
            elif item.system in self.apps:
                result = provision_app(worker, item.system.value, self.apps[item.system],
                                       processed=self.processed, freshservice=self.freshservice,
                                       sleep=self.sleep)
            else:
                log.record(actor=item.system.value, action="no_client", target=worker.wid, status="ok",
                           correlation_id=cid, detail="no provisioning client injected for this system")
                continue
            results.append(result)
            status = "failed" if result.status == "dead-lettered" else "ok"
            log.record(actor=item.system.value, action=result.status, target=worker.wid, status=status,
                       correlation_id=cid, detail=result.detail)

        # 5. NOTIFY - final state
        final = "dead_lettered" if any(r.status == "dead-lettered" for r in results) else "completed"
        log.record(actor="orchestrator", action="notify", target=worker.wid, status="ok",
                   correlation_id=cid, detail=f"onboarding {final}")
        return RunResult(worker.wid, cid, source, final, results)
