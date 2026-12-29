import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { calculate, preview } from "../ts/index.ts";

const read = path => JSON.parse(readFileSync(new URL("../" + path, import.meta.url), "utf8"));
const packet = name => read("examples/" + name + "/input.json");

for (const file of readdirSync(new URL("../expected/", import.meta.url)).filter(f => f.endsWith(".json"))) {
  test(file, () => {
    const input = packet(file.slice(0, -5));
    const original = structuredClone(input);
    assert.deepEqual(calculate(input), read("expected/" + file));
    assert.deepEqual(input, original);
  });
}

test("explanation separates physical and supplier excess", () => {
  const p = preview(packet("01-pairs-of-boxes"));
  assert.deepEqual(p.explanation.overage, {whole: "11", minimum: "0", multiple: "12"});
  assert.equal(p.explanation.previous_legal, "24");
});
