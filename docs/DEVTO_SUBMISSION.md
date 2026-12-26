---
title: "My Linux Forensics AI Agent Hard-Crashed at 21,696 Tokens — Debugging It End-to-End with Sentry Agent Tracing"
published: false
tags: devchallenge, sentrychallenge, ai, observability
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

## What I Built

**[SysTrace-Agent](https://github.com/mosyan/SysTrace-Agent)** is an autonomous **Linux & Cross-OS System Forensics AI Agent** built for systems engineers, SREs, and homelab tinkerers who debug stubborn bare-metal failures.

Instead of another weather or todo bot, it triages three real failure scenarios modeled directly after incidents on my own 4 GB RAM **Intel Core i3-3110M (Ivy Bridge)** workstation — plus a safe read-only `--scenario live` mode for any Linux machine:

1. **`chromeos-sigill`** — Built-in ChromeOS M126 apps crashing with `SIGILL` (`VEX BMI2 MULX` / `ADX ADCX`) on a legacy Ivy Bridge CPU while Crostini Firefox ESR runs fine.
2. **`ufs2-mount-panic`** — FreeBSD 15.1 failing to boot after a cross-OS Linux mount left UFS2 with `fs_clean=0`, a Cylinder Group 0 CRC32C check-hash mismatch, and `DUP ROOT INODE I=4098`.
3. **`oom-swap-thrash`** — A 4 GB RAM Linux workstation hitting `kswapd0` swap thrashing and killing a Docker `php-fpm` container (exit code 137).

**Model & Harness:** Custom Python 3.12 ReAct tool-calling loop using the official `openai` SDK pointed at `gh/gpt-4o-mini` (via an OpenAI-compatible local gateway), equipped with 4 read-only forensic tools:
- `inspect_kernel_logs`
- `inspect_storage_layout`
- `inspect_service_health`
- `inspect_config_file`

---

## Demo

Run the full side-by-side benchmark (`v0.1-naive` baseline vs. `v0.2-traced` optimized) or live read-only triage directly from the CLI:

```bash
# Side-by-side benchmark across all 3 real incidents (uploads traces to Sentry)
.venv/bin/systrace --mode benchmark --scenario all

# Safe read-only triage on your own live Linux host
.venv/bin/systrace --mode optimized --scenario live
```

Full reproducible run tables and raw JSON outputs are published in [`experiments/benchmark_report.md`](https://github.com/mosyan/SysTrace-Agent/blob/main/experiments/benchmark_report.md) and [`experiments/benchmark_report.json`](https://github.com/mosyan/SysTrace-Agent/blob/main/experiments/benchmark_report.json).

---

## Code

**Public GitHub Repository:** https://github.com/mosyan/SysTrace-Agent (Release tag: `v1.0.0`, MIT License)

- Unit tests: `.venv/bin/python -m unittest discover -s tests -v` (**4/4 PASS**)
- Instrumentation module: [`src/systrace_agent/tracing.py`](https://github.com/mosyan/SysTrace-Agent/blob/main/src/systrace_agent/tracing.py)
- ReAct loop & parallel executor: [`src/systrace_agent/agent.py`](https://github.com/mosyan/SysTrace-Agent/blob/main/src/systrace_agent/agent.py)
- Naive vs. hardened forensic tools: [`src/systrace_agent/tools.py`](https://github.com/mosyan/SysTrace-Agent/blob/main/src/systrace_agent/tools.py)

---

## How I Traced My Agent with Sentry

I instrumented SysTrace-Agent using the **Sentry Python SDK v3.1.0** (`sentry-sdk>=3.0.0`) with official OpenTelemetry-aligned `gen_ai.*` semantic conventions:

```text
Incident Prompt
 └── gen_ai.invoke_agent   (SysTrace-Agent root span)
      ├── gen_ai.chat      (Turn 1: planning & tool selection)
      ├── gen_ai.execute_tool (inspect_kernel_logs)
      ├── gen_ai.execute_tool (inspect_storage_layout)
      ├── gen_ai.execute_tool (inspect_service_health)
      ├── gen_ai.execute_tool (inspect_config_file)
      └── gen_ai.chat      (Turn 2: root cause analysis & fix commands)
```

Three practical SDK v3 details made the traces clean in **Dashboards → AI Agents (Overview)** and **Explore → Traces**:

1. **SDK v3 Span API (no `start_transaction`):** Sentry Python SDK v3 uses `sentry_sdk.start_span(...)` with `OP.GEN_AI_INVOKE_AGENT`, `OP.GEN_AI_CHAT`, `OP.GEN_AI_EXECUTE_TOOL`, and `SPANDATA.GEN_AI_*` attributes (`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.total_tokens`, `gen_ai.tool.name`, `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`).
2. **Preventing duplicate `gen_ai.chat` spans:** Because SDK v3 auto-enables `OpenAIIntegration()`, I explicitly disabled it so only my manual turn-annotated `gen_ai.chat` spans appear in the waterfall:
   ```python
   sentry_sdk.init(
       dsn=settings.sentry_dsn,
       environment=settings.sentry_environment,
       release=settings.sentry_release,
       traces_sample_rate=1.0,
       data_collection={"gen_ai": {"inputs": True, "outputs": True}},
       disabled_integrations=[OpenAIIntegration()],
   )
   ```
3. **Fresh trace per run + accurate sibling tool spans:** Each run calls `sentry_sdk.new_trace()` inside `with sentry_sdk.new_scope():` so benchmark runs never collapse into one trace ID. Each `gen_ai.chat` span closes *before* tools execute so tool I/O latency never inflates LLM duration, and parallel `ThreadPoolExecutor` workers pass `parent_span=root_span` directly to `sentry_sdk.start_span(...)`.

All model calls, tool calls, token counts, costs, and errors show up automatically in **Dashboards → AI Agents (Overview)** and in each trace's **Waterfall** and **Agent Activity Timeline** views.

---

## What the Traces Showed

### 1. How the Agent Performs (Latency, Tokens, Cost)

Across all 3 incidents (`6` distinct agent runs, `12` LLM calls, `26` tool calls, **`28,705` total tokens** captured in Sentry at `<$0.01` per run on `gpt-4o-mini-2024-07-18`):

| Scenario | Mode | Status | Duration | LLM Turns | Total Tokens | Tool Output Chars | Sentry Trace ID |
| :--- | :--- | :-: | --: | :-: | --: | --: | :--- |
| `chromeos-sigill` | `baseline` | ❌ **ERROR** | 3.59s | 2 | 2,363 *(crashed at 21,696 prompt tokens)* | **58,591** | `7306019ee26a4134806fee4e993489cd` |
| `chromeos-sigill` | `optimized` | ✅ **PASS** | 4.32s | 2 | **6,389** | **3,138 (-94.6%)** | `85be4acd6dfc4378885a7726e73d315f` |
| `ufs2-mount-panic` | `baseline` | ✅ PASS | 5.98s | 2 | 5,621 | 767 | `6f8a056b7ee142528d59648869efb331` |
| `ufs2-mount-panic` | `optimized` | ✅ **PASS** | **4.74s (+20.6% faster)** | 2 | 6,016 | 1,947 *(±1 line context)* | `47f37f5406974954b95f599cb5d6ceb9` |
| `oom-swap-thrash` | `baseline` | ❌ **ERROR** | 2.33s | 2 | 2,330 *(crashed at 19,090 prompt tokens)* | **51,499** | `ed648a40c255412baf64f2cb49e76dd4` |
| `oom-swap-thrash` | `optimized` | ✅ **PASS** | 5.03s | 2 | **5,986** | **1,774 (-96.6%)** | `1cdebcb45c2c4ffbb4ccb76367d83f12` |

### 2. What Went Wrong

- **Token explosion hard-crashed 2 out of 3 baseline runs (Issue `SYSTRACE-AGENT-1`):** On `chromeos-sigill` and `oom-swap-thrash`, Turn 1 called `inspect_kernel_logs()` without a keyword filter. Dumping 320–360 raw journal lines stuffed **58,591** and **51,499** characters into the conversation history. Turn 2 immediately threw `BadRequestError` on the `gen_ai.chat` span:
  ```json
  {"error":{"message":"prompt token count of 21696 exceeds the limit of 12288","code":"model_max_prompt_tokens_exceeded"}}
  ```
  ```json
  {"error":{"message":"prompt token count of 19090 exceeds the limit of 12288","code":"model_max_prompt_tokens_exceeded"}}
  ```
- **Sequential tool staircase wasted wall time:** In baseline trace `7306019ee26a4134806fee4e993489cd`, all 5 independent read-only tool calls ran one-by-one (~180 ms each = ~900 ms wall time just waiting on local I/O).
- **Non-deterministic "lucky pass":** `ufs2-mount-panic` baseline only survived because the model happened to pass `keyword="ufs"` on Turn 1 (767 chars). Relying on the LLM to remember log filtering fails unpredictably in production.

### 3. How I Fixed It

1. **Tool-boundary severity windowing (`tools.py`):** `inspect_kernel_logs` now filters server-side using a critical-event regex (`ERROR|CRITICAL|WARNING|SIGILL|SIGABRT|trap invalid opcode|Out of memory|mismatch|EINTEGRITY|CPU0:|flags:`), keeps ±1 line of surrounding context, and summarizes omitted noise. Tool payloads dropped by **94.6%–96.6%**, moving success rate from **1/3 → 3/3 PASS**.
2. **Concurrent tool execution with `parent_span` (`agent.py`):** Independent read-only tool calls run in parallel via `ThreadPoolExecutor` while staying properly nested under `gen_ai.invoke_agent`. In the waterfall, 4–5 tool spans collapse from ~900 ms staircase into ~64–81 ms concurrent bars — making `ufs2-mount-panic` **20.6% faster end-to-end (`5.98s → 4.74s`)**.
3. **Deduplication cache + actionable tool errors (`tools.py`):** Identical repeat calls return a tagged `[CACHED_RESULT]` span (`agent.tool.cache_hit=true`), and missing config lookups return the exact list of inspectable config paths instead of a bare `"File not found"`.
4. **Graceful error telemetry (`agent.py`):** Caught LLM failures mark both `gen_ai.chat` and the root span `SpanStatus.ERROR`, attach `error.type`/`error.message`, and call `sentry_sdk.capture_exception(exc)`.

---

## Traces and Screenshots

### 1. Sentry AI Agents Overview (6 Runs · 12 LLM Calls · 28,705 Tokens · 26 Tool Calls)
![Sentry AI Agents Overview showing 6 runs, 12 LLM calls, 28,705 tokens, and 26 tool calls](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/01-ai-agents-overview.png)

### 2. Captured Hard Crash — Issue `SYSTRACE-AGENT-1` (`model_max_prompt_tokens_exceeded`)
![Sentry Issue SYSTRACE-AGENT-1 showing BadRequestError token limit overflow](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/02-issue-token-limit-crash.png)

### 3. Before (`v0.1-naive`): Sequential 180 ms Tool Staircase + Turn 2 Crash (`7306019ee26a4134806fee4e993489cd`)
![Baseline chromeos-sigill sequential waterfall crash](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/03-baseline-chromeos-waterfall.png)

![Baseline chromeos-sigill Agent Activity timeline](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/03b-baseline-chromeos-agent-activity.png)

### 4. After (`v0.2-traced`): Parallel 64–80 ms Tools + Clean `PASS` (`1cdebcb45c2c4ffbb4ccb76367d83f12`)
![Optimized oom-swap-thrash parallel waterfall pass](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/04-optimized-oom-waterfall.png)

![Optimized oom-swap-thrash Agent Activity timeline](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/04b-optimized-oom-agent-activity.png)

### 5. After (`v0.2-traced`): `chromeos-sigill` Parallel `PASS` (`85be4acd6dfc4378885a7726e73d315f` — Turn 1 67% Faster)
![Optimized chromeos-sigill parallel waterfall](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/05-optimized-chromeos-waterfall.png)

![Optimized chromeos-sigill Agent Activity timeline](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/05b-optimized-chromeos-agent-activity.png)

---

## Bonus: Catching a Dangerous `200 OK` Recommendation in `gen_ai.response.text`

The coolest surprise wasn't a crash — it was a **green `PASS`**.

In trace `85be4acd6dfc4378885a7726e73d315f` (`chromeos-sigill` optimized), `gpt-4o-mini` nailed the root cause (`SIGILL` from `VEX BMI2 MULX` and `ADX ADCX` instructions on an Ivy Bridge i3-3110M). Then it confidently recommended:

```bash
echo "" | sudo tee /etc/ld.so.preload
```

**Don't run that.** `/etc/ld.so.preload` loads `libaes_trap.so`, which emulates `MOVBE` and `AES-NI` for critical binaries like `crosh`. Wiping it fixes nothing and breaks even more apps — the real fix is *extending* the trap library to handle `ADCX`/`ADOX`/`MULX`/`CLFLUSHOPT`.

Tracing only HTTP status codes or token totals would have marked that run healthy. Capturing `gen_ai.response.text` inside Sentry's span attributes is what lets engineers audit agent outputs for confident, destructive hallucinations *before* they reach production.

---

*Thanks to the Sentry & DEV teams for running this challenge — inspecting real waterfalls turned SysTrace-Agent from a naive script into a reliable, observable forensics tool.*
