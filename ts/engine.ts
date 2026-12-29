import { Ratio } from "./ratio.ts";
import { families, validate, type Packet, type Order, type Term } from "./wire.ts";

import type { reviewCodes } from "./reader.ts";
export type ReviewCode = typeof reviewCodes[number];
export type Review = {status: "review"; code: ReviewCode};
export type Sized = {
  status: "sized"; version: string; required: string; whole_packs: number;
  order_packs: number; received: string; overage: string;
};
export type Adjusted = {status: "adjusted"; exact: string; display: string};
export type Result = Review | Adjusted | Sized;
export interface Trace {
  source: string; target: string; quantity: string; factor: string;
  mapping_version: string | null;
}
export type PurchaseEvidence = {
  agreement: Term; planned_basis: "fixed" | "nominal"; containers: string;
  previous_legal: string; overage: {whole: string; minimum: string; multiple: string};
};
export type Preview =
  | {result: Review; explanation: {reason: ReviewCode}}
  | {result: Adjusted; explanation: Trace}
  | {result: Sized; explanation: Trace & PurchaseEvidence};

function hold(code: ReviewCode): Preview {
  return {result: {status: "review", code}, explanation: {reason: code}};
}

export function convert(p: Packet): ReviewCode | {required: Ratio; trace: Trace} {
  const {unit, stock_unit: target, conversion: c} = p;
  const value = Ratio.decimal(p.quantity, "quantity");
  if (p.operation === "order" && value.n < 0n) return "negative_demand";
  if (!families.has(unit) || !families.has(target)) return "unknown_unit";
  if (families.get(unit) !== families.get(target)) return "dimension_mismatch";
  let factor = new Ratio(1n);
  if (unit !== target) {
    if (c?.source !== unit || c.target !== target) return "missing_conversion";
    factor = new Ratio(BigInt(c.numerator), BigInt(c.denominator));
  }
  return {required: value.times(factor), trace: {
    source: unit, target, quantity: p.quantity, factor: String(factor),
    mapping_version: unit !== target ? c?.version ?? null : null,
  }};
}

export function choose(p: Order): Term | ReviewCode {
  let best: Term | undefined;
  let tie = false;
  for (const rule of p.terms) {
    if (rule.part !== p.part || rule.supplier !== p.supplier || rule.stock_unit !== p.stock_unit ||
        rule.effective > p.as_of || (rule.expires && rule.expires < p.as_of)) continue;
    if (!best || rule.effective > best.effective) {
      best = rule;
      tie = false;
    } else if (rule.effective === best.effective) tie = true;
  }
  return tie ? "ambiguous_terms" : best ?? "missing_terms";
}

export function size(required: Ratio, term: Term): ReviewCode | {result: Sized; info: PurchaseEvidence} {
  const pack = Ratio.decimal(term.per_pack, "per_pack", true);
  const numerator = required.n * pack.d;
  const denominator = required.d * pack.n;
  const whole = (numerator + denominator - 1n) / denominator;
  const step = BigInt(term.multiple);
  const minimum = BigInt(term.minimum_packs ?? 0);
  const base = whole && whole < minimum ? minimum : whole;
  const bought = step * ((base + step - 1n) / step);
  if (bought > BigInt(Number.MAX_SAFE_INTEGER)) return "quantity_out_of_range";
  const received = pack.scale(bought);
  if (!received.minus(required).fits() || !pack.scale(whole).minus(required).fits())
    return "quantity_out_of_range";
  return {
    result: {status: "sized", version: term.version, required: String(required),
      whole_packs: Number(whole), order_packs: Number(bought), received: String(received),
      overage: String(received.minus(required))},
    info: {agreement: {...term}, planned_basis: term.basis ?? "fixed",
      containers: String(new Ratio(bought, BigInt(term.increments_per_container ?? 1))),
      previous_legal: String(pack.scale(bought - step < minimum ? 0n : bought - step)),
      overage: {whole: String(pack.scale(whole).minus(required)),
        minimum: String(pack.scale(base - whole)), multiple: String(pack.scale(bought - base))}},
  };
}

export function preview(packet: unknown): Preview {
  validate(packet);
  const converted = convert(packet);
  if (typeof converted === "string") return hold(converted);
  const {required, trace} = converted;
  if (packet.operation === "adjust") {
    return {result: {status: "adjusted", exact: String(required), display: required.display()}, explanation: trace};
  }
  const term = choose(packet);
  if (typeof term === "string") return hold(term);
  const sized = size(required, term);
  if (typeof sized === "string") return hold(sized);
  return {result: sized.result, explanation: {...trace, ...sized.info}};
}

export function calculate(packet: unknown): Result {
  return preview(packet).result;
}
