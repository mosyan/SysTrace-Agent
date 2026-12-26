---
title: "My Linux Forensics AI Agent Hard-Crashed at 21,696 Tokens — Debugging It End-to-End with Sentry Agent Tracing"
published: false
tags: sentrychallenge, ai, observability, python
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/devteam/join-the-sentry-agent-tracing-challenge-3000-in-prizes-across-three-winners-45a4).*

## Why I Built a Systems Forensics Agent (Not Another Weather Bot)

I spend a lot of time rescuing stubborn bare-metal setups on a 4 GB RAM **Intel Core i3-3110M (Ivy Bridge)** laptop — running ChromeOS M126 with custom `SIGILL` traps, diagnosing FreeBSD 15.1 UFS2 cylinder-group checksum corruption, and hunting down Docker OOM kills.

I wanted an autonomous AI agent (**[SysTrace-Agent](https://github.com/mosyan/SysTrace-Agent)**) that actually helps triage those real incidents using read-only forensic tools (`inspect_kernel_logs`, `inspect_storage_layout`, `inspect_service_health`, `inspect_config_file`).

And I wanted to see — *really* see, inside **Sentry's AI Agents Dashboard** — how a naive ReAct agent breaks when it hits noisy real-world kernel logs.

Spoiler: **2 out of 3 baseline runs hard-crashed on Turn 2**, and even the run that returned `200 OK` hid a subtle bug I only caught because I inspected the trace output.

---

## Architecture & Instrumenting Sentry Python SDK v3

One surprise right out of the gate: installing `sentry-sdk` via `uv sync` pulled **Sentry Python SDK v3.1.0**, where the old `sentry_sdk.start_transaction(...)` API is gone in favor of the OpenTelemetry-aligned `sentry_sdk.start_span(...)` API and `OP.GEN_AI_*` / `SPANDATA.GEN_AI_*` constants.

```mermaid
flowchart TD
    U[Incident Prompt] --> A["gen_ai.invoke_agent (SysTrace-Agent)"]
    A --> M1["gen_ai.chat (Turn 1: Plan & Tool Calls)"]
    A --> T1["gen_ai.execute_tool (inspect_kernel_logs)"]
    A --> T2["gen_ai.execute_tool (inspect_storage_layout)"]
    A --> T3["gen_ai.execute_tool (inspect_service_health)"]
    A --> T4["gen_ai.execute_tool (inspect_config_file)"]
    A --> M2["gen_ai.chat (Turn 2: RCA & Fix Commands)"]
```

Three small implementation details made our Sentry traces crystal clean:

1. **No duplicate LLM spans:** SDK v3 auto-enables `OpenAIIntegration()`, which would emit a second sibling `gen_ai.chat` span next to our manual turn span. Disabling just that integration keeps the waterfall readable:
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
2. **One trace per agent run:** Calling `sentry_sdk.new_trace()` inside `with sentry_sdk.new_scope():` ensures side-by-side benchmark runs don't collapse into one giant trace ID.
3. **Proper sibling tool spans (even in parallel threads):** Each `gen_ai.chat` span closes *before* tools execute so tool I/O latency never inflates LLM duration. In optimized mode, parallel `ThreadPoolExecutor` workers pass `parent_span=root_span` directly to `sentry_sdk.start_span(...)`.

![Sentry AI Agents Overview showing 6 runs, 12 LLM calls, 28,705 tokens, and 26 tool calls](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/01-ai-agents-overview.png)
*(Screenshot: `docs/screenshots/01-ai-agents-overview.png` — feel free to re-upload directly in the DEV.to editor.)*

---

## The Benchmark: 3 Real Incidents, Before vs. After

I built reproducible fixtures modeled after three actual failures on my workstation:

1. **`chromeos-sigill`**: Built-in ChromeOS M126 apps crashing with `SIGILL` (`VEX BMI2 MULX` / `ADX ADCX`) on an Ivy Bridge CPU while Crostini Firefox ESR runs fine.
2. **`ufs2-mount-panic`**: FreeBSD 15.1 failing to boot with UFS2 `fs_clean=0`, Cylinder Group 0 CRC32C mismatch, and `DUP ROOT INODE I=4098`.
3. **`oom-swap-thrash`**: 4 GB RAM Linux box hitting `kswapd0` thrashing and killing Docker `php-fpm` (exit code 137).

Every incident ran back-to-back with `gh/gpt-4o-mini` in `baseline` (`v0.1-naive`) and `optimized` (`v0.2-traced`) modes:

| Scenario | Mode | Status | Duration | LLM Turns | Total Tokens | Tool Output Chars | Sentry Trace ID |
| :--- | :--- | :-: | --: | :-: | --: | --: | :--- |
| `chromeos-sigill` | `baseline` | ❌ **ERROR** | 3.59s | 2 | 2,363 *(crashed at 21,696 prompt tokens)* | **58,591** | `7306019ee26a4134806fee4e993489cd` |
| `chromeos-sigill` | `optimized` | ✅ **PASS** | 4.32s | 2 | **6,389** | **3,138 (-94.6%)** | `85be4acd6dfc4378885a7726e73d315f` |
| `ufs2-mount-panic` | `baseline` | ✅ PASS | 5.98s | 2 | 5,621 | 767 | `6f8a056b7ee142528d59648869efb331` |
| `ufs2-mount-panic` | `optimized` | ✅ **PASS** | **4.74s (+20.6% faster)** | 2 | 6,016 | 1,947 *(±1 line context)* | `47f37f5406974954b95f599cb5d6ceb9` |
| `oom-swap-thrash` | `baseline` | ❌ **ERROR** | 2.33s | 2 | 2,330 *(crashed at 19,090 prompt tokens)* | **51,499** | `ed648a40c255412baf64f2cb49e76dd4` |
| `oom-swap-thrash` | `optimized` | ✅ **PASS** | 5.03s | 2 | **5,986** | **1,774 (-96.6%)** | `1cdebcb45c2c4ffbb4ccb76367d83f12` |

*(Wait — notice why `ufs2-mount-panic` baseline didn't crash? Because the LLM got lucky and passed `keyword="ufs"` on Turn 1! That's an awesome reminder of non-determinism in agent evals: relying on the model to remember to filter huge logs works only until it doesn't.)*

---

## What Sentry Traces Actually Exposed

### 1. Token Explosion & Hard Crashes (`SYSTRACE-AGENT-1`)
On `chromeos-sigill` and `oom-swap-thrash`, Turn 1 called `inspect_kernel_logs()` with no keyword filter. That dumped 320–360 raw journal lines (**58,591** and **51,499** characters) straight into the conversation history. On Turn 2, Sentry immediately recorded the exact `BadRequestError` on the `gen_ai.chat` span (Issue `SYSTRACE-AGENT-1`):

```json
{"error":{"message":"prompt token count of 21696 exceeds the limit of 12288","code":"model_max_prompt_tokens_exceeded"}}
```
```json
{"error":{"message":"prompt token count of 19090 exceeds the limit of 12288","code":"model_max_prompt_tokens_exceeded"}}
```

![Sentry Issue SYSTRACE-AGENT-1 showing BadRequestError token limit overflow](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/02-issue-token-limit-crash.png)
*(Screenshot: `docs/screenshots/02-issue-token-limit-crash.png`)*

### 2. Sequential Tool Latency Waterfall
In baseline trace `7306019ee26a4134806fee4e993489cd`, the waterfall clearly exposed 5 back-to-back `gen_ai.execute_tool` spans taking **~180 ms each** in a strict staircase (~900 ms wall time just waiting on independent read-only checks).

In optimized trace `1cdebcb45c2c4ffbb4ccb76367d83f12`, all 4 read-only tool spans overlap concurrently in **~64 ms** wall time — and on the one comparable passing scenario (`ufs2-mount-panic`), end-to-end latency dropped **20.6% (`5.98s → 4.74s`)**.

**Before (`v0.1-naive` — `7306019ee26a4134806fee4e993489cd`, sequential 180 ms tool staircase + hard crash):**
![Baseline chromeos-sigill sequential waterfall crash](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/03-baseline-chromeos-waterfall.png)

![Baseline chromeos-sigill Agent Activity timeline](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/03b-baseline-chromeos-agent-activity.png)

**After (`v0.2-traced` — `1cdebcb45c2c4ffbb4ccb76367d83f12`, parallel 64–80 ms tool spans + clean `PASS`):**
![Optimized oom-swap-thrash parallel waterfall pass](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/04-optimized-oom-waterfall.png)

![Optimized oom-swap-thrash Agent Activity timeline](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/04b-optimized-oom-agent-activity.png)

### 3. The Bonus Catch: A `200 OK` Dangerous Fix Suggestion
When I inspected `gen_ai.response.text` on the *passing* `chromeos-sigill` optimized trace (`85be4acd6dfc4378885a7726e73d315f`), `gpt-4o-mini` nailed the root cause (`SIGILL` on `VEX BMI2 MULX` / `ADX ADCX` on an Ivy Bridge i3-3110M).

Then it confidently suggested:
```bash
echo "" | sudo tee /etc/ld.so.preload
```
Wait — **don't run that.** `/etc/ld.so.preload` holds `libaes_trap.so`, which emulates `MOVBE` and `AES-NI` for critical ChromeOS binaries like `crosh`. Wiping it fixes nothing and breaks even more apps — the real fix is *extending* the trap library to emulate `ADCX`/`ADOX`/`MULX`/`CLFLUSHOPT`.

**Optimized `chromeos-sigill` Trace (`85be4acd6dfc4378885a7726e73d315f` — 67% faster Turn 1, `Issues: 0`, yet hidden dangerous suggestion in output):**
![Optimized chromeos-sigill parallel waterfall](https://raw.githubusercontent.com/mosyan/SysTrace-Agent/main/docs/screenshots/05-optimized-chromeos-waterfall.png)

Without capturing `gen_ai.response.text` inside Sentry traces, dashboards would just show a happy green `PASS` while an autonomous agent quietly handed out a destructive command.

---

## How I Fixed It (Trace-Driven Changes in `v0.2-traced`)

1. **Tool-Boundary Severity Windowing (`tools.py`):** Instead of trusting the LLM to filter raw logs, `inspect_kernel_logs` scans server-side with a critical-pattern regex (`ERROR|CRITICAL|WARNING|SIGILL|SIGABRT|trap invalid opcode|Out of memory|mismatch|EINTEGRITY|CPU0:|flags:`), returns ±1 line of context around matches, and summarizes omitted noise.
   - `chromeos-sigill`: **58,591 → 3,138 chars (-94.6%)**
   - `oom-swap-thrash`: **51,499 → 1,774 chars (-96.6%)**
   - `ufs2-mount-panic`: deterministic ±1 line context (no keyword luck needed!)
2. **Parallel Tool Execution with `parent_span` (`agent.py`):** Independent read-only tools execute concurrently inside `ThreadPoolExecutor` while staying properly nested under the root `gen_ai.invoke_agent` span.
3. **Deduplication Cache & Actionable Error Hints (`tools.py`):** Repeated identical calls return a tagged `[CACHED_RESULT]` span (`agent.tool.cache_hit=true`), and missing config lookups return the exact list of inspectable files instead of a bare `"File not found"`.
4. **Graceful Span Error Recording (`agent.py`):** LLM exceptions no longer crash the whole runner silently — they mark the `gen_ai.chat` and root spans as `SpanStatus.ERROR`, attach `error.type`/`error.message`, and call `sentry_sdk.capture_exception(exc)`.

---

## Reproduce It Yourself

Everything (code, fixtures, unit tests, and raw benchmark JSON/Markdown) is open source:

- **GitHub Repo:** https://github.com/mosyan/SysTrace-Agent
- **Tests:** `.venv/bin/python -m unittest discover -s tests -v` (4/4 PASS)
- **Run live benchmark:** `.venv/bin/systrace --mode benchmark --scenario all`
- **Run read-only on your own Linux machine:** `.venv/bin/systrace --mode optimized --scenario live`

## Takeaways

1. **Never pass raw logs into an agent context.** One missing keyword filter turns a 4-second triage into a 21k-token hard crash.
2. **Tracing tool spans separately from LLM spans is mandatory.** Otherwise you can't tell whether latency is model inference or a staircase of blocking tool calls.
3. **`200 OK` isn't "correct."** Capturing `gen_ai.response.text` in Sentry lets you spot confident, dangerous recommendations — like wiping `/etc/ld.so.preload` — before they hit production.

*Thanks to the Sentry & DEV teams for running this challenge — building SysTrace-Agent forced me to look past green CLI banners and actually read my agent's waterfalls.*
