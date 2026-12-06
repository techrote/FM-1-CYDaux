/* Focused DOM-model regression for the actual native take controls. Not Chromium. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const html = fs.readFileSync(path.join(__dirname, "index.html"), "utf8");
const begin = html.indexOf("function updateTake(next){"), end = html.indexOf("function update(next){", begin);
assert(begin >= 0 && end > begin);
const nodes = Object.fromEntries(["takeRecord", "takeDiscard", "takeDownload", "takeReceipt", "takeStatus"].map(id => [id, {
  disabled: true, hidden: true, addEventListener(event, fn) { this[event] = fn; }, removeAttribute(name) { delete this[name]; }
}]));
let confirm = false, pending = [], errors = [];
const c = vm.createContext({document:{getElementById:id=>nodes[id]},window:{confirm:()=>confirm},
  queue:Promise.resolve(),takeState:null,takeBusy:false,showError:e=>errors.push(e),
  request:(path,body)=>new Promise(resolve=>pending.push({path,body,resolve}))});
vm.runInContext(html.slice(begin,end), c);
const idle={serial:1,active:false,occupied:false,frames:0,rate:0,canRecord:true,startToken:"first-slot",maxSeconds:60,reason:""};
const recording={...idle,serial:2,active:true,occupied:true,rate:24000,id:"abcd",canRecord:false,startToken:null};
const done={...recording,serial:3,active:false,frames:24000,reason:"Stopped"};
const turn=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
  c.updateTake(idle);assert.equal(nodes.takeRecord.disabled,false);assert.equal(nodes.takeDownload.hidden,true);
  nodes.takeRecord.click();await turn();assert.equal(pending[0].body.action,"start");assert.equal(pending[0].body.id,null);assert.equal(pending[0].body.startToken,"first-slot");assert.equal(nodes.takeRecord.disabled,true);
  pending.shift().resolve({take:recording});await c.queue;
  assert.equal(nodes.takeRecord.textContent,"Stop recording");assert.equal(nodes.takeDiscard.disabled,true);
  c.updateTake(idle);assert.equal(nodes.takeRecord.textContent,"Stop recording","stale poll cannot replace active state");
  nodes.takeRecord.click();await turn();assert.equal(pending[0].body.action,"stop");assert.equal(pending[0].body.id,"abcd");pending.shift().resolve({take:done});await c.queue;
  assert.equal(nodes.takeDownload.href,"/api/take.wav?id=abcd");assert.equal(nodes.takeReceipt.href,"/api/take.json?id=abcd");
  assert.equal(nodes.takeDownload.hidden,false);assert.equal(nodes.takeReceipt.hidden,false);assert.equal(nodes.takeRecord.disabled,true);
  c.updateTake(recording);assert.equal(nodes.takeDownload.hidden,false,"late recording poll cannot hide sealed take");
  nodes.takeDiscard.click();await turn();assert.equal(pending.length,0,"confirmation required before clearing captured data");
  confirm=true;nodes.takeDiscard.click();await turn();assert.equal(pending[0].body.action,"discard");assert.equal(pending[0].body.id,"abcd");pending.shift().resolve({take:{...idle,serial:4}});await c.queue;
  assert.equal(nodes.takeDownload.hidden,true);assert.equal(nodes.takeReceipt.hidden,true);assert.equal(nodes.takeDownload.href,undefined);
  assert.equal(nodes.takeRecord.disabled,false);assert.deepEqual(errors,[]);
  // A click is queued behind other UI work. A newer state can arrive while
  // the request is waiting, but must not retarget the confirmed action.
  c.updateTake({...done,serial:5});
  let unblock;
  c.queue=new Promise(resolve=>{unblock=resolve;});
  nodes.takeDiscard.click();
  c.updateTake({...done,serial:6,id:"replacement"});
  unblock();await turn();
  assert.equal(pending[0].body.id,"abcd","queued clear must retain confirmed take ID");
  pending.shift().resolve({take:{...done,serial:7,id:"replacement"}});await c.queue;
  assert.equal(nodes.takeDownload.href,"/api/take.wav?id=replacement");
  c.updateTake({...idle,serial:8,startToken:"old-context"});
  c.queue=new Promise(resolve=>{unblock=resolve;});
  nodes.takeRecord.click();
  c.updateTake({...idle,serial:9,startToken:"new-context"});
  unblock();await turn();
  assert.equal(pending[0].body.startToken,"old-context","queued Start retains the clicked context");
  pending.shift().resolve({take:{...idle,serial:10,startToken:"new-context"}});await c.queue;
  c.updateTake({...idle,serial:11,startToken:null});
  assert.equal(nodes.takeRecord.disabled,true);
  nodes.takeRecord.click();await turn();assert.equal(pending.length,0,"missing token must not start");
  console.log("Native take DOM-model: PASS (start, stop, stale poll, pinned downloads, clear confirmation)");
})().catch(e=>{console.error(e);process.exitCode=1;});
