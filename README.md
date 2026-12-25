# 🔍 SysTrace-Agent

**Autonomous Linux & Cross-OS System Forensics AI Agent — Instrumented & Optimized with Sentry Agent Tracing**

> Built for the **DEV.to Sentry Agent Tracing Challenge (`#sentrychallenge`)** — demonstrating how real-world Sentry Agent Tracing (`gen_ai.invoke_agent`, `gen_ai.chat`, `gen_ai.execute_tool`) exposes hidden production failure modes (*token explosion*, *silent retry loops*, *unbounded log dumps*, and *redundant tool calls*) in an autonomous diagnostics agent, and how trace-driven engineering cuts token usage and latency dramatically.

---

## 🎯 What SysTrace-Agent Does

`SysTrace-Agent` is an autonomous systems-engineering AI agent that diagnoses real Linux / multi-OS system failures (storage/filesystem anomalies, systemd service crashes, kernel traps, memory/swap pressure, and network bottlenecks) using read-only forensic tools:

- `inspect_kernel_logs` — scans kernel / `dmesg` / crash logs for hardware faults, `SIGILL`/`SIGABRT`, I/O errors, or OOM kills.
- `inspect_storage_layout` — inspects block devices, filesystems, mount states, and dirty/corrupted volume indicators.
- `inspect_service_health` — checks failing systemd services, resource pressure, and port bindings.
- `inspect_config_file` — reads targeted configuration snippets (e.g., `/etc/fstab`, GRUB, sysctl) safely.

---

## 🧭 Architecture & Sentry Span Hierarchy

```mermaid
flowchart TD
    U[User Incident Prompt] --> A["Sentry Root Span: gen_ai.invoke_agent (SysTrace-Agent)"]
    A --> M1["gen_ai.chat (LLM Plan & Tool Selection)"]
    A --> T1["gen_ai.execute_tool (inspect_kernel_logs)"]
    A --> T2["gen_ai.execute_tool (inspect_storage_layout)"]
    A --> M2["gen_ai.chat (Root Cause Analysis & Fix Plan)"]
    M1 -.-> S[(Sentry Agents Dashboard)]
    T1 -.-> S
    T2 -.-> S
    M2 -.-> S
```

---

## 📊 Before vs. After (Trace-Driven Optimization)

| Metric | Baseline (`v0.1-naive`) | Optimized (`v0.2-traced`) | Improvement |
| :--- | :---: | :---: | :---: |
| Total Prompt + Completion Tokens | *Pending benchmark* | *Pending benchmark* | *TBD* |
| End-to-End Latency | *Pending benchmark* | *Pending benchmark* | *TBD* |
| Tool Calls / Redundant Retries | *Pending benchmark* | *Pending benchmark* | *TBD* |
| Estimated Cost per Incident | *Pending benchmark* | *Pending benchmark* | *TBD* |
| Root-Cause Accuracy | *Pending benchmark* | *Pending benchmark* | *TBD* |

*(Populated with live Sentry trace telemetry during Phase 2 & Phase 3 experiments.)*

---

## 🚀 Quick Start

```bash
# 1. Clone & enter project
cd /home/mosyans/Projects/SysTrace-Agent

# 2. Setup environment
cp .env.example .env
# Fill in SENTRY_DSN and LLM_API_KEY in .env

# 3. Install dependencies with uv
uv sync

# 4. Run baseline (v1 naive) vs optimized (v2 trace-hardened)
uv run systrace --mode baseline --scenario kernel-oom
uv run systrace --mode optimized --scenario kernel-oom
```

---

## 📋 Milestones & Engineering Log

See [MILESTONES.md](./MILESTONES.md) for the complete step-by-step build, tracing, debugging, and submission log.

## 📄 License

MIT License — Mochamad Syaiful Anwar (`@mosyan`).
