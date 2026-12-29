# Build and verify locally

Start at the root of a clean checkout. Use Python 3.13+ and Node.js 24+ for the calculators. The full build also needs npm, Cargo, rustfmt and Clippy. The reference toolchain uses Python 3.14, TypeScript 5.9.3 and Rust 1.93.0. The Python runtime library uses the standard library. The JavaScript package ships compiled ES modules and TypeScript declarations.

## Prepare a development environment

Create and activate a virtual environment. Use `python -m venv .venv` followed by `. .venv/bin/activate` on a POSIX shell or `.\.venv\Scripts\Activate.ps1` in PowerShell. Use `npm.cmd` on Windows if PowerShell blocks `npm.ps1`. With the reference Rust toolchain active, install the following dependencies once.

```sh
python -m pip install --disable-pip-version-check pip==25.2
python -m pip install -r requirements-dev.txt
npm ci --ignore-scripts --no-audit --no-fund
rustup component add rustfmt clippy
cargo fetch --locked --manifest-path rust/Cargo.toml
```

The first installation needs package access or an appropriately populated local cache. Use `npm ci --offline --ignore-scripts --no-audit --no-fund` and `cargo fetch --locked --offline --manifest-path rust/Cargo.toml` with warm caches. Use an offline Python wheel directory with pip's `--no-index --find-links` if needed. Both lockfiles and the Python development requirements belong in version control.

## Exercise a checkout

```sh
python -m demo
npm run demo
python -m tools.ci
```

`npm run demo` builds the TypeScript package and standalone HTML. Open `artifacts/buyer.html` directly in a browser. The [verification guide](VERIFICATION.md) explains the tests and how to isolate one runtime.

For optional browser QA, install the locked development dependencies in `tools/browser` using `npm ci --prefix tools/browser --ignore-scripts --no-audit --no-fund`. Provide an installed Playwright-compatible Chromium executable through `QUANTITY_BROWSER` if the default is unavailable. Run `node tools/browser/check.mjs`. The script opens the local file offline, checks keyboard and touch interactions, verifies input retention, performs selected accessibility checks and saves screenshots in `work/qa/`.

## Local distribution rehearsal

Run `python -m tools.release`. This is a local build. It performs no registry upload, tag creation or deployment. Only files listed in `tools/sources.txt` enter the temporary source tree. The command runs the full checks with offline npm and Cargo caches, builds a wheel with the installed setuptools, packs the npm module and Rust crate, and exercises new consumers. It exports the following files to `artifacts/` after verification.

| File | Contents |
| --- | --- |
| `manufacturing_quantities-0.1.0-py3-none-any.whl` | Python library and `quantity-plan` entry point |
| `manufacturing-quantities-0.1.0.tgz` | ESM, declarations, examples and `quantity-check` |
| `quantity-wire-0.1.0.crate` | Rust reader source and dependency metadata |
| `manufacturing-quantities-0.1.0-source.zip` | Buildable source, documentation and contract tests |
| `buyer.html` | Self-contained walkthrough with license and notice |
| `conformance.json` | Machine-readable case counts, input fingerprints and timings |
| `SHA256SUMS` | Digests of the six files above |

Use `python -m tools.release --smoke-only` to check the packaging and isolated installations without exporting files or running all tests. In either mode the software packages must include the project license, notice and third-party information. The Rust integration tests use repository fixtures, so run them from the full source tree.

Before distributing anything, confirm consistent version and license metadata, review all dependency changes, inspect file lists, verify the source archive and repeat the [consumer examples](GUIDE.md). From `artifacts/`, check the sums with `sha256sum -c SHA256SUMS` or compare each digest using `Get-FileHash -Algorithm SHA256` in PowerShell. Run the checks on the exact revision intended for distribution. Timings and package build timestamps can vary between runs.

The packages are configured for local use. Publication requires a separate maintainer decision. The GitHub workflow only verifies the tree. It does not upload artifacts or use registry credentials.
