import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { plan, calculate, InputError } from "../ts/index.ts";
const line = id => ({
  id, site: "P1", need_by: "2026-06-12", demand_revision: "BOM-2", supply_revision: "ST-7",
  packet: {...JSON.parse(readFileSync(new URL("../examples/01-pairs-of-boxes/input.json",import.meta.url))), quantity:"12"}
});
const permission = lines => ({reference:"CON-2", by:"Buyer", scope:structuredClone(lines)});
test("malformed lines cannot hide behind a business hold", () => {
  const lines = [line("one"), line("two")];
  const grant = permission(lines);
  lines[1].packet.terms[0].multiple = 0;
  assert.throws(() => plan(lines, grant), InputError);
  lines[0].packet.quantity = "-1";
  assert.throws(() => plan(lines), InputError);
  lines[1].packet.terms[0].multiple = 2;
  assert.equal(plan(lines).code, "negative_demand");
  lines[0].packet.quantity = "12";
  lines[0].packet.terms = [];
  lines[0].coverage = false;
  assert.throws(() => plan(lines), InputError);
});
test("malformed authorization evidence is an input error", () => {
  const lines = [line("one"), line("two")];
  const grant = permission(lines);
  grant.scope[1].packet.terms[0].multiple = 0;
  assert.throws(() => plan(lines, grant), InputError);
  assert.throws(() => plan(lines, {...grant, scope: true}), InputError);
});
test("fractional physical pieces require review at the stock handoff",()=>{
  const sample=JSON.parse(readFileSync(new URL("../demo/fractional.json",import.meta.url)));
  assert.deepEqual(calculate(sample.line.packet),sample.arithmetic);
  assert.deepEqual(plan([sample.line]),sample.plan);
  sample.line.packet.terms[0].multiple=2;
  assert.equal(plan([sample.line]).groups[0].result.received,"2");
});
test("hold a consolidated result beyond the shared wire range", () => {
  const base = line("base");
  const lines = [];
  for(let prime=1009; prime<2500; prime++) {
    if (Array.from({length:49}, (_,i)=>i+2).some(d=>prime%d===0)) continue;
    const row = structuredClone(base);
    row.id=String(prime);
    row.packet.quantity="1";
    row.packet.unit="MM";
    row.packet.stock_unit=row.packet.terms[0].stock_unit="M";
    row.packet.conversion={source:"MM",target:"M",numerator:1,denominator:prime};
    lines.push(row);
  }
  assert.equal(plan(lines,permission(lines)).code,"quantity_out_of_range");
  assert.equal(plan(lines).groups.length,lines.length);
});
test("require separate authority for the exact list", () => {
  const lines = [line("one"),line("two")];
  const auth = permission(lines);
  assert.deepEqual(plan(lines).groups.map(g => g.result.received), ["24","24"]);
  assert.deepEqual(plan(lines,auth).groups.map(g => g.result.received), ["24"]);
  lines[1].packet.quantity="13";
  assert.equal(plan(lines,auth).code,"authorization_mismatch");
  lines[1].site = "P2";
  assert.equal(plan(lines,permission(lines)).code,"incompatible_demand");
  assert.throws(() => plan(lines,true));
  assert.throws(() => plan([lines[0],lines[0]]));
});
test("late is already sourced", () => {
  const d = line("one");
  d.coverage = {builds:"5",per_build:"4",yield:"0.8",on_time:"23",late:"2"};
  assert.equal(plan([d]).code,"coverage_mismatch");
  d.packet.quantity="0";
  assert.equal(plan([d]).groups[0].result.order_packs,0);
});
