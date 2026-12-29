import { Ratio, check } from "./ratio.ts";
import { validate, validateTerm, label, fields, day, count, type Conversion } from "./wire.ts";
import { convert } from "./engine.ts";
import { same, type Group } from "./planning.ts";

interface EventIdentity {
  event_id: string;
  at: string;
}
export interface Receipt extends EventIdentity {
  kind: "receipt";
  packs: number;
  held: string;
  lot: string;
  location: string;
  measured?: {quantity: string; unit: string; conversion?: Conversion | null};
}
type Action = EventIdentity & {receipt_id: string; quantity: string; unit: string};
export type StockEvent = Receipt | (Action & {kind: "clear"}) |
  (Action & {kind: "return"; from: "held" | "usable"});

interface Amounts {
  held: Ratio;
  usable: Ratio;
  returned: Ratio;
  received: Ratio;
}
type ReceiptAmounts = Amounts & {
  receipt_id: string; lot: string; location: string; packs: number;
};

function instant(v: string) {
  check(typeof v === "string" && /^[0-9]{4}-[0-9]{2}-[0-9]{2}T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]Z$/.test(v),
    "expected UTC YYYY-MM-DDTHH:MM:SSZ");
  day(v.slice(0, 10), "at");
}

function amount(q: Ratio, unit: string): Ratio {
  check(q.n >= 0n, "stock amount cannot be negative");
  check(unit !== "EA" || q.d === 1n, "posted pieces must be whole");
  return q;
}

export function cutDimension(quantity: string, unit: string, jobUnit: string, mapping: Conversion | null = null) {
  Ratio.decimal(quantity, "quantity", true);
  label(unit, "unit");
  label(jobUnit, "job_unit");
  if (jobUnit !== "MM" && jobUnit !== "IN")
    return {status: "review", code: "unsupported_job_unit"} as const;
  const packet = {operation: "adjust", quantity, unit, stock_unit: jobUnit, conversion: mapping};
  validate(packet);
  const change = convert(packet);
  if (typeof change === "string") return {status: "review", code: change} as const;
  const ticks = change.required.scale(1000n);
  if (ticks.d !== 1n || ticks.n > 100000000n)
    return {status: "review", code: "unrepresentable_dimension"} as const;
  return {status: "dimension", ticks: Number(ticks.n), unit: jobUnit.toLowerCase()} as const;
}

function receipt(event: Receipt, pack: Ratio, unit: string, nominal: boolean): ReceiptAmounts {
  fields(event, "kind event_id at packs lot location held", "measured", "receipt");
  label(event.lot, "lot");
  label(event.location, "location");
  count(event.packs, "packs");
  let actual = pack.scale(BigInt(event.packs));
  if (nominal) {
    const measure = event.measured;
    fields(measure, "unit quantity", "conversion", "measured");
    const p = {operation: "adjust", stock_unit: unit, ...measure};
    validate(p);
    const change = convert(p);
    check(typeof change !== "string", "invalid measurement conversion");
    actual = change.required;
    check(actual.n > 0n, "measurement must be positive");
  } else {
    check(!("measured" in event), "fixed packs cannot substitute an actual weight");
  }
  const held = amount(Ratio.decimal(event.held, "held"), unit);
  return {
    receipt_id: event.event_id, lot: event.lot, location: event.location, packs: event.packs,
    held, received: amount(actual, unit), usable: amount(actual.minus(held), unit), returned: new Ratio(0n),
  };
}

/** Replay confirmed events, separately from nominal order sizing. */
export function replayStock(group: Group, events: StockEvent[], asOf?: string) {
  if (asOf !== undefined) instant(asOf);
  const agreement = group.explanation.agreement;
  validateTerm(agreement, "agreement");
  const unit = agreement.stock_unit;
  const pack = Ratio.decimal(agreement.per_pack, "per_pack", true);
  const ordered = group.result.order_packs;
  count(ordered, "order_packs");
  check(group.result.status === "sized" && group.result.version === agreement.version &&
    BigInt(ordered) % BigInt(agreement.multiple) === 0n && ordered >= (agreement.minimum_packs ?? 0) &&
    group.result.received === String(pack.scale(BigInt(ordered))), "inconsistent purchase evidence");
  const seen = new Map<string, StockEvent>();
  const receipts = new Map<string, ReceiptAmounts>();
  let remaining = ordered;
  let last = "";
  check(Array.isArray(events) && events.length <= 1000, "events must contain 0..1000 rows");
  for (const e of events) {
    check(e !== null && typeof e === "object", "expected an event");
    label(e.event_id, "event_id");
    instant(e.at);
    if (asOf !== undefined && e.at > asOf) continue;
    if (seen.has(e.event_id)) {
      check(same(seen.get(e.event_id), e), "conflicting duplicate event");
      continue;
    }
    check(e.at >= last, "events must be chronological");
    last = e.at;
    seen.set(e.event_id, e);
    if (e.kind === "receipt") {
      const row = receipt(e, pack, unit, agreement.basis === "nominal");
      remaining -= e.packs;
      check(remaining >= 0, "over-receipt needs separate authorization");
      receipts.set(e.event_id, row);
    } else {
      check(e.kind === "return" || e.kind === "clear", "unsupported stock event");
      fields(e, "kind event_id at receipt_id quantity unit" + (e.kind === "return" ? " from" : ""));
      label(e.receipt_id, "receipt_id");
      const source = receipts.get(e.receipt_id);
      check(source && e.unit === unit, "unknown receipt or wrong unit");
      const q = amount(Ratio.decimal(e.quantity, "quantity", true), unit);
      const origin = e.kind === "return" ? e.from : "held";
      check(origin === "held" || origin === "usable", "invalid return source");
      source[origin] = amount(source[origin].minus(q), unit);
      const target = e.kind === "return" ? "returned" : "usable";
      source[target] = source[target].plus(q);
    }
  }
  const rows = [...receipts.values()];
  const sum = (key: keyof Amounts) => rows.reduce((v, r) => {
    const total = v.plus(r[key]);
    check(total.fits(), "stock total outside exact range");
    return total;
  }, new Ratio(0n));
  const received = sum("received"), returned = sum("returned");
  const held = sum("held"), usable = sum("usable"), net = received.minus(returned);
  const variance = received.minus(pack.scale(BigInt(ordered - remaining)));
  check(net.fits() && variance.fits(), "stock balance outside exact range");
  check(net.minus(held.plus(usable)).n === 0n, "stock conservation failed");
  return {
    unit, version: agreement.version, open_packs: remaining, net: String(net),
    variance: String(variance),
    received: String(received), returned: String(returned), held: String(held), usable: String(usable),
    receipts: rows.map(r => ({...r, received: String(r.received), returned: String(r.returned),
      held: String(r.held), usable: String(r.usable)})),
  };
}
