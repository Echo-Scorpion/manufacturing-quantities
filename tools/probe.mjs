/** Exercise the built public entry point on the exact files read by Python. */
import { createReadStream } from "node:fs";
import { createInterface } from "node:readline";
import { once } from "node:events";
import { decode, plan, preview, readDecision, replayStock, cutDimension, InputError } from "../dist/index.js";

const stream = createInterface({
  input: createReadStream(process.argv[2], {encoding:"utf8"}), crlfDelay:Infinity
});

function check(line) {
  if (process.argv[3] === "--display") return readDecision(line);
  const row = decode(line);
  switch (row.kind) {
    case "plan": return plan(row.lines,row.grant);
    case "stock": return replayStock(row.group,row.events,row.cutoff);
    case "cut": return cutDimension(...row.args);
    case "invalid_plan":
    case "invalid":
      try {
        return row.kind === "invalid_plan" ? plan(row.lines,row.grant) : preview(decode(row.text));
      }
      catch (err) {
        if (err instanceof InputError) return {status:"invalid"};
        throw err;
      }
    default: return preview(row);
  }
}
for await (const line of stream) {
  const result = check(line);
  if (!process.stdout.write(JSON.stringify(result) + "\n")) await once(process.stdout, "drain");
}
