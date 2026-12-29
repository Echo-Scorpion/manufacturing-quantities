# Components and example data

The Apache-2.0 terms in LICENSE cover this project's own material. Dependencies keep their own terms. The source archive contains manifests and lockfiles. It does not vendor upstream source trees, browser binaries or registry archives.

## Runtime and build dependencies

| Component | Role | Upstream license |
| --- | --- | --- |
| Python standard library, including `fractions` and `sqlite3` | Supplied by the Python installation | See the [Python distribution notices](https://docs.python.org/3/license.html) |
| Node.js and browser APIs | Supplied by the runtime | See the runtime distribution |
| TypeScript 5.9.3 | Development compiler for JavaScript, declarations and the offline example | Apache-2.0. See the compiler package's LICENSE.txt and ThirdPartyNoticeText.txt |
| serde 1.0.228, serde_json 1.0.149 | Rust serialization | MIT OR Apache-2.0 |
| itoa, proc-macro2, quote, serde_core, serde_derive, syn | Locked Rust dependencies | MIT OR Apache-2.0 |
| memchr | Locked Rust dependency | Unlicense OR MIT |
| unicode-ident | Locked Rust dependency | (MIT OR Apache-2.0) AND Unicode-3.0 |
| zmij | Locked Rust dependency | MIT |
| setuptools, Ruff, mypy | Python development tools | MIT |
| playwright-core, axe-core | Optional browser checks | Apache-2.0 and MPL-2.0 respectively |

The Python and JavaScript libraries have no third-party runtime packages. The Rust crate contains this project's reader and declares upstream dependencies. A downstream build that bundles a runtime, binary or additional source should review the actual dependency set and retain the accompanying notices. The browser test tools are separate from the standalone HTML.

## Data

The examples, agreement identifiers, order references and receipts are fictional. Expected results are worked examples of the rules in the contract. The generated cases use integer comparisons and deterministic inputs. No vendor catalog, customer export or external unit database is distributed.
