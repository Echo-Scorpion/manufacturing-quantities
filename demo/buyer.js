// Included in the offline demo with the compiled public API and local examples.
const {preview, plan, replayStock, InputError} = library;
const byId = id => document.getElementById(id);
const set = (id, text) => { byId(id).textContent = text; };
const buttons = [...document.querySelectorAll("[data-mode]")];
const events = [...document.querySelectorAll("[data-step]")];
const text = {
  order:["Why buy 48 pieces?", "See how demand and supplier terms change the smallest permitted purchase."],
  pool:["Can two requests share an order?", "Compare separate orders with an explicitly authorized purchase. The requests keep their identities."],
  stock:["How many pieces can we use?", "Replay a fixed 48-piece order. Held and returned pieces stay out of usable stock."],
  adjust:["How much stock moved?", "Inspect the exact signed movement and its rounded display without applying purchase terms."],
};
const base = fixtures["01"];
const movements={signed:fixtures["13"],third:fixtures["16"]};
let movement="signed";
const amounts={signed:movements.signed.quantity,third:movements.third.quantity};
const {lines:historyLines, events:ledger} = fixtures.receiving;
const changed = {...base, as_of:"2026-06-06", terms:[...base.terms,
  {...base.terms[0],effective:"2026-06-06",version:"A-10",per_pack:"10",multiple:1}]};
