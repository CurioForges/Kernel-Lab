# Bootstrap evidence — 2026-12-14

**NOT_QUALIFIED.** Linux x86_64, real v0.0.9 CI artifact from Kernel PR #19, head `1ae6c9d39cef891a0faf7236f57530c188020844` (declared provenance; CI run [49183087123](https://github.com/CurioForges/Kernel/actions/runs/49183087123)). Binary and wheel hashes, measured durations and evidence are in [JSON](bootstrap-2026-12-14.json).

| Sample | Status | Observed evidence |
|---|---|---|
| admission | PASS | Legal/illegal input, wrong type/target, invalid result and exception; only three intended handler executions |
| load | PASS | 1,000 durable calls, 32 concurrency, 1,000 independent executions and matching receipts; no duplicate terminal, live rows or outbox rows |
| storage | PASS | 20 confirmed inserts recovered after SIGKILL |
| rolling | PASS | Old → new, failed candidate leaves new generation serving |
| crash | FAIL | Started cutpoint confirmed with persistent outbox and independent execution; two restarts, one stale outbox row both times; no replay, failure audit remains |
| objects | PASS | 8 MiB SHA-256 verified before and after restart |

First run was interrupted by the execution tool's time limit after the crash sample, before an object result. The object sample was rerun separately and passed. These are six partial scenario samples, not six fully qualified families. Linux only. The tested binary predates [Kernel PR #20](https://github.com/CurioForges/Kernel/pull/20); this is a deliberate failing regression, not evidence about a repaired binary. No production resources used. Raw per-case DB and logs are retained in the original local experiment; the repository contains sanitized measurements and reproducible code, not the raw archive. Full scenario families, additional platforms and long-duration qualification remain unrun.
