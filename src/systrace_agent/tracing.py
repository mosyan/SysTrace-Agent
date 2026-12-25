"""Sentry Agent Tracing instrumentation using official gen_ai.* semantic conventions."""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Iterator

import sentry_sdk

from .config import Settings


def init_sentry(settings: Settings) -> bool:
    """Initialize Sentry SDK with tracing enabled. Returns True if DSN is configured."""
    if not settings.sentry_dsn or "examplePublicKey" in settings.sentry_dsn:
        return False

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        release=settings.sentry_release,
        traces_sample_rate=1.0,
        send_default_pii=True,
    )
    return True


def flush_sentry(timeout: float = 5.0) -> None:
    """Ensure all pending spans and transactions are delivered to Sentry."""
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
    """Root transaction/span for a complete AI agent run (`gen_ai.invoke_agent`)."""
    with sentry_sdk.start_transaction(
        op="gen_ai.invoke_agent",
        name=f"invoke_agent {agent_name} ({mode})",
    ) as tx:
        tx.set_tag("gen_ai.agent.name", agent_name)
        tx.set_tag("agent.mode", mode)
        tx.set_tag("agent.scenario", scenario)
        tx.set_tag("gen_ai.request.model", model)
        tx.set_data("gen_ai.operation.name", "invoke_agent")
        tx.set_data("gen_ai.agent.name", agent_name)
        tx.set_data("gen_ai.request.model", model)
        tx.set_data(
            "gen_ai.request.messages",
            _safe_json([{"role": "user", "content": user_prompt}]),
        )
        yield tx


@contextmanager
def trace_llm_chat(
    model: str,
    provider: str,
    turn_index: int,
    messages: list[dict[str, Any]],
) -> Iterator[Any]:
    """Child span for a single LLM inference call (`gen_ai.chat`)."""
    with sentry_sdk.start_span(
        op="gen_ai.chat",
        name=f"chat {model}",
    ) as span:
        span.set_data("gen_ai.operation.name", "chat")
        span.set_data("gen_ai.system", provider)
        span.set_data("gen_ai.request.model", model)
        span.set_data("agent.turn", turn_index)
        span.set_data("gen_ai.request.messages", _safe_json(messages))
        yield span


def record_llm_usage(
    span: Any,
    response_model: str,
    input_tokens: int,
    output_tokens: int,
    response_text: str,
) -> None:
    """Attach token usage and model response metadata to a `gen_ai.chat` span."""
    span.set_data("gen_ai.response.model", response_model)
    span.set_data("gen_ai.usage.input_tokens", input_tokens)
    span.set_data("gen_ai.usage.output_tokens", output_tokens)
    span.set_data("gen_ai.usage.total_tokens", input_tokens + output_tokens)
    span.set_data("gen_ai.response.text", _safe_json(response_text))


@contextmanager
def trace_tool_call(
    tool_name: str,
    arguments: dict[str, Any],
    cache_hit: bool = False,
) -> Iterator[Any]:
    """Sibling child span for a tool execution (`gen_ai.execute_tool`)."""
    with sentry_sdk.start_span(
        op="gen_ai.execute_tool",
        name=f"execute_tool {tool_name}",
    ) as span:
        span.set_data("gen_ai.operation.name", "execute_tool")
        span.set_data("gen_ai.tool.name", tool_name)
        span.set_data("gen_ai.tool.input", _safe_json(arguments))
        span.set_data("agent.tool.cache_hit", cache_hit)
        yield span
