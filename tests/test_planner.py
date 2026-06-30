"""Planner control-flow tests with a mocked Anthropic client.

The live call cannot run in CI / offline, so we fake the client and assert the branches
we own: valid -> claude, invalid-then-valid -> claude-repaired, invalid-twice / error -> fallback.
Run: PYTHONPATH=src python -m unittest discover -s tests
"""

import os
import sys
import unittest
from unittest.mock import patch

# make the src-layout package importable when run directly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from anthropic import AnthropicError  # noqa: E402

from onboarding.planner import fallback_plan, propose_plan  # noqa: E402
from onboarding.schemas import System, WorkerEvent  # noqa: E402

VALID = {"items": [{"system": "okta", "groups": ["Everyone", "eng-all"]}],
         "risk_tier": "low", "rationale": "standard eng access"}
INVALID = {"items": [{"system": "not_a_real_system", "groups": []}],
           "risk_tier": "low", "rationale": "bad system"}


class _Block:
    def __init__(self, data, type="tool_use", name="submit_access_plan", id="tu_1"):
        self.type, self.name, self.input, self.id = type, name, data, id


class _Response:
    def __init__(self, content):
        self.content = content


class _FakeClient:
    """Returns queued responses (or raises a queued exception) on each .messages.create()."""

    def __init__(self, queue):
        self._queue = list(queue)
        self.messages = self

    def create(self, **kwargs):
        item = self._queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _worker(dept="Engineering"):
    return WorkerEvent(wid="W1", full_name="Test Person", work_email="t@helioshr.com",
                       department=dept, job_title="Backend Engineer", level="IC3",
                       location="Austin", worker_type="employee", manager_email="m@helioshr.com",
                       effective_date="2026-07-15", event_type="joiner")


def _run(queue):
    """Call propose_plan with a key present and the Anthropic client faked to return `queue`."""
    with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}), \
            patch("anthropic.Anthropic", return_value=_FakeClient(queue)):
        return propose_plan(_worker())


class PlannerControlFlow(unittest.TestCase):
    def test_valid_first_call(self):
        plan, source = _run([_Response([_Block(VALID)])])
        self.assertEqual(source, "claude")
        self.assertEqual(plan.items[0].system, System.okta)

    def test_invalid_then_valid_is_repaired(self):
        plan, source = _run([_Response([_Block(INVALID)]), _Response([_Block(VALID)])])
        self.assertEqual(source, "claude-repaired")
        self.assertEqual(plan.items[0].system, System.okta)

    def test_invalid_twice_falls_back(self):
        plan, source = _run([_Response([_Block(INVALID)]), _Response([_Block(INVALID)])])
        self.assertEqual(source, "fallback")
        self.assertEqual(plan.model_dump(), fallback_plan(_worker()).model_dump())

    def test_api_error_falls_back(self):
        plan, source = _run([AnthropicError("model down")])
        self.assertEqual(source, "fallback")

    def test_no_tool_block_falls_back(self):
        plan, source = _run([_Response([])])
        self.assertEqual(source, "fallback")

    def test_no_api_key_falls_back_offline(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            plan, source = propose_plan(_worker())
        self.assertEqual(source, "fallback")

    def test_missing_sdk_falls_back(self):
        # key present but the optional anthropic SDK not importable -> must not crash onboarding
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}), \
                patch.dict(sys.modules, {"anthropic": None}):
            plan, source = propose_plan(_worker())
        self.assertEqual(source, "fallback")


if __name__ == "__main__":
    unittest.main()
