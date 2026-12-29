# Conformance

The [contract](../SPEC.md) fixes review precedence and exact response types. The example answers are independent of either CLI. A structural check alone does not run a calculator.

## From the repository root

Use [the build prerequisites](BUILD.md) first. Run the two CLI checks separately to identify which runtime disagrees.

```sh
python verify.py
python verify.py --run python app.py
python verify.py --run node cli.mjs
python -m unittest discover -s tests
node --test --test-concurrency=1 "tests/*.test.mjs"
cargo test --locked --offline --manifest-path rust/Cargo.toml
npm run build
python -m tools.conformance
```

The CLI verifier creates fresh directories, checks exact fields and JSON types, and verifies that the input stays unchanged. `python -m tools.review` is the faster equivalent for day-to-day feedback using independent packets in batches. Batching does not grant permission to combine demand.

## What the checks cover

* The 30 example directories include 15 original cases pinned together with their answers and verifier in `tests/starter.sha256`. New examples cover minimums, split increments, expired terms, exact ratios and bounds. See [case derivations](CASES.md).
* `tools/oracle.py` constructs answers for 19,602 packets without importing a calculator. It enumerates permitted counts against integer coverage inequalities. Decimal half-even quantization checks signed displays. The deliberately unsafe binary64 control misses 65 of 240 artificial boundaries. A second control lets two of five mandatory reviews through. These artificial cases cannot estimate production error rates.
* `tools/conformance.py` checks Python and TypeScript independently against those answers on the same files. It compares the explanations, then verifies TypeScript and Rust readers against the original JSON results. A read-only consumer cannot establish that the correct agreement was selected.
* `tools/mixed.py` checks 528 plans involving feet, inches and half-yard packs. Replacing 1/36 by a new mapping recorded as 2/72 keeps the magnitude unchanged. It still invalidates the old grant. The 48 reopened journals must reproduce both revisions.
* `tools/workflow.py` checks 128 histories with changed agreements, duplicate attempts, holds, clearances and linked returns. `tools/edges.py` tests malformed inputs and exact dimension handoffs.
* `tests/test_interruption.py` stops a child process on either side of a database commit. A retry must produce one local effect. The history tests also exercise concurrent connections.
* `python -m tools.mutations` deliberately removes ten safeguards in disposable copies. Each selected test must pass before the change and fail by assertion afterward.

`python -m tools.ci` runs the complete local suite, including lint, types, the walkthrough and the checks above. See `artifacts/conformance.json` for the run's input fingerprints and counts. For a clean build with isolated consumers, run `python -m tools.release`.

## Hosted checks

The GitHub workflow uses a read-only token and a single Linux runner. Pushes to `main` and pull requests run automatically for a public repository. Private repositories skip automatic runner allocation. A maintainer can request a manual run after confirming budget and approving compute. A skipped job is not a hosted test pass.
