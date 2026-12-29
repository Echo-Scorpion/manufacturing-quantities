// Preload the fixtures and compare the entire output outside the timed loop.
import { readFileSync } from "node:fs";
import { deepStrictEqual } from "node:assert";
import { calculate, readDecision } from "../dist/index.js";
const { inputs, answers, repeats, samples }=JSON.parse(readFileSync(0,"utf8"));
const texts = answers.map(value=>JSON.stringify(value));
const timed = (input, fn) => {
  const start=performance.now();
  let results;
  for(let i=0;i<repeats;i++) results=input.map(fn);
  const ms=performance.now()-start;
  deepStrictEqual(results,answers);
  return ms*1000/(repeats*input.length);
};
const passes={typescript:[],typescript_read:[]};
for (let index=0;index<=samples;index++) {
  const runs=[
    ["typescript",inputs,calculate],
    ["typescript_read",texts,readDecision],
  ];
  if(index%2) runs.reverse();
  for (const [key,input,fn] of runs) {
    const us=timed(input,fn);
    if(index) passes[key].push(Number(us.toFixed(3)));
  }
}
console.log(JSON.stringify(passes));
