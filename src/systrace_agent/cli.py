"""CLI entrypoint & Before/After benchmark runner for SysTrace-Agent."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .agent import AgentRunResult, SysTraceAgent
from .config import Settings
from .fixtures import SCENARIOS
from .tracing import flush_sentry, init_sentry

console = Console()


def _print_result(res: AgentRunResult) -> None:
    tbl = Table(title=f"SysTrace-Agent Run Summary ({res.mode.upper()} | {res.scenario})")
    tbl.add_column("Metric", style="cyan")
    tbl.add_column("Value", style="green")
    tbl.add_row("Status", res.status.upper() if res.status == "ok" else f"[bold red]ERROR[/bold red] ({res.error_message[:120] if res.error_message else ''})")
    tbl.add_row("Model", res.model)
    tbl.add_row("Sentry Trace ID", res.trace_id or "(Sentry DSN not set)")
    tbl.add_row("Duration (sec)", f"{res.duration_sec:.2f}s")
    tbl.add_row("LLM Turns", str(res.llm_turns))
    tbl.add_row("Input Tokens", f"{res.input_tokens:,}")
    tbl.add_row("Output Tokens", f"{res.output_tokens:,}")
    tbl.add_row("Total Tokens", f"{res.total_tokens:,}")
    tbl.add_row("Tool Calls", str(res.tool_calls))
    tbl.add_row("Redundant / Cache Hits", f"{res.redundant_calls} / {res.cache_hits}")
    tbl.add_row("Tool Output Chars", f"{res.raw_tool_chars:,}")
    console.print(tbl)
    console.print(Panel(res.final_answer or (f"[red]{res.error_message}[/red]" if res.error_message else "(no final answer)"), title="Agent Diagnosis"))


def _write_benchmark_report(pairs: list[tuple[AgentRunResult, AgentRunResult]], out_path: str) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# 📊 SysTrace-Agent — Before vs. After Sentry Trace Benchmark Report",
        "",
        f"> **Generated:** {now}  ",
        f"> **Model:** `{pairs[0][0].model}`  ",
        "",
        "| Scenario | Mode | Status | Duration | LLM Turns | Input Tokens | Output Tokens | Total Tokens | Tool Calls | Tool Chars | Sentry Trace ID |",
        "| :--- | :--- | :-: | --: | :-: | --: | --: | --: | :-: | --: | :--- |",
    ]
    for base, opt in pairs:
        for r in (base, opt):
            st = "PASS" if r.status == "ok" else "ERROR"
            lines.append(
                f"| `{r.scenario}` | `{r.mode}` | {st} | {r.duration_sec:.2f}s | {r.llm_turns} | "
                f"{r.input_tokens:,} | {r.output_tokens:,} | **{r.total_tokens:,}** | "
                f"{r.tool_calls} | {r.raw_tool_chars:,} | `{r.trace_id or 'N/A'}` |"
            )
        if base.status == "ok" and opt.status == "ok" and base.total_tokens:
            tok_drop = (base.total_tokens - opt.total_tokens) / base.total_tokens * 100.0
            lat_drop = ((base.duration_sec - opt.duration_sec) / base.duration_sec * 100.0) if base.duration_sec else 0.0
            tok_str = f"**{tok_drop:+.1f}% fewer tokens**"
            lat_str = f"**{lat_drop:+.1f}% faster**"
        else:
            tok_str = "Fixed crash → PASS" if base.status != "ok" and opt.status == "ok" else "—"
            lat_str = "—"
        lines.append(
            f"| **`{base.scenario}` Δ** | **Improvement** | — | {lat_str} | "
            f"{base.llm_turns}→{opt.llm_turns} | — | — | {tok_str} | "
            f"{base.tool_calls}→{opt.tool_calls} | {base.raw_tool_chars:,}→{opt.raw_tool_chars:,} | — |"
        )

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    raw_json_path = out_path.replace(".md", ".json")
    with open(raw_json_path, "w", encoding="utf-8") as f:
        json.dump(
            [{"baseline": b.__dict__, "optimized": o.__dict__} for b, o in pairs],
            f,
            indent=2,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="SysTrace-Agent: Sentry-traced Linux Forensics AI Agent")
    parser.add_argument(
        "--mode",
        choices=["baseline", "optimized", "benchmark"],
        default="benchmark",
        help="Run baseline (naive), optimized (trace-hardened), or side-by-side benchmark.",
    )
    parser.add_argument(
        "--scenario",
        choices=list(SCENARIOS.keys()) + ["live", "all"],
        default="chromeos-sigill",
        help="Incident scenario to investigate.",
    )
    args = parser.parse_args()

    settings = Settings.from_env()
    sentry_active = init_sentry(settings)
    if sentry_active:
        console.print("[bold green]✓ Sentry Agent Tracing ACTIVE[/bold green] — sending spans to Sentry.")
    else:
        console.print("[bold yellow]! SENTRY_DSN not configured[/bold yellow] — running without Sentry upload.")

    scenarios = list(SCENARIOS.keys()) if args.scenario == "all" else [args.scenario]

    if args.mode == "benchmark":
        pairs: list[tuple[AgentRunResult, AgentRunResult]] = []
        for sc in scenarios:
            console.rule(f"[bold blue]Scenario: {sc} — BASELINE (v0.1-naive)")
            base_res = SysTraceAgent(settings, mode="baseline").run(sc)
            _print_result(base_res)

            console.rule(f"[bold magenta]Scenario: {sc} — OPTIMIZED (v0.2-traced)")
            opt_res = SysTraceAgent(settings, mode="optimized").run(sc)
            _print_result(opt_res)
            pairs.append((base_res, opt_res))

        report_path = os.path.join("experiments", "benchmark_report.md")
        _write_benchmark_report(pairs, report_path)
        console.print(f"\n[bold green]✓ Benchmark report saved to:[/bold green] {report_path}")
    else:
        for sc in scenarios:
            res = SysTraceAgent(settings, mode=args.mode).run(sc)
            _print_result(res)

    if sentry_active:
        console.print("[dim]Flushing spans to Sentry...[/dim]")
        flush_sentry()
        console.print("[bold green]✓ Traces flushed to Sentry Agents Dashboard![/bold green]")


if __name__ == "__main__":
    main()
