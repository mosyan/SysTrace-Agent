# 🗺️ Project Milestones — SysTrace-Agent (Sentry Agent Tracing Challenge)

> **Target Submission:** DEV.to Sentry Agent Tracing Challenge (`#sentrychallenge`)  
> **Deadline:** December 27, 2026  
> **Author:** Mochamad Syaiful Anwar (`@mosyan`)

---

## Phase 0 — Project Bootstrap & Git Repository Setup
- [x] Initialize `/home/mosyans/Projects/SysTrace-Agent` directory & Git repository (`main` branch).
- [x] Create `.gitignore`, `.env.example`, `pyproject.toml`, `README.md`, and `MILESTONES.md`.
- [ ] Connect GitHub remote repository (`https://github.com/mosyan/SysTrace-Agent`) and push initial commit.
- [ ] Configure Sentry project (`SENTRY_DSN`) & LLM provider credentials in local `.env`.

## Phase 1 — Baseline Agent (`v0.1-naive`) + Full Sentry Instrumentation
- [x] Build read-only forensic tools (`inspect_kernel_logs`, `inspect_storage_layout`, `inspect_service_health`, `inspect_config_file`) + reproducible forensic incident fixtures (real anonymized kernel/storage/service logs).
- [x] Implement `v0.1-naive` & `v0.2-optimized` ReAct agent loop instrumented with Sentry Agent Tracing (`gen_ai.invoke_agent`, `gen_ai.chat`, `gen_ai.execute_tool`, token & latency attributes).
- [x] Add automated unit tests verifying log windowing (>80% reduction), dedup cache, and actionable config errors.
- [ ] Run baseline & optimized incidents against live LLM + Sentry and verify traces appear cleanly in Sentry **Agents Dashboard**.

## Phase 2 — Trace Forensics (Exposing Real Agent Failure Modes)
- [ ] Capture and analyze baseline Sentry waterfall traces.
- [ ] Document real failure modes revealed by Sentry:
  1. **Token Explosion** from unbounded raw log dumps in tool output.
  2. **Silent Retry Loops** from ambiguous tool errors / missing guardrails.
  3. **Sequential Tool Latency Bottleneck** & redundant re-reads of identical files/logs.
- [ ] Export benchmark metrics & capture clean Sentry Dashboard screenshots (Before).

## Phase 3 — Trace-Driven Optimization (`v0.2-optimized`)
- [ ] Implement structured log windowing & severity-filtered summarization at tool boundary.
- [ ] Add tool-call deduplication cache & bounded retry circuit-breaker.
- [ ] Enable parallel tool execution where independent + concise structured system prompt.
- [ ] Re-run identical incident scenarios against Sentry and capture **After** screenshots & metrics.
- [ ] Generate automated Before vs. After comparison report (`experiments/benchmark_report.md`).

## Phase 4 — Polish, Open-Source Release & DEV.to Article
- [ ] Update `README.md` with real Before vs. After telemetry table and screenshots.
- [ ] Tag release `v1.0.0` and push full milestone history to GitHub.
- [ ] Write publication-grade English DEV.to submission post (`docs/DEVTO_SUBMISSION.md`) with `#sentrychallenge`, trace breakdowns, code snippets, and Sentry screenshots.
- [ ] Publish on DEV.to before December 27, 2026 deadline!
