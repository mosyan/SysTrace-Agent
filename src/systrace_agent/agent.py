"""Core ReAct Agent loop for SysTrace-Agent with Sentry Agent Tracing (baseline vs optimized)."""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import sentry_sdk
from sentry_sdk.consts import SPANDATA
from sentry_sdk.traces import SpanStatus
from openai import OpenAI

from .config import Settings
from .fixtures import SCENARIOS
from .tools import ForensicToolbox
from .tracing import (
    record_llm_usage,
    trace_agent_run,
    trace_llm_chat,
    trace_tool_call,
)

BASELINE_SYSTEM_PROMPT = (
    "You are a Linux system diagnostics agent. Use the provided tools to investigate the incident "
    "and diagnose the root cause. Always call tools one at a time if needed and inspect logs thoroughly."
)

OPTIMIZED_SYSTEM_PROMPT = (
    "You are SysTrace-Agent, a precision Linux/cross-OS forensics engineer.\n"
    "Rules:\n"
    "1. Batch independent read-only tool calls in a SINGLE turn (e.g., call inspect_kernel_logs, "
    "inspect_storage_layout, inspect_service_health, and inspect_config_file together).\n"
    "2. Never call the same tool with identical arguments twice.\n"
    "3. Produce a concise, structured Root Cause Analysis + exact actionable fix commands."
)


@dataclass
class AgentRunResult:
    mode: str
    scenario: str
    model: str
    trace_id: str | None
    duration_sec: float
    llm_turns: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    tool_calls: int
    cache_hits: int
    redundant_calls: int
    tool_errors: int
    raw_tool_chars: int
    final_answer: str
    status: str = "ok"
    error_message: str | None = None


