// Run from a new project with only the packed module installed.
import {calculate, preview, plan, replayStock, readDecision, type Order, type StockEvent, type Demand} from "manufacturing-quantities";
import data from "./receiving.json" with {type:"json"};

const lines = data.lines as Demand[];
const packet: Order = lines[0].packet;
const decision = preview(packet);
if (decision.result.status!=="sized" || decision.result.received!=="48")
  throw new Error("buyer preview failed");
const planned = plan(lines);
if (planned.status!=="planned" || planned.authorization!==null) throw new Error("plan");
const stock=replayStock(planned.groups[0],data.events as StockEvent[]);
if(stock.net!=="36" || stock.usable!=="36") throw new Error("wrong receipt balance");
const exact=calculate({...packet,quantity:"24.000000000000000001"});
if(exact.status!=="sized" || exact.order_packs!==4) throw new Error("boundary");
if(readDecision(JSON.stringify(exact)).status!=="sized") throw new Error("display reader");
console.log("Installed TypeScript consumer passed.");
