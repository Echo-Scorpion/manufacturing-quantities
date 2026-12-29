import { Ratio, check } from "./ratio.ts";
import { validate, fields, day, label, type Term, type Order } from "./wire.ts";
import { choose, convert, size, type ReviewCode, type Trace, type Sized, type PurchaseEvidence } from "./engine.ts";

export interface Coverage {
  builds: string;
  per_build: string;
  yield: string;
  on_time: string;
  late: string;
}
export interface Demand {
  id: string;
  site: string;
  need_by: string;
  demand_revision: string;
  supply_revision: string;
  packet: Order;
  coverage?: Coverage;
}
export interface Authorization {
  reference: string;
  by: string;
  scope: Demand[];
}

type Source = Omit<Demand, "packet"> & Trace & {required: string; gross?: string};
export type Group = {
  lines: string[];
  result: Sized;
  explanation: PurchaseEvidence & {sources: Source[]; as_of: string};
};
export type Plan = {
  status: "planned"; authorization: Omit<Authorization, "scope"> | null; groups: Group[];
} | {
  status: "review"; line?: string; code: ReviewCode | "incompatible_demand" |
    "authorization_mismatch" | "coverage_mismatch" | "fractional_piece_receipt";
};

export function same(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length &&
    keys.every(k => Object.hasOwn(b, k) &&
      same((a as Record<string, unknown>)[k], (b as Record<string, unknown>)[k]));
}

function checkDemand(line: unknown, ids: Set<string>): asserts line is Demand {
  fields(line, "id site need_by demand_revision supply_revision packet", "coverage", "line");
  for (const name of ["site", "demand_revision", "supply_revision"]) label(line[name], name);
  day(line.need_by, "need_by");
  label(line.id, "line.id");
  check(!ids.has(line.id), "duplicate line id");
  ids.add(line.id);
}

function matchGross(c: Coverage, net: string): string | null {
  fields(c, "builds per_build yield on_time late", "", "coverage");
  const amount = (k: keyof Coverage) => {
    const value = Ratio.decimal(c[k], "coverage." + k);
    check(value.n >= 0n, "negative coverage");
    return value;
  };
  const yieldRatio = amount("yield");
  check(yieldRatio.n > 0n && yieldRatio.n <= yieldRatio.d, "yield must be in (0, 1]");
  const total = amount("builds").times(amount("per_build"));
  const gross = total.times(new Ratio(yieldRatio.d, yieldRatio.n));
  const covered = amount("on_time").plus(amount("late")).plus(Ratio.decimal(net, "quantity"));
  return gross.minus(covered).n === 0n ? String(gross) : null;
}

/** Validate every packet and its coverage before returning a business finding. */
function inspectLines(lines: Demand[]) {
  check(Array.isArray(lines) && lines.length > 0 && lines.length <= 1000, "lines must contain 1..1000 rows");
  const ids = new Set<string>();
  const inspected = [];
  for (const line of lines) {
    checkDemand(line, ids);
    validate(line.packet);
    check(line.packet.operation === "order", "demand lines must contain orders");
    const gross = "coverage" in line ? matchGross(line.coverage!, line.packet.quantity) : undefined;
    inspected.push({line, gross});
  }
  return inspected;
}

/** Input packets contain demand only. Authorization is a separate ERP-supplied grant. */
export function plan(lines: Demand[], authorization: Authorization | null = null): Plan {
  const inspected = inspectLines(lines);
  if (authorization !== null) {
    fields(authorization, "by reference scope", "", "authorization");
    label(authorization.by, "authorization.by");
    label(authorization.reference, "authorization.reference");
    if (lines.length < 2 || !same(authorization.scope, lines)) {
      inspectLines(authorization.scope);
      return {status: "review", code: "authorization_mismatch"};
    }
  }
  const ready: {term: Term; value: Ratio; source: Source; as_of: string}[] = [];
  for (const {line, gross} of inspected) {
    const {packet: p, coverage, ...identity} = line;
    const converted = convert(p);
    if (typeof converted === "string") return {status: "review", code: converted, line: line.id};
    const term = choose(p);
    if (typeof term === "string") return {status: "review", code: term, line: line.id};
    const source: Source = {...identity, ...converted.trace, required: String(converted.required)};
    if (gross !== undefined) {
      if (gross === null) return {status: "review", code: "coverage_mismatch", line: line.id};
      source.gross = gross;
      source.coverage = {...coverage!};
    }
    ready.push({term, source, value: converted.required, as_of: p.as_of});
  }
  const first = ready[0];
  if (authorization && ready.some(x => x.source.site !== first.source.site ||
      x.source.need_by !== first.source.need_by || x.source.supply_revision !== first.source.supply_revision ||
      x.as_of !== first.as_of || !same(x.term, first.term))) {
    return {status: "review", code: "incompatible_demand"};
  }
  const groups: Group[] = [];
  for (const batch of authorization ? [ready] : ready.map(x => [x])) {
    let net = new Ratio(0n);
    for (const item of batch) {
      net = net.plus(item.value);
      if (!net.fits()) return {status: "review", code: "quantity_out_of_range"};
    }
    const sized = size(net, batch[0].term);
    if (typeof sized === "string") return {status: "review", code: sized};
    if (batch[0].term.stock_unit === "EA" && sized.result.received.includes("/"))
      return {status: "review", code: "fractional_piece_receipt"};
    groups.push({lines: batch.map(x => x.source.id), result: sized.result,
      explanation: {...sized.info, sources: batch.map(x => x.source), as_of: batch[0].as_of}});
  }
  const grant = authorization ? {reference: authorization.reference, by: authorization.by} : null;
  return {status: "planned", authorization: grant, groups};
}
