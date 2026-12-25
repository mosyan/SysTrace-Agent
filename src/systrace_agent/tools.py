"""Read-only forensic tools for SysTrace-Agent (both baseline-naive and trace-optimized implementations)."""

from __future__ import annotations

import json
import re
import subprocess
import time
from typing import Any

from .fixtures import SCENARIOS

CRITICAL_PATTERN = re.compile(
    r"(ERROR|CRITICAL|WARNING|SIGILL|SIGABRT|trap invalid opcode|Out of memory|oom_reaper|kswapd|mismatch|EINTEGRITY|DUP ROOT|CPU0:|flags:)",
    re.IGNORECASE,
)


def _run_readonly_cmd(cmd: list[str], timeout: int = 5) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        return out.strip() or "(no output)"
    except Exception as exc:
        return f"Command failed: {exc}"


class ForensicToolbox:
    """Executes forensic tools against either a reproducible fixture or the live Linux host."""

    def __init__(self, scenario: str, mode: str) -> None:
        self.scenario = scenario
        self.mode = mode  # "baseline" or "optimized"
        self.fixture = None if scenario == "live" else SCENARIOS[scenario]
        self._cache: dict[str, str] = {}
        self.stats = {
            "tool_calls": 0,
            "cache_hits": 0,
            "redundant_calls": 0,
            "tool_errors": 0,
            "raw_chars_returned": 0,
        }
        self._seen_calls: set[str] = set()

    @staticmethod
    def tool_schemas() -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": "inspect_kernel_logs",
                    "description": "Read kernel and crash logs for the incident. Optional keyword filter.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "keyword": {
                                "type": "string",
                                "description": "Optional filter keyword (e.g. 'SIGILL', 'ufs', 'oom'). Leave empty for full log.",
                            }
                        },
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "inspect_storage_layout",
                    "description": "Inspect block devices, partitions, filesystems, and mount/swap states.",
                    "parameters": {"type": "object", "properties": {}, "required": []},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "inspect_service_health",
                    "description": "Inspect active/failed systemd services and daemon states.",
                    "parameters": {"type": "object", "properties": {}, "required": []},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "inspect_config_file",
                    "description": "Read a specific system configuration file (read-only).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Absolute path to config file (e.g. '/etc/ld.so.preload', '/etc/fstab').",
                            }
                        },
                        "required": ["path"],
                    },
                },
            },
        ]

    def execute(self, tool_name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        """Execute a tool and return `(result_text, cache_hit)`."""
        self.stats["tool_calls"] += 1
        cache_key = f"{tool_name}:{json.dumps(arguments, sort_keys=True)}"

        if cache_key in self._seen_calls:
            self.stats["redundant_calls"] += 1
        self._seen_calls.add(cache_key)

        # Trace-driven fix #2: Deduplication cache in optimized mode
        if self.mode == "optimized" and cache_key in self._cache:
            self.stats["cache_hits"] += 1
            cached = self._cache[cache_key]
            return f"[CACHED_RESULT - identical call already executed]\n{cached}", True

        # Realistic I/O latency simulation for deterministic fixture benchmarking
        if self.fixture is not None:
            time.sleep(0.18 if self.mode == "baseline" else 0.06)

        if tool_name == "inspect_kernel_logs":
            result = self._inspect_kernel_logs(arguments.get("keyword", ""))
        elif tool_name == "inspect_storage_layout":
            result = self._inspect_storage_layout()
        elif tool_name == "inspect_service_health":
            result = self._inspect_service_health()
        elif tool_name == "inspect_config_file":
            result = self._inspect_config_file(arguments.get("path", ""))
        else:
            self.stats["tool_errors"] += 1
            result = f"ERROR: Unknown tool '{tool_name}'."

        self.stats["raw_chars_returned"] += len(result)
        if self.mode == "optimized":
            self._cache[cache_key] = result
        return result, False

    def _inspect_kernel_logs(self, keyword: str) -> str:
        if self.fixture is None:
            raw = _run_readonly_cmd(["journalctl", "-n", "300", "--no-pager"])
        else:
            raw = self.fixture.kernel_log

        lines = raw.splitlines()

        if self.mode == "baseline":
            # ANTI-PATTERN #1: Dumps entire unfiltered raw log into LLM context (Token Explosion!)
            if keyword:
                filtered = [ln for ln in lines if keyword.lower() in ln.lower()]
                if not filtered:
                    self.stats["tool_errors"] += 1
                    # ANTI-PATTERN #2: Ambiguous error message encourages retry loops
                    return "No matching lines."
                return "\n".join(filtered)
            return raw

        # OPTIMIZED FIX #1: Structured severity-filtered windowing + noise summary
        matched_indices: list[int] = []
        for idx, ln in enumerate(lines):
            if CRITICAL_PATTERN.search(ln) or (keyword and keyword.lower() in ln.lower()):
                matched_indices.append(idx)

        if not matched_indices:
            return (
                f"Scanned {len(lines)} log lines; 0 lines matched keyword='{keyword}'. "
                "Try calling inspect_kernel_logs with empty keyword to view critical events."
            )

        selected: set[int] = set()
        for idx in matched_indices:
            for offset in (-1, 0, 1):
                if 0 <= idx + offset < len(lines):
                    selected.add(idx + offset)

        windowed = [f"L{i + 1}: {lines[i]}" for i in sorted(selected)]
        header = (
            f"[WINDOWED LOG SUMMARY: {len(matched_indices)} critical/matching events extracted "
            f"out of {len(lines)} total lines; {len(lines) - len(selected)} noisy heartbeat/info lines omitted]"
        )
        return header + "\n" + "\n".join(windowed)

    def _inspect_storage_layout(self) -> str:
        if self.fixture is None:
            return _run_readonly_cmd(["lsblk", "-o", "NAME,SIZE,FSTYPE,MOUNTPOINTS"])
        return self.fixture.storage_layout

    def _inspect_service_health(self) -> str:
        if self.fixture is None:
            return _run_readonly_cmd(["systemctl", "--failed", "--no-pager"])
        return self.fixture.service_health

    def _inspect_config_file(self, path: str) -> str:
        if not path:
            self.stats["tool_errors"] += 1
            return "ERROR: 'path' argument is required."
        if self.fixture is None:
            # Safe allowlist for live host
            allowed = {"/etc/fstab", "/etc/sysctl.conf", "/etc/default/grub"}
            if path not in allowed:
                self.stats["tool_errors"] += 1
                return f"ERROR: Live mode only allows reading: {sorted(allowed)}"
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    return f.read()[:4000]
            except Exception as exc:
                self.stats["tool_errors"] += 1
                return f"ERROR reading {path}: {exc}"

        if path in self.fixture.config_files:
            return f"=== {path} ===\n{self.fixture.config_files[path]}"

        self.stats["tool_errors"] += 1
        if self.mode == "baseline":
            # ANTI-PATTERN #2: Vague error causes agent to guess paths & retry
            return f"File not found: {path}"
        # OPTIMIZED FIX #3: Actionable error with exact available paths prevents blind retries
        available = ", ".join(sorted(self.fixture.config_files.keys()))
        return f"File not found: {path}. Available inspectable config files: {available}"
