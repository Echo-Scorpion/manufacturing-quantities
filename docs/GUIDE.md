# Consumer guide · 0.1.0

Start with an approved net requirement and an agreement snapshot. Use a decision to support review. Only the ERP can issue an order, post stock or decide what supply covers a work order.

## Choose a consumer

| Consumer | Use it for | Check before acting |
| --- | --- | --- |
| Python | Sizing, planning, revision comparison and local SQLite history | Current authorizations and source revisions |
| TypeScript | Independent parity tests, offline previews, read-only display and stock replay | Revalidate offline previews with the authority |
| Rust | Consume the original v1 JSON and match known result types | The authority owns agreement selection and arithmetic |

**Local installs.** Use the files under `artifacts/` from the verified build. For a clean Python environment run the following from the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --no-deps .\artifacts\manufacturing_quantities-0.1.0-py3-none-any.whl
.\.venv\Scripts\quantity-plan.exe examples/01-pairs-of-boxes
```

In a separate new Node project, install the local tarball with `npm install --offline --ignore-scripts --no-audit --no-fund PATH_TO_TARBALL`. The package is `manufacturing-quantities-0.1.0.tgz`. Use ESM import or its `quantity-check` command. It ships JavaScript and declarations. The library and CLIs have no runtime npm dependencies. The TypeScript compiler is a build dependency.

Try the local executable against the example inside the installed package. On Windows use `.\node_modules\.bin\quantity-check.cmd` in place of `./node_modules/.bin/quantity-check`.

```sh
./node_modules/.bin/quantity-check ./node_modules/manufacturing-quantities/examples/01-pairs-of-boxes
```

For Rust, extract `quantity-wire-0.1.0.crate` as a gzip tar archive in a clean consumer folder and add `quantity-wire = { path = "quantity-wire-0.1.0" }` under Cargo dependencies. Use `cargo run --offline` with the locked dependencies cached. The wire crate uses Serde and serde_json. From this source tree the following command passes an exact decision through the reader.

```powershell
python app.py examples/11-just-over-a-pack | cargo run --quiet --locked --offline --manifest-path rust/Cargo.toml
```

In Rust use `quantity_wire::read(text)`. Match `Decision::Sized`, `Decision::Adjusted` and `Decision::Review`. Preserve exact strings intact. The reader checks structure, canonical syntax, known reviews, count safety and zero consistency. It cannot check the business policy from a result alone. Direct Serde deserialization skips additional checks. A new calculator would need its own deployment requirement and all shared conformance tests.

## Size and compare two requests

The following examples use the source tree or the unpacked source archive for fictional inputs. A planner computes 5 × 4 / 0.80 = 25. Adding 20% instead gives 24 and loses a pair of boxes. If 23 pieces are on time and two are already sourced late, the net unsourced amount is zero. The ERP must address the timing risk.

```python
from copy import deepcopy
from pathlib import Path
from manufacturing_quantities import decode, plan

data = decode(Path("demo/receiving.json").read_text("utf8"))
line = data["lines"][0]
assert plan([line])["groups"][0]["result"]["received"] == "48"
covered = deepcopy(line)
covered["coverage"].update(on_time="23", late="2")
covered["packet"]["quantity"] = "0"
assert plan([covered])["groups"][0]["result"]["order_packs"] == 0

requests = []
for key in ("L1", "L2"):
    request = deepcopy(line)
    request.pop("coverage")
    request.update(id=key)
    request["packet"]["quantity"] = "12"
    requests.append(request)

individual = plan(requests)
assert [g["result"]["received"] for g in individual["groups"]] == ["24", "24"]

# Simulated trusted ERP evidence, never a client-supplied permission.
grant = {"reference": "demo-approval", "by": "buyer", "scope": deepcopy(requests)}
combined = plan(requests, authorization=grant)
assert combined["groups"][0]["result"]["received"] == "24"
requests[1]["packet"]["quantity"] = "13"
assert plan(requests, authorization=grant)["code"] == "authorization_mismatch"
```

Use stable source identities. Freeze the approval independently of any editable form. A live reference to a changing object cannot establish historical consent. Use a new authorization reference after edits. If a grant is withdrawn, omit it when checking the old handoff. Size the lines separately in a new preview or obtain a fresh scoped grant. Never reuse an old combined result.

## Read a decision and check it independently

This ES module runs from the project root after `npm run build`. It also works with the local package and the same sample file. On a connected screen, bind the authority’s original response to the request identity and revisions before displaying it. A caller must not construct authority from its own preview.

```javascript
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { decode, preview, readDecision, plan, replayStock } from "manufacturing-quantities";

const read = path => readFileSync(path, "utf8");
const sample = decode(read("demo/receiving.json"));
const server = readDecision(read("expected/01-pairs-of-boxes.json"));
const local = preview(sample.lines[0].packet);
assert.deepEqual(local.result, server);
assert.equal(local.explanation.previous_legal, "24");

const purchase = plan(sample.lines);
assert.equal(purchase.status, "planned");
const stock = replayStock(purchase.groups[0], sample.events);
assert.equal(stock.net, "36");
```

Both `preview` calls take one packet containing its terms and conversion. Python stores the broader snapshot in `History.record`. For TypeScript, the optional second parameter to `plan(lines, authorization)` is a grant with the same shape as Python’s keyword argument. Without it, lines remain separate. The display reader verifies the arithmetic identity received − required = overage and the half-even display. It does not choose a vendor. Keep decimal strings from acquisition through serialization. A JSON number already rounded by another system cannot be made exact afterward.

## Retain the original decision

The Python journal is a dedicated local evidence file. Open one connection per worker. The example uses a temporary file. In a real integration choose an application-owned persistent path and configure backups separately.

```python
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from manufacturing_quantities import Conflict, History, decode

