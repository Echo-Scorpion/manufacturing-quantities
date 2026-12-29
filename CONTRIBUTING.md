# Contributing to Manufacturing Quantities

Start with the [purchase example](README.md) and [v1 contract](SPEC.md). Use only fictional parts, suppliers and events in reports and tests. Keep personal details, access credentials, real ledgers and commercial terms out of the repository. See [security reporting](SECURITY.md) for sensitive problems.

See the [code of conduct](https://github.com/Echo-Scorpion/manufacturing-quantities/blob/main/CODE_OF_CONDUCT.md) for respectful review and how to report abuse.

## Propose a change

1. Describe the business operation, expected unit and smallest valid result. For a disputed purchase, give the next smaller legal count and show why it fails.
2. Add a minimal input to `examples/<name>/input.json`, a matching `expected/<name>.json` and a derivation in [the case guide](docs/CASES.md). Compute the answer independently. Use focused tests for malformed inputs, multi-line plans, events and historical replay. Include a nearby counterexample.
3. Keep decimal inputs as strings. Test the same files in both calculators. Cover new wire behavior in the TypeScript and Rust readers. Preserve original decisions and explain any profile migration before changing a contract.
4. Add distributable source paths to `tools/sources.txt`. Keep its entries unique, sorted and relative to the checkout. Update the build checks and the affected package file lists if adding a new file type.

## Check the result

Use [the build guide](docs/BUILD.md) for installation. Run these commands from the root.

```sh
python -m tools.review
python verify.py --run python app.py
python verify.py --run node cli.mjs
python -m tools.ci
```

Run `python -m tools.release` in a clean checkout before proposing a distribution change. Include the exact commands, versions, results, skipped checks and sample outputs in the pull request. Test user-facing changes with the offline walkthrough. Avoid generated files and unrelated formatting changes.

Submit work you have the right to contribute under the [Apache License 2.0](LICENSE). Identify any upstream material, preserve its attribution and update [third-party information](THIRD_PARTY.md). Adding a dependency requires a reason and a check of the packaged contents.
