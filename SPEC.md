# Exact quantities and order sizing

The v1 contract separates physical conversion, commercial purchase rules, display rounding and inventory evidence. The journal records profile `manufacturing-quantities/1`. The [first 15 expected objects](README.md#original-reference-cases) stay unchanged. Explanations and journal fields travel outside these objects.

## Inputs and supported limits

Each CLI reads only the regular file `input.json` in the supplied directory. Paths may be absolute, contain spaces and have arbitrary names. Use UTF-8 JSON. Files may have a UTF-8 BOM. For direct calls pass ordinary JSON data, and use `decode(text)` on unparsed text.

| Value | Rules |
| --- | --- |
| Quantity, pack content, yield, measurement, clearance and return amounts | Decimal strings matching `-?[0-9]+(\.[0-9]+)?`. Up to 72 digits, at most 60 fractional. Leading zeros are accepted. No plus sign, whitespace, exponent, fraction input or implicit binary floating point. |
| Integer metadata | Integer tokens with absolute value at most 9,007,199,254,740,991. Counts and conversion terms are positive. The minimum can be zero. No booleans, exponents or floating-point spelling. |
| Exact output | Reduced `n/d` with positive denominator, an integer string for denominator one, and `"0"` for zero. Each component has at most 512 digits, including running aggregates. No negative zero. |
| Identity | 1–128 Unicode code points. No outer ASCII spaces, control characters or unpaired surrogates. Match exactly, including case, punctuation and leading zeros. |
| Date and time | Gregorian `YYYY-MM-DD`, years 0001–9999. Stock and journal instants require `YYYY-MM-DDTHH:MM:SSZ`, whole UTC seconds. |
| Size | 1 MiB per decoded input file or text. The journal also caps its combined lines and authorization input at 1 MiB per decision and each incoming event at 1 MiB. Up to 1,000 rows each for terms, demand lines and stock events. |

Duplicate keys, unsupported fields, wrong types, malformed values and invalid clocks are input errors. The CLIs write diagnostics to stderr and exit nonzero. A structurally valid business review exits zero. Callers must inspect status. Python uses `InputError` and the TypeScript public API exposes `InputError`. Only decoding the original text can detect duplicate keys and original number spelling.

## One packet

Every packet has `operation` (`order` or `adjust`), `quantity`, `unit`, `stock_unit` and optionally `conversion` or null. A conversion has `source`, `target`, positive integer `numerator` and `denominator`, plus an optional `version`. This mapping applies to that packet alone. The caller supplies authorized values for this item, revision and date. There is no global conversion graph.

Known families are count (`EA`), length (`MM`, `M`, `IN`, `FT`, `YD`) and mass (`G`, `KG`). Equal known units have identity factor 1. Unknown codes never become identity mappings. For two different units in the same family require the specified forward mapping. No implicit inverse, alias or transitive mapping is allowed.

An order additionally requires `part`, `supplier`, `as_of` and `terms`. Each term has those part and supplier identifiers, `stock_unit`, inclusive `effective` date, `version`, positive decimal `per_pack` and positive whole `multiple`. Optional fields follow.

| Field | Meaning |
| --- | --- |
| `expires` | Inclusive end date, at least the effective date. A still-valid older rule can apply again after a newer rule expires. End old agreements explicitly if that is unwanted. |
| `minimum_packs` | Lower bound in sellable increments for positive demand, default zero. |
| `increments_per_container` | Sellable increments per physical container, default one. A half-box of six is `per_pack="6"` with two increments per box. Opening a box in stores never grants purchasing permission. |
| `basis` | `fixed` by default. `nominal` is limited to mass and requires a positive actual measurement at receipt. |

Validate every rule. Versions are unique within **part, supplier and stock unit** in an input. [Case 08](examples/08-no-current-terms/input.json) uses the same version string under two distinct parts. Use a new version for amendments. The journal stores actual content in addition to identifiers.

## Ordering and review precedence

After structural validation, return only `{"status":"review","code":"…"}` on the first applicable finding.

1. `negative_demand` for a negative order.
2. `unknown_unit` for an unrecognized code, including two equal unknown codes.
3. `dimension_mismatch` across families, even if a factor is present.
4. `missing_conversion` if the directed mapping is absent or points elsewhere.
5. `missing_terms` when no exact part, supplier and stock-unit rule covers the order date.
6. `ambiguous_terms` for a tie at the latest eligible effective date. An older tie does not block a unique later rule.
7. `quantity_out_of_range` if an order count or exact aggregate would exceed the profile.

Compute `required = quantity × numerator / denominator` exactly. For pack content P, multiple M and minimum L, set H = ceil(required / P). For positive demand set B = max(H, L) and N = M × ceil(B / M). Zero demand keeps H, B and N at zero. An already legal count stays unchanged.

A sized response contains `status="sized"`, selected `version`, exact `required`, integer `whole_packs=H`, integer `order_packs=N`, exact `received=N×P` and exact `overage=received−required`. **Received on the v1 sizing response is planned stock.** Only stock events establish physical receipts.

`preview(packet)` adds a separate explanation with the original quantity and units, exact factor, mapping version, agreement, planning basis, physical container count and the previous legal purchase in stock units. Overages split into H×P−required, (B−H)×P and (N−B)×P. For a positive purchase the previous allowed amount must fall short. Use zero if the next smaller multiple violates the minimum.

* [Pairs of boxes](examples/01-pairs-of-boxes/input.json) gives H=3 and N=4. The order supplies 48 pieces and leaves 11+12=23 extra.
* [Just over a pack](examples/11-just-over-a-pack/input.json) needs four boxes even when the excess over 24 is one quintillionth. Exactly 24 needs two.
* 3,750 MM mapped by 1/1,000 gives 15/4 M. In 2.5 M packs sold in threes the purchase supplies 15/2 M and leaves 15/4 M.

## Signed adjustment

No purchasing fields apply. Use only the unit and directed-conversion checks. Return `status="adjusted"`, the reduced `exact` value and a two-place `display`. Round the exact result to nearest, with ties to even. Values 2.345 and −2.355 display as 2.34 and −2.36. Displayed zero is always `0.00`. Never use the display for another calculation.

## Operational planning

A demand line has `id`, `site`, `need_by`, `demand_revision`, `supply_revision` and an order `packet`. Use the unsourced quantity in the packet’s **source unit**. Line IDs are unique in a request. The ERP supplies the BOM revision and allocation snapshot. It determines which stock and outstanding commitments cover demand.

Optional `coverage` holds decimal strings `builds`, `per_build`, `yield`, `on_time`, `late`. All amounts are nonnegative, with 0 < yield ≤ 1. Check exactly that builds × per_build / yield = on_time + late + unsourced. Late quantities already have a source. Timing risk belongs to planning. Missing coverage means the library accepts the ERP-provided net requirement without recomputing gross. A nonterminating net requirement that cannot be represented by the supplied decimals must be resolved upstream, without silently rounding it.

Validate every current packet, coverage object and grant snapshot before returning a business review. A malformed line raises `InputError` even when an earlier line would require review. The journal saves no decision for that request. A well-formed grant for different demand produces `authorization_mismatch`.

By default `plan` sizes each line independently. Consolidation requires a separate trusted `authorization` with nonempty `by`, `reference` and `scope` containing the entire ordered list of at least two original lines. Compare every value, including quantity text, term arrays and revisions. Object key order is immaterial. Freeze the grant separately when approved. The ERP authenticates the buyer, verifies entitlements and checks revocation again at handoff. A request body, checkbox or matching SKU grants nothing by itself.

Authorized lines must agree on site, need-by date, supply revision, order date and the complete selected agreement. Convert each independently, sum exact stock requirements and size once. Use separate calls for separately authorized sets. No allocations are inferred. Any failure holds the entire request without a partial recommendation.

A plan returns `status="planned"`, the grant reference and buyer or null, and `groups` with source IDs, a sized result and supporting evidence. Plan-specific review codes include `authorization_mismatch`, `incompatible_demand`, `coverage_mismatch` and `fractional_piece_receipt`. The last blocks a proposed delivery of fractional physical EA even when its pack arithmetic is valid. Exact fractional demand that orders whole pieces is supported. A source-specific finding names its line. A review or zero-sized group cannot link to an order.

## Historical evidence and inventory

The [consumer guide](docs/GUIDE.md) covers the Python journal. Store the original effective agreement, demand, mapping and authorization snapshots with the profile and recording time. A superseding decision must keep the ordered site/line identities, have a later timestamp and be the only direct successor. Never replace old evidence. Recompute with its recorded inputs and refuse an unknown profile or inconsistent outcome.

Stock events require unique `event_id`, `kind` and `at`. Use UTC chronological order. Insertion order resolves ties. An optional cutoff includes events at that instant. Identical event retries have no second effect. Reusing an ID with different content fails.

| Event | Required evidence and effect |
| --- | --- |
| `receipt` | Positive whole sellable `packs`, `lot`, `location`, nonnegative stock-unit `held`. Fixed receipts use original pack content. Nominal receipts require `measured` with `quantity`, `unit` and any directed conversion. A fixed receipt cannot replace its pack content with an actual weight. |
| `clear` | Original `receipt_id`, positive `quantity` and original stock `unit`. Move the amount from held to usable within that receipt. |
| `return` | Same evidence plus `from` equal to `held` or `usable`. Remove stock only from that original receipt and bucket. |

No over-receipt, over-return, fractional physical EA, negative bucket or unlinked return is allowed. Open packs equal ordered minus received packs. Returns do not reorder packs. Variance is observed receipts minus the nominal amount of the received packs, before returns. Net received equals received minus returned and also held plus usable. A pure replay expects a trusted, positive planned group. Invalid event evidence raises an input error.

For cutting, pass a positive exact length and a target job unit of MM or IN. The adapter returns exactly representable thousandths, up to 100,000,000 ticks. Invalid job units or precision require review. Nothing here decides whether pieces fit a bar, sheet or machine.

## Command-line and compatibility checks

Ordinary invocation takes one directory and writes one UTF-8 JSON answer. `--explain` includes evidence. With `--batch`, supply 1–64 separate directories. Answers use one JSON object per line in order. A malformed packet aborts the batch before any output. Modeled reviews remain independent. Neither CLI has a consolidation or posting option.

Run `python verify.py --run python app.py` and `python verify.py --run node cli.mjs` for isolated checks. The checker compares exact keys, JSON types, values and array order on fresh copies. It verifies that input files stay unchanged. `python verify.py` alone only checks file structure. The [conformance guide](docs/VERIFICATION.md) covers independent enumeration, decision readers, history and fault tests.
