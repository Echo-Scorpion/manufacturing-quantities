#!/usr/bin/env node
import { existsSync, readFileSync, lstatSync } from "node:fs";
import { join } from "node:path";

// A source checkout runs TypeScript directly. Packed consumers run the compiled ESM.
const src = new URL("./ts/index.ts", import.meta.url);
const { calculate, decode, preview } = await import(existsSync(src) ? src : "./dist/index.js");
function decision(directory,explain) {
  const path = join(directory, "input.json");
  const file = lstatSync(path);
  if (!file.isFile() || file.isSymbolicLink()) throw new Error("expected a regular input.json");
  if (file.size > 1048576) throw new Error("packet exceeds 1 MiB");
  const text = new TextDecoder("utf-8", {fatal: true}).decode(readFileSync(path));
  return (explain ? preview : calculate)(decode(text));
}
let current=0;
try {
  const args=process.argv.slice(2);
  const option=name=>{
    const index=args.indexOf(name);
    if(index!==-1)args.splice(index,1);
    return index!==-1;
  };
  const explain=option("--explain"), batch=option("--batch");
  if(!args.length || args.length>(batch?64:1) || args.some(path=>path.startsWith("--")))
    throw new Error("usage: quantity-check [--explain] [--batch] DIRECTORY [DIRECTORY ...]");
  const answers=args.map((path,index)=>{
    current=index+1;
    return JSON.stringify(decision(path,explain));
  });
  process.stdout.write(answers.join("\n")+"\n");
} catch (err) {
  console.error(current ? "quantity: packet "+current+":" : "quantity:",err.message);
  process.exitCode = 2;
}
