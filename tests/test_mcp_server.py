"""MCP server smoke tests: tools are registered and the thin wrappers return the right shapes.

The heavy logic is tested elsewhere; here we just confirm the governed gateway is wired.
Run: PYTHONPATH=src python -m unittest discover -s tests
"""

import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from onboarding import mcp_server  # noqa: E402


class McpServer(unittest.TestCase):
    def test_tools_are_registered(self):
        names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
        self.assertEqual(names, {"get_worker", "onboard_worker", "get_onboarding_status", "open_ticket"})

    def test_get_worker_found_and_missing(self):
        self.assertEqual(mcp_server.get_worker("W1001")["wid"], "W1001")
        self.assertIn("error", mcp_server.get_worker("nope"))

    def test_onboard_then_status(self):
        out = mcp_server.onboard_worker("W1002")
        self.assertEqual(out["status"], "completed")
        status = mcp_server.get_onboarding_status("W1002")
        self.assertTrue(status["steps"])                       # audited steps exist
        self.assertEqual(status["correlation_id"], "onb-W1002")

    def test_open_ticket(self):
        ticket = mcp_server.open_ticket(subject="manual", description="please review")
        self.assertIn("id", ticket)


if __name__ == "__main__":
    unittest.main()
