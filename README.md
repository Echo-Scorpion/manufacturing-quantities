# Manufacturing Quantities

[![Verify quantities on main](https://github.com/Echo-Scorpion/manufacturing-quantities/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/Echo-Scorpion/manufacturing-quantities/actions/workflows/verify.yml) · [Apache-2.0](LICENSE)

A buyer needs **25 pieces**. A box holds 12, and the supplier sells boxes in pairs. Three boxes cover demand with 11 pieces left over. The fourth adds 12 more. The smallest permitted purchase is **4 boxes, 48 pieces, 23 extra**.

This library sizes purchases, explains the excess and replays the evidence after supplier terms change. Use it for purchasing previews, receiving checks and comparisons between runtimes. All examples are fictional.

## Try it from a checkout

Python 3.13 or newer can run the examples with its standard library. From the repository root, run either calculator on the same directory. The Node command needs Node.js 24 or newer.

```sh
python app.py examples/01-pairs-of-boxes
node cli.mjs examples/01-pairs-of-boxes
```

Both commands return the following JSON.

```json
{"status":"sized","version":"A-12","required":"25","whole_packs":3,"order_packs":4,"received":"48","overage":"23"}
```

Try `python app.py --explain examples/01-pairs-of-boxes` to see why the previous legal purchase provides only 24 pieces. Substitute any of these example directories in either command.

| Example | Demand in pieces | Decision |
| --- | --- | --- |
| [15 · Exact pair](examples/15-exact-multiple/input.json) | `24.000` | [2 boxes, 24 planned pieces](expected/15-exact-multiple.json) |
| [11 · Just above a pair](examples/11-just-over-a-pack/input.json) | `24.000000000000000001` | [4 boxes, 48 planned pieces](expected/11-just-over-a-pack.json) |
| [09 · Two current agreements](examples/09-two-current-rules/input.json) | `25` | [Review required](expected/09-two-current-rules.json) with `ambiguous_terms` and no recommendation |

The first two requests differ by one quintillionth of a piece. Supply quantities as decimal strings to preserve that difference. In the last case the buyer must resolve which agreement applies before ordering.

### Purchasing and inventory

The v1 sizing field `received` means **planned stock**. Run `python -m demo` to follow a revisioned BOM through a temporary SQLite journal. Five assemblies × four good pieces at 80% yield require 25 pieces. The caller reports all 25 as unsourced.

| Evidence | Quantity |
| --- | --- |
| Original order in pairs | 48 planned |
| Two boxes arrive with six pieces held | 24 physically received, 18 usable |
| A new supplier agreement sells boxes of ten singly | A new request would buy 30. The original order stays at 48. |
| Clear the hold, receive two more original boxes and return 12 against their receipt | 36 usable, zero boxes outstanding |
| Separate inventory adjustment of −2355 mm | Exact movement −471/200 m, displayed as −2.36 m |

A return reduces the actual balance. It never rounds up to a supplier multiple or buys a replacement.

## Install and integrate

Use a virtual environment for Python. To install from a checkout with access to the build requirements, run `python -m pip install --no-deps .`. This installs the `quantity-plan` command. For an offline installation, use the [locally built packages](docs/GUIDE.md#choose-a-consumer). No registry release is required.

| Runtime | Public entry point | Responsibility |
| --- | --- | --- |
| Python 3.13+ | `manufacturing_quantities` and `quantity-plan` | Authoritative exact calculation, planning, historical journal and stock replay |
| Node.js 24+ | `manufacturing-quantities` and `quantity-check` | Independent TypeScript calculation, stock replay and read-only decision validation |
| Rust | `quantity_wire::read` and the `quantity-wire` binary | Validate and round-trip a v1 decision. Rust calculation is deferred until an offline caller needs it and passes the same conformance checks. |

```python
from pathlib import Path
from manufacturing_quantities import decode, preview

packet = decode(Path("examples/01-pairs-of-boxes/input.json").read_text("utf8"))
view = preview(packet)
assert view["result"]["order_packs"] == 4
assert view["explanation"]["previous_legal"] == "24"
assert view["explanation"]["overage"] == {"whole": "11", "minimum": "0", "multiple": "12"}
```

To build the TypeScript package and the self-contained buyer walkthrough, run the following commands. On Windows, use `npm.cmd` if PowerShell blocks `npm.ps1`.

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run demo
```

Open `artifacts/buyer.html` in a browser. Save a preview, change the agreement, then try **Two requests**. The demo runs offline and resets on reload.

With Cargo and Rust installed, read the exact boundary decision through the Rust adapter.

```sh
python app.py examples/11-just-over-a-pack | cargo run --quiet --locked --manifest-path rust/Cargo.toml
```

## Decision boundaries

* Size each line separately by default. Two requests for 12 pieces buy 48 total. Only a trusted grant for those exact compatible lines permits a combined purchase of 24. Revalidate after any edit.
* The caller supplies net demand, validates identity and permissions, and owns allocation, order release and posting. The library does not connect to an ERP or solve cutting layouts.
* Missing directed conversions, unknown units and tied current agreements stop for review. A review is a successful CLI response with no purchase recommendation. Malformed input exits nonzero.
* The v1 limits include 72 decimal digits, 60 fractional places and integer counts up to 9,007,199,254,740,991. See the [contract](SPEC.md) for the full wire rules and rounding policy.

## Test and build

```sh
python verify.py
python verify.py --run python app.py
python verify.py --run node cli.mjs
python -m tools.review
```

The first command only checks structure. The next two compare each CLI against the examples in isolated processes. The last batches independent packets to shorten the feedback loop.

The [full conformance check](docs/VERIFICATION.md#what-the-checks-cover) compares each calculator against 19,602 independently derived answers. A deliberately unsafe floating-point calculation misses 65 of 240 synthetic boundary cases. That count demonstrates why exact inputs matter. It cannot estimate a production error rate.

* [Consumer guide](docs/GUIDE.md) includes Python and TypeScript examples, approval evidence, partial receipts and recovery.
* [Build and packaging](docs/BUILD.md) covers dependencies, clean builds, local packages and checksums.
* [Conformance](docs/VERIFICATION.md) describes the independent oracle, changed histories, failure tests and Rust checks.
* [Contributing](CONTRIBUTING.md) and [security reporting](SECURITY.md) explain how to share a reproducible case safely.

## Original reference cases

See [the extended cases](docs/CASES.md) for repeating ratios, split increments, minimums, supplier changes and range limits.

<details>
<summary>Inputs and expected answers for the first 15 cases</summary>

| Example | Input files | Expected JSON |
| --- | --- | --- |
| [01-pairs-of-boxes](examples/01-pairs-of-boxes/) | [input.json](examples/01-pairs-of-boxes/input.json) | [Answer](expected/01-pairs-of-boxes.json) |
| [02-zero](examples/02-zero/) | [input.json](examples/02-zero/input.json) | [Answer](expected/02-zero.json) |
| [03-other-supplier](examples/03-other-supplier/) | [input.json](examples/03-other-supplier/input.json) | [Answer](expected/03-other-supplier.json) |
| [04-effective-date](examples/04-effective-date/) | [input.json](examples/04-effective-date/input.json) | [Answer](expected/04-effective-date.json) |
| [05-fractional-length](examples/05-fractional-length/) | [input.json](examples/05-fractional-length/input.json) | [Answer](expected/05-fractional-length.json) |
| [06-conversion-absent](examples/06-conversion-absent/) | [input.json](examples/06-conversion-absent/input.json) | [Answer](expected/06-conversion-absent.json) |
| [07-unrelated-units](examples/07-unrelated-units/) | [input.json](examples/07-unrelated-units/input.json) | [Answer](expected/07-unrelated-units.json) |
| [08-no-current-terms](examples/08-no-current-terms/) | [input.json](examples/08-no-current-terms/input.json) | [Answer](expected/08-no-current-terms.json) |
| [09-two-current-rules](examples/09-two-current-rules/) | [input.json](examples/09-two-current-rules/input.json) | [Answer](expected/09-two-current-rules.json) |
| [10-negative-demand](examples/10-negative-demand/) | [input.json](examples/10-negative-demand/input.json) | [Answer](expected/10-negative-demand.json) |
| [11-just-over-a-pack](examples/11-just-over-a-pack/) | [input.json](examples/11-just-over-a-pack/input.json) | [Answer](expected/11-just-over-a-pack.json) |
| [12-even-tie](examples/12-even-tie/) | [input.json](examples/12-even-tie/input.json) | [Answer](expected/12-even-tie.json) |
| [13-negative-tie](examples/13-negative-tie/) | [input.json](examples/13-negative-tie/input.json) | [Answer](expected/13-negative-tie.json) |
| [14-no-negative-zero](examples/14-no-negative-zero/) | [input.json](examples/14-no-negative-zero/input.json) | [Answer](expected/14-no-negative-zero.json) |
| [15-exact-multiple](examples/15-exact-multiple/) | [input.json](examples/15-exact-multiple/input.json) | [Answer](expected/15-exact-multiple.json) |

</details>

## License

Copyright 2026 Echo-Scorpion. Project code, documentation and fictional examples are offered under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and [third-party components](THIRD_PARTY.md).
