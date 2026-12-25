"""Unit tests for ForensicToolbox and Sentry tracing helpers."""

from __future__ import annotations

import unittest

from systrace_agent.fixtures import SCENARIOS
from systrace_agent.tools import ForensicToolbox


class TestForensicToolbox(unittest.TestCase):
    def test_windowed_log_dramatically_reduces_size(self) -> None:
        base_tb = ForensicToolbox("chromeos-sigill", mode="baseline")
        opt_tb = ForensicToolbox("chromeos-sigill", mode="optimized")

        raw_out, _ = base_tb.execute("inspect_kernel_logs", {})
        opt_out, _ = opt_tb.execute("inspect_kernel_logs", {})

        self.assertIn("SIGILL", raw_out)
        self.assertIn("SIGILL", opt_out)
        self.assertIn("WINDOWED LOG SUMMARY", opt_out)
        # Optimized tool output should be at least 80% smaller than raw dump
        self.assertLess(len(opt_out), len(raw_out) * 0.20)

    def test_dedup_cache_only_active_in_optimized_mode(self) -> None:
        opt_tb = ForensicToolbox("ufs2-mount-panic", mode="optimized")
        out1, hit1 = opt_tb.execute("inspect_storage_layout", {})
        out2, hit2 = opt_tb.execute("inspect_storage_layout", {})

        self.assertFalse(hit1)
        self.assertTrue(hit2)
        self.assertIn("CACHED_RESULT", out2)
        self.assertEqual(opt_tb.stats["cache_hits"], 1)
        self.assertEqual(opt_tb.stats["redundant_calls"], 1)

    def test_missing_config_gives_actionable_hint_in_optimized(self) -> None:
        base_tb = ForensicToolbox("oom-swap-thrash", mode="baseline")
        opt_tb = ForensicToolbox("oom-swap-thrash", mode="optimized")

        base_err, _ = base_tb.execute("inspect_config_file", {"path": "/etc/sysctl.conf"})
        opt_err, _ = opt_tb.execute("inspect_config_file", {"path": "/etc/sysctl.conf"})

        self.assertNotIn("Available inspectable", base_err)
        self.assertIn("/etc/sysctl.d/99-tune.conf", opt_err)

    def test_all_scenarios_present(self) -> None:
        for key in ("chromeos-sigill", "ufs2-mount-panic", "oom-swap-thrash"):
            self.assertIn(key, SCENARIOS)


if __name__ == "__main__":
    unittest.main()
