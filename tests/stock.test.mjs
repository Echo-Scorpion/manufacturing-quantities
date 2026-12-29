import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { plan, cutDimension, replayStock } from "../ts/index.ts";

const fixture = () => JSON.parse(readFileSync(new URL("../demo/receiving.json",import.meta.url)));
test("physical stock does not use the planned receipt as its balance", () => {
  const {lines,events} = fixture();
  const group = plan(lines).groups[0];
  const first = replayStock(group, events, events[0].at);
  assert.deepEqual([first.received,first.usable,first.held,first.open_packs], ["24","18","6",2]);
  const end = replayStock(group,[...events,events[0]]);
  assert.deepEqual([end.received,end.net,end.returned,end.usable,end.held],["48","36","12","36","0"]);
  assert.throws(()=>replayStock(group,[...events,{...events[3],event_id:"X2",quantity:"13"}]));
  assert.throws(()=>replayStock(group,[...events,{...events[3],quantity:"1"}]));
});

test("weight cannot be inferred", () => {
  const {lines,events} = fixture();
  delete lines[0].coverage;
  lines[0].packet = JSON.parse(readFileSync(new URL("../examples/26-nominal-weight/input.json", import.meta.url)));
  const group=plan(lines).groups[0];
  assert.throws(()=>replayStock(group,[events[0]]));
  const observed={...events[0],held:"0",measured:{unit:"KG",quantity:"19.5"}};
  assert.equal(replayStock(group,[observed]).variance,"-1/2");
});
test("reject rounding at the geometry boundary", () => {
  assert.equal(cutDimension("999.0001","MM","MM").code,"unrepresentable_dimension");
  assert.equal(cutDimension("999","MM","MM").ticks,999000);
});
