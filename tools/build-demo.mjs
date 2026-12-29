/** Emit one offline HTML file from the built ES modules and fictional cases. */
import { readFileSync, writeFileSync, mkdirSync, lstatSync } from "node:fs";
import { resolve } from "node:path";
import ts from "typescript";

const read = path=>readFileSync(path,"utf8");
const modules=["index","engine","planning","ratio","reader","stock","wire"].map(name=>{
  const js=read("dist/"+name+".js");
  const result=ts.transpileModule(js,{fileName:name+".js",compilerOptions:{
    target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS,allowJs:true,removeComments:true
  }});
  return JSON.stringify("./"+name+".js")+":(exports,require)=>{\n"+result.outputText+"\n}";
});
const fixtures={receiving:JSON.parse(read("demo/receiving.json"))};
for (const name of ["01-pairs-of-boxes","09-two-current-rules","11-just-over-a-pack","13-negative-tie",
                    "16-repeating-third","20-minimum","22-split-box","06-conversion-absent"]) {
  fixtures[name.substring(0,2)]=JSON.parse(read("examples/"+name+"/input.json"));
}
const program=[
  '"use strict";(()=>{', "const sources={", modules.join(",\n"), "};",
  "const cache = Object.create(null);",
  "function local(name){if(!cache[name]){cache[name]={};sources[name](cache[name],local);}return cache[name];}",
  'const library=local("./index.js");',
  "const fixtures="+JSON.stringify(fixtures)+";", read("demo/buyer.js"), "})();"
].join("\n");
const notices=["NOTICE","LICENSE"].map(read).join("\n")
  .replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const html=read("demo/buyer.html").replace("<!--NOTICES-->",()=>notices)
  .replace("/*STYLE*/",()=>read("demo/buyer.css"))
  .replace("/*PROGRAM*/",()=>program.replace(/<\/script/gi,"<\\/script"));
const dest=resolve("artifacts","buyer.html");
mkdirSync("artifacts",{recursive:true});
if (lstatSync("artifacts").isSymbolicLink() || lstatSync(dest,{throwIfNoEntry:false})?.isSymbolicLink())
  throw new Error("Refusing to follow a linked output path");
writeFileSync(dest,html,"utf8");
console.log("Built artifacts/buyer.html ("+Buffer.byteLength(html)+" bytes).");
