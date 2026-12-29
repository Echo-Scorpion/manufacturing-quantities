import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { readDecision, decode } from "../ts/index.ts";

test("wire decoder refuses unsafe metadata before JSON number narrowing",()=>{
  assert.equal(decode('{"quantity":"9007199254740993"}').quantity,"9007199254740993");
  for(const text of ['{"multiple":9007199254740993}','{"multiple":2.0}','{"n":1,"n":2}','{"bad":','[] []'])
    assert.throws(()=>decode(text));
});

const examples = new URL("../expected/",import.meta.url);
test("the display reader preserves every original decision",()=>{
  for (const file of readdirSync(examples).filter(p=>p.endsWith(".json"))) {
    const text=readFileSync(new URL(file,examples),"utf8");
    assert.deepEqual(readDecision(text),JSON.parse(text),file);
  }
});

test("display never repairs an ambiguous or contradictory answer",()=>{
  const value=JSON.parse(readFileSync(new URL("11-just-over-a-pack.json",examples)));
  for (const bad of [
    {...value,required:"24"}, {...value,required:24}, {...value,overage:"24"},
    {...value,overage:"-1"}, {...value,received:"96/2"}, {...value,order_packs:1},
    {...value,order_packs:0}, {...value,order_packs:2**53}, {...value,whole_packs:0},
    {...value,unknown:true}, {...value,received:"1".repeat(513)}, {...value,required:"0/1"},
    {status:"review",code:"unrecognized"}, {status:"review",code:"missing_terms",order_packs:2},
    {status:"adjusted",exact:"469/200",display:"2.35"}, {status:"adjusted",exact:"-1/1000",display:"-0.00"},
    {status:"adjusted",exact:"-0",display:"0.00"}, {status:"adjusted",exact:"0.3",display:"0.30"},
    {status:"adjusted",exact:"1/0",display:"0.00"}, {status:"posts",quantity:100}
  ]) assert.throws(()=>readDecision(JSON.stringify(bad)),JSON.stringify(bad));
  assert.throws(()=>readDecision('{"status":"review","code":"missing_terms","code":"missing_conversion"}'));
});
