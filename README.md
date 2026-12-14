# Kernel-Lab

Independent black-box reliability qualification laboratory for [Atelier Kernel](https://github.com/CurioForges/Kernel). The controller runs outside the system under test, with synthetic domains and isolated storage. It does not repair or compensate for kernel defects. This repository is **not yet a completed qualification suite**.

## Contract and coverage

- [Qualification specification V1.0](specification/QUALIFICATION-v1.md): 20 invariants, 136 required scenario families, fault boundaries and release gates.
- [Scenario catalog](scenarios/catalog.json): machine-readable index of all families. Each implemented sample is mapped to one or more families; no sample certifies a full family.
- [Bootstrap evidence](reports/bootstrap-2026-12-14.md): first Linux experiment, including the known PR #20 failure.

## Run the initial laboratory

Requires Linux, Python 3.11+ with pip, an executable Kernel release/CI binary and its matching SDK wheel. Obtain both artifacts from the Kernel build/release and check the published hashes; the lab does not download or modify them. The supplied build SHA is recorded as a declaration; hashes bind the actual bytes, not proof of the build's provenance.

```sh
python controller/lab.py \
  --kernel /absolute/path/to/atelier-kernel \
  --wheel /absolute/path/to/atelier_sdk-0.0.9-py3-none-any.whl \
  --build-sha FULL_40_HEX_COMMIT \
  --kernel-sha256 BINARY_SHA256 \
  --wheel-sha256 WHEEL_SHA256 \
  --output ./runs/example \
  --messages 1000 --concurrency 32
```

The output directory must not exist. The controller allocates a unique local control endpoint, synthetic token, private DB and C4 root per scenario, installs the wheel without fetching dependencies, and records raw evidence. Never give it a production database or run a production domain in this harness. Run on an isolated host or VM. Preserve the entire output directory when investigating failures. Use `--case crash` to run only the PR #20 regression; repeat `--case` to select cases. Default is all six samples. Run with assertions enabled.

| Sample | Families | Current scope |
|---|---|---|
| admission | B05, B06, C08 | Input/type/target/output rejection, handler exception, valid call, independent execution count |
| load | C01 | Durable Python-to-Python batch, receipt/worker/audit identity and route comparison, zero stale rows |
| storage | F01 | Confirmed inserts and reads after SIGKILL of the kernel |
| rolling | J03, J04 | Successful update and failed candidate, independent generation evidence |
| crash | D05, D08 | Started + actual execution + persistent outbox cutpoint, SIGKILL, two restarts, no replay and no stale outbox |
| objects | G07 | 8 MiB C4 object and SHA-256 after SIGKILL/restart |

Exit codes: 0 selected samples passed, 1 sample failed, 2 infrastructure/fixture error. Unhandled setup errors also exit nonzero. All bootstrap reports say `NOT_QUALIFIED`; `coverage.json` leaves full families `NOT_RUN`. Raw SQLite reads are version-specific independent diagnostics, not business APIs. SIGKILL is not VM power loss. The short samples are not a throughput or long-term reliability qualification.

## Test the test system

```sh
python -m unittest discover -s tests -v
```

These tests mutate synthetic evidence to ensure the load oracle rejects duplicate executions, incorrect routes and IDs, duplicate terminal records and stale outbox rows. They do not validate the Kernel binary.

## Next implementation gates

Implement the remaining deterministic transaction cutpoints and durable failure cases first, then storage/logging/observer/backpressure, all three SDKs and supported platforms, controlled combination failures, model/property and mutation tests, full stress and long-duration experiments. Use [the specification](specification/QUALIFICATION-v1.md) as the design authority. A required unimplemented family blocks qualification. No automatic cross-repository CI downloads or paid resources are configured in this bootstrap.