const terms = {
  original:[base,"12 pieces per box. Order in pairs from 1 January 2026."],
  changed:[changed,"10 pieces per box. Order singly from 6 June 2026."],
  minimum:[{...fixtures["20"],terms:[{...fixtures["20"].terms[0],version:"A-MIN5"}]},"12 per box. Minimum of five boxes, then round up to a pair."],
  split:[fixtures["22"],"Six pieces per half-box. The supplier permits half-box purchases."],
  tied:[fixtures["09"],"Two different agreements take effect on 1 January 2026."],
};
let mode="order", step=0, saved=null, grant=null, cleared=false;
let approvalSequence=0;
const element=(tag,parent,value,style)=>{
  const node=document.createElement(tag);
  if(value!==undefined) node.textContent=value;
  if(style) node.className=style;
  parent.append(node);
  return node;
};
const details=byId("details");
const note=(message,style)=>element("p",details,message,style);
function row(caption,value,code) {
  const item=element("div",details,undefined,"row");
  const left=element("span",item);
  if (code) element("i",left,undefined,"key "+code).setAttribute("aria-hidden","true");
  left.append(caption);
  element("strong",item,value);
}
function header(kind, main, total, evidence, alert=false) {
  set("kind",kind);
  set("headline",main);
  set("mobile-result",main+" · "+total);
  set("quantity-total",total);
  set("evidence",JSON.stringify(evidence,null,2));
  byId("status").parentNode.classList.toggle("alert",alert);
  byId("diagram").replaceChildren();
  details.replaceChildren();
}
function ratio(text) {
  const [n,d="1"]=text.split("/");
  return [BigInt(n),BigInt(d)];
}
// Only format terminating, exact values. Repeating values stay in n/d form.
function show(text) {
  const [n,d]=ratio(text);
  const v=n<0n?-n:n;
  let tail="", r=v%d;
  for(let i=0;r!==0n && i<60;i++){
    r*=10n;
    tail+=String(r/d);
    r%=d;
  }
  if(r!==0n) return text;
  return (n<0n?"-":"")+String(v/d)+(tail?"."+tail:"");
}
function boxes(total, size, color) {
  if(total===0) return;
  if(total>8) {
    note("The diagram is limited to eight boxes. The quantities below are exact.");
    return;
  }
  for(let i=0;i<total;i++){
    const card=element("div",byId("diagram"),undefined,"carton");
    const pieces=element("div",card,undefined,"pieces");
    pieces.style.setProperty("--columns",size===10?5:size===6?3:4);
    for(let j=1;j<=size;j++) element("i",pieces,undefined,"piece "+color(BigInt(i*size+j)));
    element("small",card,(size===6?"Half ":"Box ")+(i+1));
  }
}
function hold(result) {
  const help={
    negative_demand:"Purchase demand cannot be negative. Use an adjustment for signed movements.",
    ambiguous_terms:"Two latest agreements match. Confirm the applicable terms before planning a purchase.",
    missing_conversion:"A directed mapping from "+movements[movement].unit+" to "+
      movements[movement].stock_unit+" is missing. Choose a documented conversion to continue.",
    quantity_out_of_range:"The order is outside the shared count range. Check the unit, demand and agreement.",
  };
  header("Held for review","Review needed","No recommendation is available.",result,true);
  row("Finding",result.code);
  note(help[result.code] || "Check the supplied evidence before proceeding.","proof");
}
function comparison(view) {
  byId("comparison").hidden=!saved;
  if(!saved) return;
  const past=saved.result;
  const old=past.version+" · "+past.received+" pieces";
  if(!view||view.result.status!=="sized") {
    set("comparison","Saved "+old+". The current request has no valid preview.");
  } else if (JSON.stringify(saved)===JSON.stringify(view)) {
    set("comparison","Saved locally for comparison. "+old+". Change the agreement or demand to compare.");
  } else {
    set("comparison","Preview changed. Saved "+old+". Now "+view.result.version+" · "+view.result.received+
      " pieces. Review the changed evidence.");
  }
}
function request() {
  const [packet,description]=terms[byId("terms").value];
  set("terms-note",description);
  return {...packet,quantity:byId("quantity").value};
}
function sizing() {
  set("title","How many boxes are needed?");
  const view=preview(request());
  comparison(view);
  const {result:d,explanation:e}=view;
  byId("save").disabled=d.status!=="sized";
  if (d.status==="review") return hold(d);
  const size=Number(e.agreement.per_pack);
  const half=e.agreement.increments_per_container===2;
  const label=half?"half-box":"box";
  const name=label+(d.order_packs===1?"":"es");
  const min=BigInt(e.agreement.minimum_packs || 0);
  const whole=BigInt(d.whole_packs);
  const [n,den]=ratio(d.required);
  if(d.required!=="25"||byId("terms").value!=="original") set("title","How many "+(half?"half-boxes":"boxes")+" are needed?");
  else set("title",text.order[0]);
  header(d.order_packs===0?"No purchase needed":"Smallest permitted purchase",
    d.order_packs+" "+name,d.received+" pieces planned · "+show(d.overage)+" extra",view);
  boxes(d.order_packs,size,index=>{
    if(index*den<=n) return "covered";
    if((index-1n)*den<n) return "mixed";
    if(index<=whole*BigInt(size)) return "whole";
    if(index<=min*BigInt(size)) return "minimum";
    return "multiple";
  });
  row("Required",show(d.required)+" pieces","covered");
  row("Extra for whole "+label+"es",show(e.overage.whole),"whole");
  if (min) row("Extra for the minimum",show(e.overage.minimum),"minimum");
  row("Extra for the multiple",show(e.overage.multiple),"multiple");
  if(n%den) note("The two-tone dot marks a partly required piece. Its colours are symbolic. The numbers are exact.");
  if(!d.order_packs) note("Zero demand stays zero, even with a supplier minimum.","proof");
  else {
    let explanation="It takes "+whole+" whole "+(half?(whole===1n?"increment":"increments"):(whole===1n?"box":"boxes"))+" to cover demand. ";
    if(half) explanation+="In box units the order is "+show(e.containers)+". ";
    explanation+="The previous permitted purchase covers "+show(e.previous_legal)+" pieces.";
    note(explanation,"proof");
  }
}
function pair() {
  const {id,site,need_by,demand_revision,supply_revision}=historyLines[0];
  return ["a","b"].map(key=>({
    id:id+"-"+key.toUpperCase(),site,need_by,demand_revision,supply_revision,
    packet:{...base,quantity:byId(key).value}
  }));
}
function pooling() {
  const result=plan(pair(),grant);
  set("approve",grant?"Withdraw approval":"Simulate approval");
  set("permission",grant?"Demo approval "+grant.reference+" applies only to these two unchanged requests.":
    (cleared?"Approval cleared after an edit. ":"")+"Separate purchases are the default.");
  byId("approve").disabled=result.status==="review"&&!grant;
  if(result.status==="review") return hold(result);
  const sum=key=>result.groups.reduce((total,g)=>total+BigInt(g.result[key]),0n);
  const count=sum("order_packs");
  const purchases=result.groups.filter(g=>g.result.order_packs>0).length;
  header(grant?"Explicit demo approval":"No consolidation approval",
    purchases?count+" boxes":"No purchase needed",sum("received")+" pieces planned"+
      (purchases?" across "+purchases+(purchases===1?" purchase":" purchases"):""), result);
  for (const group of result.groups) {
    const d=group.result;
    row(grant?"Requests A + B":("Request "+group.lines[0].slice(-1)), show(d.required)+" requested");
    row("Order", d.order_packs?d.order_packs+" boxes · "+d.received+" pieces":"None");
    row("Excess",show(d.overage)+" pieces");
  }
  note(grant?"Approval applies before rounding. The ERP keeps responsibility for allocating pieces and releasing orders.":
       "Each request is rounded up independently. Matching supplier terms alone do not authorize consolidation.","proof");
}
function receiving() {
  events.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===step)));
  const group=plan(historyLines).groups[0];
  const balance=replayStock(group,ledger,ledger[step].at);
  header("Recorded agreement A-12",balance.usable+" usable",
    balance.received+" arrived · "+balance.net+" net pieces",balance);
  const first=balance.receipts[0];
  boxes(4,12,i=>{
    if(i<=BigInt(first.usable)) return "covered";
    if(i<=24n) return "whole";
    if(!balance.receipts[1]) return "open";
    return i-24n<=BigInt(balance.receipts[1].usable)?"covered":"multiple";
  });
  row("Usable",balance.usable+" pieces","covered");
  row("On hold",balance.held+" pieces","whole");
  row("Returned",balance.returned+" pieces","multiple");
  row("Still expected",balance.open_packs+" boxes","open");
  note(step===3?"The return applies to receipt R2 in lot LT2. Returning 12 reduces net stock and does not reopen the purchase.":
     "Only confirmed receipts count. Later changes to the supplier’s pack size cannot rewrite the original receipt.","proof");
}
function adjustment() {
  const choice=byId("conversion").value;
  const source=movements[movement];
  const packet={...source,quantity:byId("measurement").value};
  if(choice==="missing") packet.conversion=null;
  const view=preview(packet);
  const {result,explanation}=view;
  if (result.status==="review") return hold(result);
  header("Display only · Half to even",result.display+" "+packet.stock_unit,
    "Exact movement "+result.exact+" "+packet.stock_unit,view);
  row("Source",packet.quantity+" "+packet.unit);
  row("Authorized factor",explanation.factor);
  row("Exact stock movement",result.exact+" "+packet.stock_unit);
  note("Rounding applies only to the two-place display. No box or supplier multiple applies.","proof");
}
function draw(){
  byId(mode).querySelectorAll("input").forEach(input=>input.removeAttribute("aria-invalid"));
  try {
    ({order:sizing,pool:pooling,stock:receiving,adjust:adjustment})[mode]();
  } catch (err) {
    if (!(err instanceof InputError)) throw err;
    header("Input required",mode==="adjust"?"Check the quantity":"Check the demand",
      "Enter a decimal number without commas or exponents.",{error:err.message},true);
    note("Use up to 72 digits including at most 60 after the decimal point. Your edit is still in place. Correct it or reset this example.");
    if(mode==="order")byId("quantity").setAttribute("aria-invalid","true");
    if(mode==="adjust")byId("measurement").setAttribute("aria-invalid","true");
    if(mode==="pool")for (const input of byId("pool").querySelectorAll("input")) {
      try { preview({...base,quantity:input.value}); }
      catch (issue) {
        if (!(issue instanceof InputError)) throw issue;
        input.setAttribute("aria-invalid","true");
      }
    }
    if(mode==="order"){byId("save").disabled=true; comparison(null);}
    if(mode==="pool"){byId("approve").disabled=true; set("permission","Separate purchases only. Enter both quantities.");}
  }
}
function selectMode(name){
  mode=name;
  buttons.forEach(b=>{
    const on=b.dataset.mode===name;
    b.setAttribute("aria-pressed",String(on));
    byId(b.dataset.mode).hidden=!on;
  });
  set("title",text[mode][0]);
  set("lead",text[mode][1]);
  document.querySelector("details").open=false;
  draw();
}
function setQuantity(q){ byId("quantity").value=q; draw(); }
byId("quantity").oninput=draw;
byId("terms").onchange=draw;
byId("exact").onclick=()=>setQuantity("24");
byId("near").onclick=()=>setQuantity(fixtures["11"].quantity);
byId("save").onclick=()=>{ saved=preview(request());draw(); };
byId("approve").onclick=()=>{
  grant=grant?null:{reference:"C-"+String(++approvalSequence),by:"demo-buyer",scope:structuredClone(pair())};
  cleared=false;
  draw();
};
for(const id of ["a","b"])byId(id).oninput=()=>{
  if(grant)cleared=true;
  grant=null;
  draw();
};
function selectMovement(){
  const choice=byId("conversion").value;
  if(choice!=="missing")movement=choice;
  set("source-label","Quantity in "+movements[movement].unit);
  byId("measurement").value=amounts[movement];
}
byId("conversion").onchange=()=>{
  selectMovement();
  draw();
};
byId("measurement").oninput=()=>{
  amounts[movement]=byId("measurement").value;
  draw();
};
byId("reset").onclick=()=>{
  if(mode==="order"){byId("quantity").value="25";byId("terms").value="original";saved=null;}
  if(mode==="stock")step=0;
  if(mode==="pool"){byId("a").value=byId("b").value="12";grant=null;cleared=false;}
  if(mode==="adjust"){
    for(const key of Object.keys(movements))amounts[key]=movements[key].quantity;
    byId("conversion").value="signed";
    selectMovement();
  }
  selectMode(mode);
};
buttons.forEach(b=>b.onclick=()=>selectMode(b.dataset.mode));
events.forEach((b,i)=>b.onclick=()=>{step=i;draw();});
selectMode("order");
