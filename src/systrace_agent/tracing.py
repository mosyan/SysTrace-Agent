"""Sentry Python SDK v3 Agent Tracing instrumentation using official gen_ai.* semantic conventions."""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Iterator

import sentry_sdk
from sentry_sdk.consts import OP, SPANDATA
from sentry_sdk.integrations.openai import OpenAIIntegration

from .config import Settings

SPAN_ORIGIN = "manual.ai.systrace"


def init_sentry(settings: Settings) -> bool:
    """Initialize Sentry SDK v3 with GenAI Agent Tracing enabled.

    Returns True if a real SENTRY_DSN is configured.
    """
    if not settings.sentry_dsn or "examplePublicKey" in settings.sentry_dsn:
        return False

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        release=settings.sentry_release,
        traces_sample_rate=1.0,
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
        # We emit explicit manual gen_ai.chat spans with turn metadata; disable auto OpenAI patching to prevent duplicate sibling spans.
        disabled_integrations=[OpenAIIntegration()],
    )
    return True


def flush_sentry(timeout: float = 5.0) -> None:
    """Ensure all pending spans are delivered to Sentry."""
    sentry_sdk.flush(timeout=timeout)


def _safe_json(obj: Any, max_chars: int = 8000) -> str:
    try:
        text = json.dumps(obj, ensure_ascii=False, default=str)
    except Exception:
        text = str(obj)
    if len(text) > max_chars:
        return text[:max_chars] + f"... [truncated {len(text) - max_chars} chars]"
    return text


@contextmanager
def trace_agent_run(
    agent_name: str,
    mode: str,
    scenario: str,
    model: str,
    user_prompt: str,
) -> Iterator[Any]:
    """Root span for a complete AI agent run (`gen_ai.invoke_agent`) in its own fresh trace."""
    with sentry_sdk.new_scope():
        sentry_sdk.new_trace()
        with sentry_sdk.start_span(
            name=f"invoke_agent {agent_name}",
            attributes={
                "sentry.op": OP.GEN_AI_INVOKE_AGENT,
                "sentry.origin": SPAN_ORIGIN,
                SPANDATA.GEN_AI_OPERATION_NAME: "invoke_agent",
                SPANDATA.GEN_AI_AGENT_NAME: agent_name,
                SPANDATA.GEN_AI_REQUEST_MODEL: model,
                "agent.mode": mode,
                "agent.scenario": scenario,
                SPANDATA.GEN_AI_INPUT_MESSAGES: _safe_json([{"role": "user", "content": user_prompt}]),
            },
        ) as root_span:
            yield root_span


@contextmanager
def trace_llm_chat(
    model: str,
    provider: str,
    turn_index: int,
    messages: list[dict[str, Any]],
    parent_span: Any = None,
) -> Iterator[Any]:
    """Child span for a single LLM inference call (`gen_ai.chat`)."""
    kwargs: dict[str, Any] = {
        "name": f"chat {model}",
        "attributes": {
            "sentry.op": OP.GEN_AI_CHAT,
            "sentry.origin": SPAN_ORIGIN,
            SPANDATA.GEN_AI_OPERATION_NAME: "chat",
            SPANDATA.GEN_AI_PROVIDER_NAME: provider,
            SPANDATA.GEN_AI_SYSTEM: provider,
            SPANDATA.GEN_AI_REQUEST_MODEL: model,
            "agent.turn": turn_index,
            SPANDATA.GEN_AI_INPUT_MESSAGES: _safe_json(messages),
        },
    }
    if parent_span is not None:
        kwargs["parent_span"] = parent_span
    with sentry_sdk.start_span(**kwargs) as span:
        yield span


def record_llm_usage(
    span: Any,
    response_model: str,
    input_tokens: int,
    output_tokens: int,
    response_text: str,
    tool_calls_count: int = 0,
) -> None:
    """Attach token usage and model response metadata to a `gen_ai.chat` span."""
    span.set_attributes(
        {
            SPANDATA.GEN_AI_RESPONSE_MODEL: response_model,
            SPANDATA.GEN_AI_USAGE_INPUT_TOKENS: input_tokens,
            SPANDATA.GEN_AI_USAGE_OUTPUT_TOKENS: output_tokens,
            SPANDATA.GEN_AI_USAGE_TOTAL_TOKENS: input_tokens + output_tokens,
            SPANDATA.GEN_AI_RESPONSE_TEXT: _safe_json(response_text),
            "agent.tool_calls_requested": tool_calls_count,
        }
    )


@contextmanager
def trace_tool_call(
    tool_name: str,
    arguments: dict[str, Any],
    cache_hit: bool = False,
    parent_span: Any = None,
) -> Iterator[Any]:
    """Sibling child span for a tool execution (`gen_ai.execute_tool`)."""
    kwargs: dict[str, Any] = {
        "name": f"execute_tool {tool_name}",
        "attributes": {
            "sentry.op": OP.GEN_AI_EXECUTE_TOOL,
            "sentry.origin": SPAN_ORIGIN,
            SPANDATA.GEN_AI_OPERATION_NAME: "execute_tool",
            SPANDATA.GEN_AI_TOOL_NAME: tool_name,
            SPANDATA.GEN_AI_TOOL_CALL_ARGUMENTS: _safe_json(arguments),
            "agent.tool.cache_hit": cache_hit,
        },
    }
    if parent_span is not None:
        kwargs["parent_span"] = parent_span
    with sentry_sdk.start_span(**kwargs) as span:
        yield span
