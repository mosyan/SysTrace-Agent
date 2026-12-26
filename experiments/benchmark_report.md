# 📊 SysTrace-Agent — Before vs. After Sentry Trace Benchmark Report

> **Generated:** 2026-12-26 04:56:37 UTC  
> **Model:** `gh/gpt-4o-mini`  

| Scenario | Mode | Status | Duration | LLM Turns | Input Tokens | Output Tokens | Total Tokens | Tool Calls | Tool Chars | Sentry Trace ID |
| :--- | :--- | :-: | --: | :-: | --: | --: | --: | :-: | --: | :--- |
| `chromeos-sigill` | `baseline` | ERROR | 3.59s | 2 | 2,270 | 93 | **2,363** | 5 | 58,591 | `7306019ee26a4134806fee4e993489cd` |
| `chromeos-sigill` | `optimized` | PASS | 4.32s | 2 | 5,885 | 504 | **6,389** | 5 | 3,138 | `85be4acd6dfc4378885a7726e73d315f` |
| **`chromeos-sigill` Δ** | **Improvement** | — | — | 2→2 | — | — | Fixed crash → PASS | 5→5 | 58,591→3,138 | — |
| `ufs2-mount-panic` | `baseline` | PASS | 5.98s | 2 | 4,906 | 715 | **5,621** | 4 | 767 | `6f8a056b7ee142528d59648869efb331` |
| `ufs2-mount-panic` | `optimized` | PASS | 4.74s | 2 | 5,425 | 591 | **6,016** | 4 | 1,947 | `47f37f5406974954b95f599cb5d6ceb9` |
| **`ufs2-mount-panic` Δ** | **Improvement** | — | **+20.6% faster** | 2→2 | — | — | **-7.0% fewer tokens** | 4→4 | 767→1,947 | — |
| `oom-swap-thrash` | `baseline` | ERROR | 2.33s | 2 | 2,254 | 76 | **2,330** | 4 | 51,499 | `ed648a40c255412baf64f2cb49e76dd4` |
| `oom-swap-thrash` | `optimized` | PASS | 5.03s | 2 | 5,348 | 638 | **5,986** | 4 | 1,774 | `1cdebcb45c2c4ffbb4ccb76367d83f12` |
| **`oom-swap-thrash` Δ** | **Improvement** | — | — | 2→2 | — | — | Fixed crash → PASS | 4→4 | 51,499→1,774 | — |
