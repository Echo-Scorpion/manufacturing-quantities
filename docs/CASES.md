# Additional reference answers

Each expected answer is written independently of the runtime outputs. The first 15 remain unchanged. The order count always uses the smallest sellable increment.

| Case | Derivation |
| --- | --- |
| [16-repeating-third](../examples/16-repeating-third/input.json) | One foot times 1/3 yard per foot remains 1/3. Only the display rounds. |
| [17-next-day](../examples/17-next-day/input.json) | Case 04 one day later selects the two 20-piece packs effective June 2. |
| [18-unknown-equal](../examples/18-unknown-equal/input.json) | An unsupported code cannot authorize even an identity conversion. |
| [19-reversed](../examples/19-reversed/input.json) | A reverse-only mapping does not authorize the forward direction. |
| [20-minimum](../examples/20-minimum/input.json) | Three boxes rise to a minimum of five, then six in pairs. 72 less 25 leaves 47. |
| [21-zero-minimum](../examples/21-zero-minimum/input.json) | An agreement minimum cannot create demand at zero. |
| [22-split-box](../examples/22-split-box/input.json) | The supplier sells half-boxes of six. Five increments equal 2½ boxes and 30 pieces. |
| [23-expired](../examples/23-expired/input.json) | The agreement ended on May 31. June 1 lies outside its inclusive window. |
| [24-earlier-tie](../examples/24-earlier-tie/input.json) | The unique June 1 rule wins on its last valid date. The earlier tie cannot override it. |
| [25-decimal-length](../examples/25-decimal-length/input.json) | 42/10 divided by 7/10 is exactly six rolls, already a pair multiple. |
| [26-nominal-weight](../examples/26-nominal-weight/input.json) | 18.5 kg needs two nominal 10 kg sacks. Only measurement establishes the real receipt. |
| [27-range-review](../examples/27-range-review/input.json) | The next even count after 2^53 − 1 cannot cross the integer boundary safely. |
| [28-negative-first](../examples/28-negative-first/input.json) | Negative purchasing demand takes precedence over dimension and agreement failures. |
| [29-padded-id](../examples/29-padded-id/input.json) | The part string 7 is different from 0007. |
| [30-third-order](../examples/30-third-order/input.json) | One third yard exceeds three tenths. Four tenths less one third is 1/15 yard. |

## Across operations

* [Fractional pieces](../demo/fractional.json) keeps the original sizing response. Demand of 1.1 EA with 0.5 EA per increment yields three increments and 1.5 planned pieces. The arithmetic excess is 0.4. A physical EA balance cannot accept that receipt, so planning holds it. A multiple of two increments would order four and deliver exactly two pieces.
* [Receipt history](../demo/receiving.json) starts with 25 unsourced pieces after yield. Of the first 24 received, six are held and 18 are usable. Clearance releases six, the next receipt adds 24 and a return against that specific receipt removes 12. The original order stays at 48 and the net balance becomes 36.
* With 23 on time and two already sourced late against the same 25, unsourced demand must be zero. Keeping 25 on the packet fails the coverage equation. Lateness never authorizes buying two more boxes.
* Two 12-piece requests for boxes sold in pairs independently need 24 pieces each. The approved ordered list needs only two boxes together. Changing the quantities, revision, grant owner or order of rows invalidates that evidence.
* A foot and 24 inches convert to 1/3 and 2/3 of a yard. When half-yard packs sell in pairs, each separate order needs two packs. Explicit approval for this pair permits two packs total. Adding 10⁻¹⁸ inch to the second request invalidates that approval. A fresh grant now needs four packs because two supply exactly one yard.
* If request A has negative demand and request B has a zero pack multiple, the batch is malformed. The zero multiple has no valid rounding rule. Repairing it to two leaves a legitimate `negative_demand` hold for A. The journal records only the repaired request. The same validation applies to historical approval snapshots and to coverage on a line with missing terms.
* A cut of 999.0001 mm would require 999000.1 thousandths of a millimetre. The handoff must stop. The adjacent valid 999 mm case needs exactly 999000 ticks.
* A missing mapping is a hold on the entered movement. For −2345 mm, 1/1000 yields −469/200 m and half-even display −2.34 m. Restoring the mapping must preserve the entry. Replacing it with the sample −2355 mm would silently change the movement by 10 mm.
