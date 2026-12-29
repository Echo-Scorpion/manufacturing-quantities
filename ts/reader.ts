/** Validate the authority's response for display. Never reconstruct commercial policy. */
import { Ratio, check, InputError } from "./ratio.ts";
import { count, decode, fields, label } from "./wire.ts";
import type { Result } from "./engine.ts";

export const reviewCodes = [
  "negative_demand", "unknown_unit", "dimension_mismatch", "missing_conversion",
  "missing_terms", "ambiguous_terms", "quantity_out_of_range",
] as const;

function exact(text: unknown, signed = false): Ratio {
  check(typeof text === "string" && text.length <= 1026 &&
    /^-?[0-9]{1,512}(?:\/[0-9]{1,512})?$/.test(text), "invalid exact value");
  const [num, den = "1"] = text.split("/");
  const value = new Ratio(BigInt(num),BigInt(den));
  check(String(value) === text && (signed || value.n >= 0n), "noncanonical exact value");
  return value;
}

/** Read the original v1 JSON string so duplicate keys cannot be discarded silently. */
export function readDecision(text: string): Result {
  const data = decode(text);
  fields(data,"status","version required whole_packs order_packs received overage exact display code","decision");
  switch (data.status) {
    case "review": {
      fields(data,"status code");
      const code=reviewCodes.find(c => c === data.code);
      check(code, "unsupported review");
      return {status:"review",code};
    }
    case "adjusted": {
      fields(data,"status exact display");
      const q = exact(data.exact,true);
      const display = q.display();
      check(data.display === display, "inconsistent adjustment display");
      return {status:"adjusted",exact:String(q),display};
    }
    case "sized": {
      fields(data,"status version required whole_packs order_packs received overage");
      label(data.version,"version");
      count(data.whole_packs,"whole_packs",0);
      count(data.order_packs,"order_packs",0);
      const required=exact(data.required), received=exact(data.received), overage=exact(data.overage);
      check(String(received.minus(required))===data.overage,"unreconciled overage");
      const zero=required.n===0n;
      check(data.order_packs>=data.whole_packs && zero===(data.whole_packs===0) &&
        zero===(data.order_packs===0) && zero===(received.n===0n), "inconsistent pack count");
      return {status:"sized",version:data.version,whole_packs:data.whole_packs,
        order_packs:data.order_packs,required:String(required),received:String(received),overage:String(overage)};
    }
    default: throw new InputError("unrecognized decision status");
  }
}
