import assert from "node:assert/strict";
import {setTimeout as pause} from "node:timers/promises";
const debug = process.env.SHRAMII_CHROMIUM_DEBUG;
const origin = process.env.SHRAMII_DEMO_ORIGIN;
const page = (await (await fetch(debug+"/json/list")).json()).find(t => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((resolve,reject) => {ws.onopen=resolve; ws.onerror=reject;});
let id=0;
const pending=new Map(), errors=[];
ws.onmessage=event=>{
  const response=JSON.parse(event.data);
  if(response.method==="Runtime.exceptionThrown") errors.push(response.params.exceptionDetails.text);
  if(pending.has(response.id)){
    const {resolve,reject}=pending.get(response.id);pending.delete(response.id);
    response.error ? reject(Error(response.error.message)) : resolve(response.result);
  }
};
function call(method,params={}){
  return new Promise((resolve,reject)=>{const key=++id;pending.set(key,{resolve,reject});ws.send(JSON.stringify({id:key,method,params}));});
}
async function js(expression){
  const result=await call("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});
  if(result.exceptionDetails) throw Error(result.result.description);
  return result.result.value;
}
async function until(expression){
  for(let i=0;i<100;i++){if(await js(expression).catch(()=>false))return;await pause(100);}
  throw Error("Timed out: "+expression);
}
const click=id=>js("document.getElementById("+JSON.stringify(id)+").click()");
const ready=()=>until("document.querySelector('#calendar-grid')?.getAttribute('aria-busy')==='false' && !document.querySelector('#send')?.disabled && !document.querySelector('#calendar-refresh')?.disabled");
const own=()=>js("Array.from(document.querySelectorAll('.calendar-visit[data-owned=true]')).map(e=>[e.dataset.status,e.querySelector('strong').innerText])");
async function message(text){
  await js("document.getElementById('message').value="+JSON.stringify(text));await click("send");await ready();
}
async function action(kind){
  await js("document.querySelector('[data-action="+kind+"]').click()");await ready();
}
try {
  await call("Page.enable");await call("Runtime.enable");
  await call("Page.navigate",{url:origin});
  await ready();
  assert.equal(await js("document.querySelectorAll('.calendar-visit').length"),10);
  assert.deepEqual(await own(),[]);
  await click("calendar-today");await ready();
  assert.match(await js("document.querySelector('#calendar-grid').innerText"),/No stored visits/);
  await click("calendar-tomorrow");await ready();
  const tomorrow=await js("document.querySelector('#calendar-date').value");
  await js("document.querySelector('#calendar-view').value='7';document.querySelector('#calendar-view').dispatchEvent(new Event('change'))");await ready();
  assert.equal(await js("document.querySelectorAll('.calendar-day').length"),7);
  await click("calendar-next");await ready();
  assert.notEqual(await js("document.querySelector('#calendar-date').value"),tomorrow);
  await click("calendar-prev");await ready();
  assert.equal(await js("document.querySelector('#calendar-date').value"),tomorrow);
  await js("document.querySelector('#calendar-tech').value='tech-1';document.querySelector('#calendar-tech').dispatchEvent(new Event('change'))");await ready();
  assert(await js("document.querySelectorAll('.calendar-visit').length<10"));
  await message("My refrigerator is not cooling near Durgapur Market. Tomorrow at 10 AM.");
  await action("confirm");
  assert.deepEqual(await own(),[["confirmed","10:00 IST"]]);
  await action("confirm");
  assert.deepEqual(await own(),[["confirmed","10:00 IST"]]);
  await action("reschedule");await message("Tomorrow at 11 AM.");
  assert.deepEqual(await own(),[["cancelled","10:00 IST"],["confirmed","11:00 IST"]]);
  await action("cancel");
  assert((await own()).every(row=>row[0]==="cancelled"));
  await call("Emulation.setDeviceMetricsOverride",{width:375,height:800,deviceScaleFactor:1,mobile:true});
  assert(await js("document.documentElement.scrollWidth<=window.innerWidth"));
  await click("reset");await ready();
  assert.deepEqual(await own(),[]);
  assert.equal(await js("document.querySelectorAll('.calendar-visit').length"),10);
  assert.deepEqual(errors,[]);
  console.log("Calendar Chromium: day/week, previous/next, today/tomorrow, technician, confirm, rejected confirm, reschedule, cancellation, mobile and reset passed.");
}finally{ws.close();}