data = decode(Path("demo/receiving.json").read_text("utf8"))
lines, events = data["lines"], data["events"]
with TemporaryDirectory() as folder:
    path = Path(folder) / "journal.sqlite"
    with History(path) as log:
        saved = log.record("D1", lines, recorded_at="2026-06-01T08:00:00Z")
        log.check_current("D1", lines)
        # The ERP has already issued the fictional external reference.
        log.link_order("D1", "WO-1", "PO-1/1", lines)
        first = log.append("PO-1/1", events[0])
        assert (first["received"], first["held"], first["usable"]) == ("24", "6", "18")

    with History(path) as log:
        assert log.append("PO-1/1", events[0]) == first
        revised = deepcopy(lines)
        packet = revised[0]["packet"]
        packet["as_of"] = "2026-06-06"
        packet["terms"].append(dict(packet["terms"][0], version="A-10",
            effective="2026-06-06", per_pack="10", multiple=1))
        diff = log.compare("D1", revised)
        assert diff["status"] == "stale"
        assert diff["after"]["groups"][0]["result"]["received"] == "30"
        try:
            log.check_current("D1", revised)
        except Conflict:
            pass
        else:
            raise AssertionError("the outdated preview should be withdrawn")
        log.record("D2", revised, recorded_at="2026-06-06T09:00:00Z", supersedes="D1")
        for event in events[1:]:
            log.append("PO-1/1", event)
        assert log.replay("D1") == saved
        assert log.balance("PO-1/1", as_of=events[0]["at"]) == first
        assert log.balance("PO-1/1")["net"] == "36"
```

### Recovery and boundaries

* `record` saves the exact original payload, approval, time, profile, predecessor and plan. Repeat the same ID only with identical evidence. Corrections use a later timestamp and their own ID. A previously accepted grant reference cannot change owner or scope.
* `compare` reports changed evidence fields, before and after plans, and any successor. `check_current` rejects stale, superseded or reviewed evidence. A current zero result still means no order.
* The ERP must check permissions, freshness and business idempotency in its own release transaction. The journal cannot make an external write atomic. `link_order` records an existing ERP order-line reference. A group is addressed by its first demand ID. Each site and demand ID can be linked once. Keep IDs unique across the lifetime of that journal. Issue distinct IDs for genuinely new demand.
* After a lost reply, resend the original decision, order reference or event with the original ID and content. A repeated event returns the current balance and adds nothing. A known order-link retry returns the original evidence even after correction. This confirms a prior effect only. A changed payload conflicts.
* `events`, `order` and `balance` preserve the distinction between an original commitment, later facts and current stock. Use the original receipt ID and stock unit for returns. No automatic replenishment occurs.
* The journal is append-only through the API. It relies on a trusted local database and file permissions. It does not establish identity, prevent privileged file edits or provide cross-system exactly-once delivery. An unsupported profile or failed recomputation stops replay. Retain the original package for future migrations. Back up the closed file and test restoration before changing a profile.
* Interpret a business `review` as a hold. Repair malformed input reported by `InputError`. On `Conflict`, retrieve existing evidence and reconcile it with the ERP. On storage or process failure, reopen before retrying. Do not invent new event IDs for uncertain outcomes.

## Other units and policies

```python
from manufacturing_quantities import calculate, cut_dimension

change = calculate({"operation": "adjust", "quantity": "-2355",
    "unit": "MM", "stock_unit": "M",
    "conversion": {"source": "MM", "target": "M", "numerator": 1, "denominator": 1000}})
assert change == {"status": "adjusted", "exact": "-471/200", "display": "-2.36"}
assert cut_dimension("999.0001", "MM", "MM")["code"] == "unrepresentable_dimension"
assert cut_dimension("1", "IN", "MM", {"source": "IN", "target": "MM",
    "numerator": 127, "denominator": 5})["ticks"] == 25400
```

Pass length, unit, origin and conversion evidence to the cutting system separately. Keep kerf, trim, allowances and feasibility there. A total of 2,000 mm does not establish that two 1,000 mm parts fit a 2,000 mm bar with a nonzero cut width.

Add supplier changes as new terms. Explicitly end an old agreement if it must never become applicable again. Do not encode packaging as a global physical unit conversion. To add a unit family, extend the two controlled vocabularies and provide independently worked direction, mismatch and missing-mapping cases. A new rounding or stock policy needs a new conformance profile, retained old replay behavior and separate rollout approval. Keep vendor data and private application adapters outside this project.

## Local build

See [building from a clean checkout](BUILD.md) for tool versions, dependency installation, offline operation and the local package checks. For routine changes, [run conformance](VERIFICATION.md) on the same inputs in both calculators.

## Adoption and rollback

Run shadow comparisons before enabling an integration. Save the input evidence and both answers on disagreement. Hold affected purchases, inspect the mapping and date scope, then agree the expected answer independently. Keep the previous application path available until the new path has proved replay, retry and reconciliation. Roll back by routing new calculations to the prior application. Keep old decision records and actual stock events intact.
