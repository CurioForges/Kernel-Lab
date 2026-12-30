# Scenario expansion — test construction, not Kernel repair

Baseline: merged PR #1 (`22ba298815c30a835f16fd8577846f62e589c774`). See [full backlog](IMPLEMENTATION-BACKLOG.md).

The objective is correct, independently auditable executable tests for all applicable requirements. A valid FAIL is a successful test construction outcome; it blocks Kernel qualification, not the merge of a correct test. Do not modify Kernel or SDK production sources, weaken the oracle, add compensating business behavior, skip failing cases, or retry away actual violations. Distinguish FAIL (observed violation), INFRA_ERROR (fixture/environment/unknown fault cutpoint), NOT_RUN and PASS. No partial sample certifies a full family.

Order: recover/rebuild the interrupted raw-wire and fault samples; transaction failures and process faults; fan-out/sequence/policies/generation; slow consumer and bounded resources; storage/C4/logs/observer; supervision/ports/control; three SDKs and four platforms; reference state model, fuzz/negative controls, combination faults; full stress/soak. Each batch is independently committed with tests of its oracle and actual artifact-specific evidence where available. Long-running campaigns remain separate from implementation completion.

## Acceptance for a test module

- Map the exact tested subset to catalog IDs, with explicit preconditions, expected result and independent execution observation.
- Verify the fault really happened at the intended boundary. Timeouts alone do not prove a fault; fixture/setup errors must not be misreported as a Kernel defect.
- Verify negative controls deliberately violate the expected invariant and fail. Preserve actual failures; test correctness is separate from target outcome.
- Bound resources/deadlines and isolate/clean up owned processes, files and endpoints. Never access production data.
- Publish source hashes, artifact/SDK hashes, run manifest, actual results, evidence archives and limitations using the shared exporter. Preserve earlier history; do not relabel previous results.
- Automatically discover new modules; no manual UI registration.