class SysTraceAgent:
    """Autonomous forensics agent supporting `baseline` (naive) and `optimized` (trace-hardened) modes."""

    def __init__(self, settings: Settings, mode: str = "baseline", max_turns: int = 8) -> None:
        self.settings = settings
        self.mode = mode
        self.max_turns = max_turns
        self.client = OpenAI(
            api_key=settings.llm_api_key or "dummy-key",
            base_url=settings.llm_base_url,
        )

    def run(self, scenario: str, custom_prompt: str | None = None) -> AgentRunResult:
        if scenario != "live" and scenario not in SCENARIOS:
            raise ValueError(f"Unknown scenario '{scenario}'. Available: {list(SCENARIOS.keys()) + ['live']}")

        prompt = custom_prompt or (
            SCENARIOS[scenario].user_prompt
            if scenario != "live"
            else "Inspect this live Linux workstation's logs, storage layout, and failed services, then summarize any issues."
        )

        toolbox = ForensicToolbox(scenario=scenario, mode=self.mode)
        system_prompt = BASELINE_SYSTEM_PROMPT if self.mode == "baseline" else OPTIMIZED_SYSTEM_PROMPT

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ]

        total_in = 0
        total_out = 0
        llm_turns = 0
        final_answer = ""
        trace_id: str | None = None
        run_status = "ok"
        error_message: str | None = None
        t0 = time.perf_counter()

        with trace_agent_run(
            agent_name="SysTrace-Agent",
            mode=self.mode,
            scenario=scenario,
            model=self.settings.llm_model,
            user_prompt=prompt,
        ) as root_span:
            trace_id = getattr(root_span, "trace_id", None)

            for turn in range(1, self.max_turns + 1):
                llm_turns = turn

                # 1. LLM Call Span (ended BEFORE running tools so tool latency isn't merged into LLM span!)
                try:
                    with trace_llm_chat(
                        model=self.settings.llm_model,
                        provider=self.settings.llm_provider,
                        turn_index=turn,
                        messages=messages,
                        parent_span=root_span,
                    ) as llm_span:
                        try:
                            resp = self.client.chat.completions.create(
                                model=self.settings.llm_model,
                                messages=messages,
                                tools=toolbox.tool_schemas(),
                                tool_choice="auto",
                                temperature=0.1,
                            )
                        except Exception as exc:
                            llm_span.status = SpanStatus.ERROR
                            llm_span.set_attribute("error.type", type(exc).__name__)
                            llm_span.set_attribute("error.message", str(exc)[:1000])
                            raise
                        msg = resp.choices[0].message
                        usage = getattr(resp, "usage", None)
                        in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
                        out_tok = int(getattr(usage, "completion_tokens", 0) or 0)
                        total_in += in_tok
                        total_out += out_tok

                        resp_model = getattr(resp, "model", None) or self.settings.llm_model
                        content_text = msg.content or ""
                        tool_calls = msg.tool_calls or []
                        record_llm_usage(
                            llm_span,
                            resp_model,
                            in_tok,
                            out_tok,
                            content_text,
                            tool_calls_count=len(tool_calls),
                        )
                except Exception as exc:
                    run_status = "error"
                    error_message = f"{type(exc).__name__}: {exc}"
                    root_span.status = SpanStatus.ERROR
                    root_span.set_attribute("error.type", type(exc).__name__)
                    root_span.set_attribute("error.message", str(exc)[:1000])
                    sentry_sdk.capture_exception(exc)
                    break

                # Append assistant message to conversation history
                assistant_msg: dict[str, Any] = {"role": "assistant", "content": content_text}
                if tool_calls:
                    assistant_msg["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in tool_calls
                    ]
                messages.append(assistant_msg)

                if not tool_calls:
                    final_answer = content_text
                    break

                # 2. Tool Execution Spans (sequential in baseline; parallel in optimized!)
                if self.mode == "optimized" and len(tool_calls) > 1:
                    results = self._run_tools_parallel(toolbox, tool_calls, parent_span=root_span)
                else:
                    results = self._run_tools_sequential(toolbox, tool_calls, parent_span=root_span)

                for tc_id, tool_output in results:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc_id,
                            "content": tool_output,
                        }
                    )

            # Attach summary metrics on root agent span
            root_span.set_attributes(
                {
                    SPANDATA.GEN_AI_USAGE_INPUT_TOKENS: total_in,
                    SPANDATA.GEN_AI_USAGE_OUTPUT_TOKENS: total_out,
                    SPANDATA.GEN_AI_USAGE_TOTAL_TOKENS: total_in + total_out,
                    "agent.llm_turns": llm_turns,
                    "agent.tool_calls": toolbox.stats["tool_calls"],
                    "agent.cache_hits": toolbox.stats["cache_hits"],
                    "agent.redundant_calls": toolbox.stats["redundant_calls"],
                    "agent.tool_errors": toolbox.stats["tool_errors"],
                    "agent.raw_tool_chars": toolbox.stats["raw_chars_returned"],
                    SPANDATA.GEN_AI_RESPONSE_TEXT: final_answer[:4000],
                }
            )

        duration = time.perf_counter() - t0
        return AgentRunResult(
            mode=self.mode,
            scenario=scenario,
            model=self.settings.llm_model,
            trace_id=trace_id,
            duration_sec=round(duration, 3),
            llm_turns=llm_turns,
            input_tokens=total_in,
            output_tokens=total_out,
            total_tokens=total_in + total_out,
            tool_calls=toolbox.stats["tool_calls"],
            cache_hits=toolbox.stats["cache_hits"],
            redundant_calls=toolbox.stats["redundant_calls"],
            tool_errors=toolbox.stats["tool_errors"],
            raw_tool_chars=toolbox.stats["raw_chars_returned"],
            final_answer=final_answer,
            status=run_status,
            error_message=error_message,
        )

    def _exec_single_tool(
        self, toolbox: ForensicToolbox, tc: Any, parent_span: Any = None
    ) -> tuple[str, str]:
        name = tc.function.name
        try:
            args = json.loads(tc.function.arguments or "{}")
            if not isinstance(args, dict):
                args = {}
        except Exception:
            args = {}

        with trace_tool_call(tool_name=name, arguments=args, parent_span=parent_span) as span:
            output, cache_hit = toolbox.execute(name, args)
            span.set_attributes(
                {
                    "agent.tool.cache_hit": cache_hit,
                    SPANDATA.GEN_AI_TOOL_CALL_RESULT: output[:4000],
                    "agent.tool.output_chars": len(output),
                }
            )
            if output.startswith(("ERROR", "File not found:", "No matching lines.")):
                span.status = SpanStatus.ERROR
        return tc.id, output

    def _run_tools_sequential(
        self, toolbox: ForensicToolbox, tool_calls: list[Any], parent_span: Any = None
    ) -> list[tuple[str, str]]:
        return [self._exec_single_tool(toolbox, tc, parent_span=parent_span) for tc in tool_calls]

    def _run_tools_parallel(
        self, toolbox: ForensicToolbox, tool_calls: list[Any], parent_span: Any = None
    ) -> list[tuple[str, str]]:
        with ThreadPoolExecutor(max_workers=min(4, len(tool_calls))) as pool:
            return list(
                pool.map(
                    lambda tc: self._exec_single_tool(toolbox, tc, parent_span=parent_span),
                    tool_calls,
                )
            )
