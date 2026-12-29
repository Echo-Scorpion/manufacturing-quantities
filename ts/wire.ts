import { Ratio, check, InputError } from "./ratio.ts";

export interface Conversion {
  source: string;
  target: string;
  numerator: number;
  denominator: number;
  version?: string;
}

export interface Term {
  part: string;
  supplier: string;
  stock_unit: string;
  effective: string;
  version: string;
  per_pack: string;
  multiple: number;
  minimum_packs?: number;
  expires?: string;
  basis?: "fixed" | "nominal";
  increments_per_container?: number;
}

interface Quantity {
  quantity: string;
  unit: string;
  stock_unit: string;
  conversion?: Conversion | null;
}
export interface Order extends Quantity {
  operation: "order";
  part: string;
  supplier: string;
  as_of: string;
  terms: Term[];
}
export interface Adjustment extends Quantity {
  operation: "adjust";
}
export type Packet = Order | Adjustment;

export const families = new Map([
  ["EA", "count"], ["MM", "length"], ["M", "length"], ["IN", "length"],
  ["FT", "length"], ["YD", "length"], ["G", "mass"], ["KG", "mass"]
]);

export function fields(o: unknown, required: string, optional = "", path = "packet"):
  asserts o is Record<string, unknown> {
  check(o !== null && typeof o === "object" && !Array.isArray(o), path + " must be an object");
  const req = required.split(" ");
  for (const key of req) check(Object.hasOwn(o, key), path + "." + key + " is required");
  const allowed = new Set(req.concat(optional ? optional.split(" ") : []));
  for (const key of Object.keys(o)) check(allowed.has(key), path + "." + key + " is unsupported");
}

export function label(v: unknown, name: string): asserts v is string {
  check(typeof v === "string" && Array.from(v).length <= 128 && v.length > 0 &&
    !/[\x00-\x1f\x7f-\x9f\ud800-\udfff]|^ | $/u.test(v),
    name + " must be a nonempty identifier without outer spaces or controls");
}

export function day(v: unknown, name: string): asserts v is string {
  check(typeof v === "string" && /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(v) &&
    v.slice(0, 4) !== "0000", name + " must use YYYY-MM-DD");
  const d = new Date(v + "T00:00:00Z");
  check(!isNaN(d.valueOf()) && d.toISOString().slice(0, 10) === v, name + " must be a calendar date");
}

export function count(n: unknown, name: string, min = 1): asserts n is number {
  check(typeof n === "number" && Number.isSafeInteger(n) && n >= min, name + " out of range");
}

export function validateTerm(o: unknown, path: string): asserts o is Term {
  fields(o, "part supplier stock_unit effective version per_pack multiple",
    "minimum_packs expires basis increments_per_container", path);
  for (const key of ["part", "supplier", "stock_unit", "version"]) label(o[key], path + "." + key);
  day(o.effective, path + ".effective");
  if ("expires" in o) {
    day(o.expires, path + ".expires");
    check(o.expires >= o.effective, path + ".expires precedes effective");
  }
  Ratio.decimal(o.per_pack, path + ".per_pack", true);
  count(o.multiple, path + ".multiple");
  if ("minimum_packs" in o) count(o.minimum_packs, path + ".minimum_packs", 0);
  if ("increments_per_container" in o) count(o.increments_per_container, path + ".increments_per_container");
  if ("basis" in o) check(o.basis === "fixed" ||
    (o.basis === "nominal" && families.get(String(o.stock_unit)) === "mass"), path + ".basis is invalid");
}

export function validate(o: unknown): asserts o is Packet {
  fields(o, "operation quantity unit stock_unit", "conversion part supplier as_of terms");
  label(o.unit, "unit");
  label(o.stock_unit, "stock_unit");
  Ratio.decimal(o.quantity, "quantity");
  if ("conversion" in o && o.conversion !== null) {
    const c = o.conversion;
    fields(c, "source target numerator denominator", "version", "conversion");
    for (const k of ["source", "target"]) label(c[k], "conversion." + k);
    if ("version" in c) label(c.version, "conversion.version");
    count(c.numerator, "conversion.numerator");
    count(c.denominator, "conversion.denominator");
  }
  if (o.operation === "adjust") {
    fields(o, "operation quantity unit stock_unit", "conversion");
    return;
  }
  check(o.operation === "order", "operation must be order or adjust");
  fields(o, "operation quantity unit stock_unit part supplier as_of terms", "conversion");
  label(o.part, "part");
  label(o.supplier, "supplier");
  day(o.as_of, "as_of");
  check(Array.isArray(o.terms) && o.terms.length <= 1000, "terms must contain 0..1000 rows");
  const ids = new Set<string>();
  for (const [idx, t] of o.terms.entries()) {
    validateTerm(t, "terms[" + idx + "]");
    const id = JSON.stringify([t.part, t.supplier, t.stock_unit, t.version]);
    check(!ids.has(id), "duplicate version in agreement scope");
    ids.add(id);
  }
}

/** JSON.parse loses duplicate keys and integer token spelling. Check both on the wire. */
export function decode(text: string): unknown {
  check(typeof text==="string", "expected JSON text");
  try { return parseWire(text); }
  catch (error) {
    if (error instanceof SyntaxError) throw new InputError("invalid JSON syntax");
    throw error;
  }
}

function parseWire(text: string): unknown {
  check(new TextEncoder().encode(text).length <= 1048576, "packet exceeds 1 MiB");
  const stack: Set<string>[] = [];
  const tokens = /"(?:[^"\\]|\\.)*"(?:\s*:)?|[{}]|-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/g;
  for (const [token] of text.matchAll(tokens)) {
    if (token === "{") stack.push(new Set());
    else if (token === "}") stack.pop();
    else if (token.endsWith(":")) {
      const key = JSON.parse(token.slice(0, -1));
      const keys = stack.at(-1);
      check(keys && !keys.has(key), "duplicate or invalid key " + key);
      keys.add(key);
    } else if (!token.startsWith('"') && /[.eE]/.test(token)) {
      throw new InputError("metadata numbers must use integer notation");
    } else if (!token.startsWith('"')) {
      const digits=token.startsWith("-")?token.slice(1):token;
      check(digits.length<=16 && BigInt(digits)<=9007199254740991n,"unsafe integer metadata");
    }
  }
  return JSON.parse(text);
}
