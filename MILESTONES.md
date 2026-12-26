# 🗺️ Project Milestones — SysTrace-Agent (Sentry Agent Tracing Challenge)

> **Target Submission:** DEV.to Sentry Agent Tracing Challenge (`#sentrychallenge`)  
> **Deadline:** December 27, 2026  
> **Author:** Mochamad Syaiful Anwar (`@mosyan`)

---

## Phase 0 — Project Bootstrap & Git Repository Setup
- [x] Initialize `/home/mosyans/Projects/SysTrace-Agent` directory & Git repository (`main` branch).
- [x] Create `.gitignore`, `.env.example`, `pyproject.toml`, `README.md`, and `MILESTONES.md`.
- [x] Connect GitHub remote repository (`https://github.com/mosyan/SysTrace-Agent`).
- [x] Configure Sentry CLI, create Python project `systrace-agent` in org `MOORG` (`moorg`), and wire `SENTRY_DSN` + LLM proxy credentials in local `.env`.

## Phase 1 — Baseline Agent (`v0.1-naive`) + Full Sentry Instrumentation
- [x] Build read-only forensic tools (`inspect_kernel_logs`, `inspect_storage_layout`, `inspect_service_health`, `inspect_config_file`) + reproducible forensic incident fixtures (real anonymized kernel/storage/service logs).
- [x] Implement `v0.1-naive` & `v0.2-optimized` ReAct agent loop instrumented with **Sentry Python SDK v3** (`OP.GEN_AI_INVOKE_AGENT`, `OP.GEN_AI_CHAT`, `OP.GEN_AI_EXECUTE_TOOL`, token & latency attributes, `new_trace()`, `disabled_integrations=[OpenAIIntegration()]`).
- [x] Add automated unit tests verifying log windowing (>80% reduction), dedup cache, and actionable config errors (4/4 PASS).
- [x] Run baseline & optimized incidents against live LLM + Sentry and verify traces appear in Sentry **AI Agents Dashboard** (`hasInsightsAgentMonitoring: true`).

## Phase 2 — Trace Forensics (Exposing Real Agent Failure Modes)
- [x] Capture and analyze 6 distinct live Sentry waterfall traces (`7306019e...`, `85be4acd...`, `6f8a056b...`, `47f37f54...`, `ed648a40...`, `1cdebcb4...`).
- [x] Document real failure modes revealed by Sentry:
  1. **Token Explosion & Hard Crash (`SYSTRACE-AGENT-1`):** 58,591 & 51,499 char raw log dumps blew past 12,288-token context limit (21,696 & 19,090 prompt tokens).
  2. **Sequential Tool Latency Bottleneck:** ~180 ms/tool sequential calls vs ~64 ms concurrent execution with `parent_span`.
  3. **Subtle `200 OK` Reasoning Hallucination:** Caught `gpt-4o-mini` recommending deleting `libaes_trap.so` from `/etc/ld.so.preload` in `gen_ai.response.text`.
- [x] Capture clean Sentry Dashboard screenshots (AI Agents Dashboard, `SYSTRACE-AGENT-1` issue, Before vs After waterfalls & Agent Activity timelines) — curated 8 PNGs in `docs/screenshots/`.

## Phase 3 — Trace-Driven Optimization (`v0.2-optimized`)
- [x] Implement structured log windowing & severity-filtered summarization at tool boundary (-94.6% to -96.6% tool payload size).
- [x] Add tool-call deduplication cache & actionable missing-file hints.
- [x] Enable parallel tool execution with Sentry `parent_span` propagation + concise structured system prompt.
- [x] Re-run all 3 incident scenarios against Sentry and generate [`experiments/benchmark_report.md`](./experiments/benchmark_report.md).

## Phase 4 — Polish, Open-Source Release & DEV.to Article
- [x] Update `README.md` with real Before vs. After telemetry table and Sentry Trace IDs.
- [x] Write publication-grade English DEV.to submission post ([`docs/DEVTO_SUBMISSION.md`](./docs/DEVTO_SUBMISSION.md)) with `#sentrychallenge`.
- [x] Push full milestone history to GitHub (`git push -u origin main --tags`) and attach Sentry screenshots to DEV.to post.
- [x] Publish on DEV.to before December 27, 2026 deadline! — Live at https://dev.to/mosyan/my-linux-forensics-ai-agent-hard-crashed-at-21696-tokens-debugging-it-end-to-end-with-sentry-1hk0
