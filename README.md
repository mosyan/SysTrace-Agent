# 🔍 SysTrace-Agent

**Autonomous Linux & Cross-OS System Forensics AI Agent — Instrumented, Debugged & Optimized with Sentry Agent Tracing**

> Built for the **DEV.to Sentry Agent Tracing Challenge (`#sentrychallenge`)** — [Read the full submission post on DEV.to →](https://dev.to/mosyan/my-linux-forensics-ai-agent-hard-crashed-at-21696-tokens-debugging-it-end-to-end-with-sentry-1hk0) — proving with live production traces in Sentry's **AI Agents Dashboard** how naive autonomous diagnostic agents silently explode token budgets, hard-crash on context limits, and serialize slow tool calls — and how trace-driven engineering turns crashes into sub-5-second root-cause analyses.

---

## 🎯 What SysTrace-Agent Does

`SysTrace-Agent` is an autonomous systems-engineering AI agent that investigates real Linux and multi-OS failures (inspired by real bare-metal debugging on an Intel Core i3-3110M / 4 GB RAM workstation):

- `chromeos-sigill` — ChromeOS M126 renderer `SIGILL` crash loop on a legacy Ivy Bridge CPU lacking `AVX2`/`ADX`/`BMI2`/`AES-NI`.
- `ufs2-mount-panic` — FreeBSD 15.1 UFS2 cylinder-group CRC32C check-hash corruption and duplicate root inode (`I=4098`) after a cross-OS mount attempt.
- `oom-swap-thrash` — 4 GB RAM Linux workstation hitting `kswapd0` swap thrashing and Docker `php-fpm` OOM kills (Exit 137).
- `live` — safe read-only diagnostics on the local Linux host (`journalctl`, `lsblk`, `systemctl --failed`, allowlisted configs).

Read-only forensic tools: `inspect_kernel_logs`, `inspect_storage_layout`, `inspect_service_health`, `inspect_config_file`.

---

## 🧭 Architecture & Sentry Span Hierarchy (Python SDK v3)

```mermaid
flowchart TD
    U[User Incident Prompt] --> A["Root Span: gen_ai.invoke_agent (SysTrace-Agent)"]
    A --> M1["gen_ai.chat (Turn 1: Plan & Tool Selection)"]
    A --> T1["gen_ai.execute_tool (inspect_kernel_logs)"]
    A --> T2["gen_ai.execute_tool (inspect_storage_layout)"]
    A --> T3["gen_ai.execute_tool (inspect_service_health)"]
    A --> T4["gen_ai.execute_tool (inspect_config_file)"]
    A --> M2["gen_ai.chat (Turn 2: Root Cause Analysis & Fix)"]
    M1 -.-> S[(Sentry AI Agents Dashboard)]
    T1 -.-> S
    T2 -.-> S
    T3 -.-> S
    T4 -.-> S
    M2 -.-> S
```

Instrumented with **official Sentry Python SDK v3 (`sentry-sdk 3.1.0`)** GenAI semantic conventions:
- `OP.GEN_AI_INVOKE_AGENT`, `OP.GEN_AI_CHAT`, `OP.GEN_AI_EXECUTE_TOOL`
- `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.total_tokens`
- `gen_ai.tool.name`, `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`
- Isolated fresh traces via `sentry_sdk.new_trace()` + `disabled_integrations=[OpenAIIntegration()]` to prevent duplicate sibling LLM spans
- Parallel tool execution passing `parent_span=` directly across `ThreadPoolExecutor` workers

---

## 📊 Live Benchmark: Before (`v0.1-naive`) vs. After (`v0.2-traced`)

Model: `gh/gpt-4o-mini` (via local OpenAI-compatible proxy). Full raw output in [`experiments/benchmark_report.md`](./experiments/benchmark_report.md) and [`experiments/benchmark_report.json`](./experiments/benchmark_report.json).

| Scenario | Mode | Status | Duration | LLM Turns | Total Tokens | Tool Output Chars | Sentry Trace ID |
| :--- | :--- | :-: | --: | :-: | --: | --: | :--- |
| `chromeos-sigill` | `baseline` | ❌ **ERROR** | 3.59s | 2 | 2,363 *(aborted at 21,696 prompt tokens!)* | **58,591** | `7306019ee26a4134806fee4e993489cd` |
| `chromeos-sigill` | `optimized` | ✅ **PASS** | 4.32s | 2 | **6,389** | **3,138 (-94.6%)** | `85be4acd6dfc4378885a7726e73d315f` |
| `ufs2-mount-panic` | `baseline` | ✅ PASS | 5.98s | 2 | 5,621 | 767 | `6f8a056b7ee142528d59648869efb331` |
| `ufs2-mount-panic` | `optimized` | ✅ **PASS** | **4.74s (+20.6% faster)** | 2 | 6,016 | 1,947 *(±1 line context)* | `47f37f5406974954b95f599cb5d6ceb9` |
| `oom-swap-thrash` | `baseline` | ❌ **ERROR** | 2.33s | 2 | 2,330 *(aborted at 19,090 prompt tokens!)* | **51,499** | `ed648a40c255412baf64f2cb49e76dd4` |
| `oom-swap-thrash` | `optimized` | ✅ **PASS** | 5.03s | 2 | **5,986** | **1,774 (-96.6%)** | `1cdebcb45c2c4ffbb4ccb76367d83f12` |

### Key Trace Discoveries
1. **Unbounded Log Dumps Hard-Crash 2/3 Incidents (Issue `SYSTRACE-AGENT-1`):** Raw `inspect_kernel_logs` payloads hit **58.6k** and **51.5k** chars, exploding Turn 2 prompts to **21,696** and **19,090** tokens (past the 12,288-token context ceiling). Severity-filtered ±1-line log windowing shrank payloads by **94.6%–96.6%** and achieved **3/3 PASS**.
2. **Sequential Tool Bottleneck Eliminated:** Baseline tool spans executed sequentially (~180 ms each); parallel execution with `parent_span` propagation ran independent tools concurrently (~64 ms each) — cutting `ufs2-mount-panic` total latency by **20.6%** (`5.98s → 4.74s`).
3. **Subtle Reasoning Bug Caught in Span Outputs:** Inspecting `gen_ai.response.text` in the `chromeos-sigill` trace caught `gpt-4o-mini` correctly identifying missing `ADX`/`BMI2` instructions, yet dangerously recommending *deleting* `/etc/ld.so.preload` (which holds `libaes_trap.so` for `MOVBE`/`AES-NI`) instead of extending it — proving why tracing model outputs matters even when HTTP status is `200 OK`.

---

## 📸 Sentry AI Agents Dashboard & Trace Evidence

### 1. AI Agents Overview (6 Runs · 12 LLM Calls · 28,705 Tokens · 26 Tool Calls)
![Sentry AI Agents Overview](./docs/screenshots/01-ai-agents-overview.png)

### 2. Captured Hard Crash — Issue `SYSTRACE-AGENT-1` (`model_max_prompt_tokens_exceeded`)
![Sentry Issue SYSTRACE-AGENT-1](./docs/screenshots/02-issue-token-limit-crash.png)

### 3. Before (`v0.1-naive`): Sequential Tool Staircase + Hard Crash (`7306019e`)
| Waterfall View | Agent Activity Timeline |
| :---: | :---: |
| ![Baseline chromeos-sigill Waterfall](./docs/screenshots/03-baseline-chromeos-waterfall.png) | ![Baseline chromeos-sigill Agent Activity](./docs/screenshots/03b-baseline-chromeos-agent-activity.png) |

### 4. After (`v0.2-traced`): Parallel Tools + Clean `PASS` (`1cdebcb4` — `oom-swap-thrash`)
| Waterfall View | Agent Activity Timeline |
| :---: | :---: |
| ![Optimized oom-swap-thrash Waterfall](./docs/screenshots/04-optimized-oom-waterfall.png) | ![Optimized oom-swap-thrash Agent Activity](./docs/screenshots/04b-optimized-oom-agent-activity.png) |

### 5. After (`v0.2-traced`): `chromeos-sigill` Parallel `PASS` (`85be4acd` — 67% Faster First Turn)
| Waterfall View | Agent Activity Timeline |
| :---: | :---: |
| ![Optimized chromeos-sigill Waterfall](./docs/screenshots/05-optimized-chromeos-waterfall.png) | ![Optimized chromeos-sigill Agent Activity](./docs/screenshots/05b-optimized-chromeos-agent-activity.png) |

---

## 🚀 Quick Start

```bash
# 1. Clone & install with uv
git clone https://github.com/mosyan/SysTrace-Agent.git
cd SysTrace-Agent
uv sync

# 2. Configure environment
cp .env.example .env
# Add your SENTRY_DSN and OpenAI-compatible LLM credentials

# 3. Run unit tests
.venv/bin/python -m unittest discover -s tests -v

# 4. Run side-by-side benchmark (sends real traces to Sentry)
.venv/bin/systrace --mode benchmark --scenario all

# 5. Or run read-only against your live Linux host
.venv/bin/systrace --mode optimized --scenario live
```

---

## 📋 Milestones & Submission

- See [MILESTONES.md](./MILESTONES.md) for the complete engineering log.
- See [docs/DEVTO_SUBMISSION.md](./docs/DEVTO_SUBMISSION.md) for the full `#sentrychallenge` postmortem article.

## 📄 License

MIT License — Mochamad Syaiful Anwar (`@mosyan`).
