# Kernel-Lab

[Atelier Kernel](https://github.com/CurioForges/Kernel)'s public engineering reliability verification laboratory. Kernel-Lab establishes confidence in the Kernel through contract checks, fault injection, stress testing, independent verdicts and sustained operation. The controller runs outside the system under test, with synthetic domains and isolated storage. Review and reproduce the published evidence using the test sources and recorded fingerprints.

**Passing the complete engineering reliability suite (G2) establishes that the Kernel meets the standard for stable, reliable application infrastructure, suitable for software development and production applications.** Continuous and long-duration tests (G3/G4) add evidence of sustained stability.

[View reliability test results](https://curioforges.github.io/Kernel-Lab/) · [Acceptance standard](specification/QUALIFICATION-v1.md) · [Implementation progress](specification/IMPLEMENTATION-STATUS.md). The suite is being implemented incrementally; the dashboard publishes actual results as evidence becomes available.

This construction branch reports the current native Linux and Windows campaign separately from the public standard. Sample results do not establish that G2 has passed; G3/G4 evidence is recorded separately when those stages run.

## Contract and coverage

- [Qualification specification V1.0](specification/QUALIFICATION-v1.md): 20 invariants, 136 required scenario families, fault boundaries and release gates.
- [Scenario catalog](scenarios/catalog.json): machine-readable index of all families. Each implemented sample is mapped to one or more families; no sample certifies a full family.
- [Qualification case matrix](specification/QUALIFICATION-CASE-MATRIX.md): atomic requirements, reusable test designs, and evidence mapping rules. Check consistency with "python scenarios/qualification_plan.py --check".
- [Existing evidence crosswalk](specification/QUALIFICATION-EVIDENCE-CROSSWALK.md): scoped review and run fingerprints for the 75 baseline modules; no automatic requirement verdicts.
- [Bootstrap evidence](reports/bootstrap-2026-12-14.md): first Linux experiment, including the known PR #20 failure.

## Run the initial laboratory

Requires Linux or Windows, Python 3.11+ with pip, an executable Kernel release/CI binary and its matching SDK wheel. Obtain both artifacts from the Kernel build/release and check the published hashes; the lab does not download or modify them. The supplied build SHA is recorded as a declaration; hashes bind the actual bytes, not proof of the build's provenance.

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

The output directory must not exist. The controller allocates a unique local control endpoint, synthetic token, private DB and C4 root per scenario, installs the wheel without fetching dependencies, and records raw evidence. Never give it a production database or run a production domain in this harness. Run on an isolated host or VM. Preserve the entire output directory when investigating failures. Use `--case crash` to run only the PR #20 regression; repeat `--case` to select cases. Default is all executable samples declared for the host platform. An explicitly requested unsupported sample is rejected before starting the Kernel. The example above uses POSIX shell continuation; on Windows run the same arguments on one line with the native executable and Windows paths. Run with assertions enabled.

The executable inventory is discovered from `scenarios/cases/`; the generated evidence dashboard lists the current cases, their family mappings and results. Run `python controller/lab.py --help` to see the current case IDs.

Exit codes: 0 selected samples passed, 1 sample failed, 2 infrastructure/fixture error. Unhandled setup errors also exit nonzero. All bootstrap reports say `NOT_QUALIFIED`; `coverage.json` leaves full families `NOT_RUN`. Raw SQLite reads are version-specific independent diagnostics, not business APIs. SIGKILL is not VM power loss. The short samples are not a throughput or long-term reliability qualification.

## Test the test system

```sh
python -m unittest discover -s tests -v
```

These tests exercise the independent oracle, scenario discovery, build/source-specific verdict selection, tamper rejection and site generation. They do not validate the Kernel binary.

## Next implementation gates

Implement the remaining deterministic transaction cutpoints and durable failure cases first, then storage/logging/observer/backpressure, all three SDKs and supported platforms, controlled combination failures, model/property and mutation tests, full stress and long-duration experiments. Use [the specification](specification/QUALIFICATION-v1.md) as the design authority. A required unimplemented family blocks qualification. No automatic cross-repository CI downloads or paid resources are configured in this bootstrap.

## Public evidence dashboard

The static reliability dashboard is built from the same discovered case modules used by the runner and from the checked-in immutable reports. It is intended for GitHub Pages (`Settings → Pages → Build and deployment → GitHub Actions`). The workflow builds and retains a preview on pull requests; only `main` publishes. No cross-repository test execution or paid compute is configured by this workflow.

```sh
python -m unittest discover -s tests -v
python site/build.py --output _site --revision "$(git rev-parse HEAD)"
python -m http.server 8000 --directory _site
```

Every executable scenario declares `CASE` and `run(lab)` in `scenarios/cases/<id>.py`. It appears in the runner and site automatically; if no matching evidence exists, its verdict is `NOT_RUN`. The qualification catalog is separate: the 136 required families are not automatically qualified by partial samples.

For each run, save the manifest, result journal and summary. Even a failing run is evidence. Preserve the exact tested source files (their SHA-256 hashes are captured at execution), then export the run for review:

```sh
python reports/export.py --run runs/example --id 2026-12-14-example
# When a run was actually interrupted before the summary was written:
python reports/export.py --run runs/interrupted --id 2026-12-14-interrupted --interrupted --note 'Describe the interruption'
```

The exporter refuses to replace an existing run ID or substitute changed test source. Review the synthetic-only evidence for secrets before committing `reports/published/<id>/` and `reports/sources/`. Each sample has a downloadable ZIP, member hashes, source snapshots, verdict and observed results; the site builder checks them against each other. The ZIP contains the allowlisted captured logs/receipts/fault records and a read-only SQL projection, not raw DB/WAL copies or production data. The site can display multiple runs of the same exact artifact/SDK/environment, but a verdict is reused only for identical current test sources. Failed and interrupted reports remain browsable in history. The latest tested build is not necessarily the latest released build; no full qualification is inferred from the current partial samples.

The initial six-sample report remains preserved. The subsequent runs include the first control authorization and owner-lock tests, a deliberately retained interrupted run, and a targeted retest. All tested artifacts remain v0.0.9 from Kernel PR #19; no claim is made about the repaired PR #20 binary or any later release.
