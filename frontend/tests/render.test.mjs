import { build } from "esbuild";
import { test } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import assert from "node:assert/strict";
import fs from "node:fs";
test("Initial dashboard markup and standalone script", async () => {
  const result = await build({
    entryPoints: ["src/App.tsx"],
    platform: "node",
    format: "cjs",
    bundle: true,
    write: false,
    packages: "external",
  });
  const mod = { exports: {} };
  const { createRequire } = await import("node:module");
  new Function("module", "require", result.outputFiles[0].text)(
    mod,
    createRequire(import.meta.url),
  );
  const markup = renderToStaticMarkup(createElement(mod.exports.App));
  assert.match(markup,/Open your authenticated workspace/);
  assert.match(markup,/Double-click Start\.bat to start the local service/);
  assert.doesNotMatch(markup, /Process monitor|Continue with Google|Create new account/);
  const html = fs.readFileSync("../ResilienceIQ.html", "utf8");
  assert.match(html,/Ctrl \+ K opens search/);
  assert.doesNotMatch(html,/PO-4821|Meridian Works|Aster Circuits|Invoice posting|Hotel booking|riq-practice|Run accelerated demo|Synthetic sandbox|synthetic data|Guided practice|sandbox-logs/);
  assert.equal(html.split("</script>").length, 2);
  assert.doesNotMatch(html, /<script src|<link href/);
  new Function(
    html.slice(html.indexOf("<script>") + 8, html.lastIndexOf("</script>")),
  );
});

async function renderView(name, items, entry = "src/Views.tsx", props = {}) {
  const result = await build({
    entryPoints: [entry],
    platform: "node",
    format: "cjs",
    bundle: true,
    write: false,
    packages: "external",
  });
  const mod = { exports: {} };
  const { createRequire } = await import("node:module");
  new Function("module", "require", result.outputFiles[0].text)(
    mod,
    createRequire(import.meta.url),
  );
  return renderToStaticMarkup(
    createElement(mod.exports[name], { items, detail: () => {}, ...props }),
  );
}
import { start, incident } from "../src/model.ts";
test("Timeline shows promised and modelled dates for each order", async () => {
  const html = await renderView("Timeline", start());
  assert.match(
    html,
    /Fenwick Controls, due 19 Dec, without action 25 Dec, with recovery 19 Dec/,
  );
  assert.equal(html.match(/class="plain schedule"/g).length, 4);
});
test("Customer shares exclude orders inside their delivery buffer", async () => {
  const html = await renderView("Overview", [incident(0, 1), incident(1, 9)]);
  assert.doesNotMatch(html, /Fenwick Controls/);
  assert.match(html, /Ashby Robotics/);
  assert.match(html, /₹24,600/);
  assert.doesNotMatch(html, /NaN|Infinity/);
});
test("No at-risk orders yields an empty chart state", async () => {
  const html = await renderView("Overview", []);
  assert.match(html, /No client orders at risk/);
  assert.doesNotMatch(html, /NaN|Infinity/);
});
test("Guide starts at the email and explains the order without sign-in", async () => {
  const html = await renderView("Guide", [], "src/Guide.tsx");
  for (const label of ["PO-4821", "40 chips", "60 chips", "Analyse email", "Step 1 of 6", "No changes to your workspace"])
    assert.ok(html.includes(label), label);
});
test("Shared production calendar changes the suggested recovery", () => {
  const original = catalog[0];
  try {
    catalog[0] = { ...original, productionDays: "Mon Wed Fri" };
    const assessment = model(incident(0,7));
    assert.equal(assessment.options[1].day, 6);
    assert.equal(assessment.best.name, "Expedite + reschedule");
    assert.equal(assessment.best.total, 360);
  } finally {
    catalog[0] = original;
  }
});
import { catalog, model } from "../src/model.ts";

test("Shared schedule distinguishes planned starts, forecasts and receipts", async () => {
  const line = {
    resource: "Line 11",
    slots: [
      { po: "PO-9011", days: "Mon Wed Fri", phase: "Open", strategy: "Expedite + reschedule",
        selected: false, ready: 3, start: 4, delivery: 5, actual: null },
      { po: "PO-9012", days: "Tue Thu Sat", phase: "Resolved", strategy: "Expedite shipment",
        selected: true, ready: 3, start: 3, delivery: 5, actual: 6 },
      { po: "PO-9013", days: "Sun" },
    ],
  };
  const html = await renderView("ProductionLine", [], "tests/legacyViews.tsx", {
    line, selected: "PO-9011", open: () => {},
  });
  assert.match(html, /Line 11 · Shared production schedule/);
  assert.match(html, /PO-9011.*Recommended.*17 Dec.*18 Dec.*Wait 1 day.*19 Dec.*Forecast/);
  assert.match(html, /<button[^>]*>PO-9012<\/button>.*Selected.*20 Dec.*Confirmed/);
  assert.match(html, /PO-9013.*Awaiting a supplier notice/);
});

test("Repeated customers are identified by purchase order in the exposure chart", async () => {
  const first = incident(0, 7);
  const second = incident(1, 9);
  const assessment = model(second);
  second.assessment = { ...assessment, p: { ...assessment.p, customer: catalog[0].customer } };
  const html = await renderView("Overview", [first, second]);
  assert.match(html, /Exposure by order/);
  assert.match(html, /Fenwick Controls<sub>PO-4821/);
  assert.match(html, /Fenwick Controls<sub>PO-4822/);
});

test("Sign-in offers only local accounts",async()=>{
  const html=await renderView("SignIn",[],"src/Connected.tsx");
  assert.match(html,/Create new account/);
  assert.match(html, /name="password"[\s\S]*Sign in<\/button>/);
  assert.doesNotMatch(html, /google|oauth|login-divider/i);
  assert.doesNotMatch(html,/Demo client|guided example/);
  assert.match(html,/name="clientId"/);
  assert.match(html,/placeholder="Client ID"/);
  assert.doesNotMatch(html,/placeholder="user"|>Username/);
  assert.match(html,/>Client</);
  assert.match(html,/>Admin</);
  assert.doesNotMatch(html,/>Analyst<|>Approver</);
});
test("Process monitor, profile and log views are separate",async()=>{
  const html=await renderView("RunView",[],"src/Monitor.tsx",{runs:[],initial:""});
  for(const label of ["Invoice posting","Run accelerated demo","Connect UiPath","Deadline in seconds","Teams"])
    assert.ok(html.includes(label),label);
  assert.doesNotMatch(html,/Save connection/);
  const settings=await renderView("CloudLogs",[],"src/CloudLogs.tsx",{settings:true});
  assert.match(settings,/Organization name/);
  assert.match(settings,/Tenant name/);
  assert.match(settings,/Save connection/);
  assert.doesNotMatch(settings,/URL name|Start live tracking/);
  const logs=await renderView("CloudLogs",[],"src/CloudLogs.tsx");
  for(const label of ["Load processes","Folder ID","Process name","Add process","Start live tracking","Historical logs",
    "Initial fault rate alert","Fetch and analyze logs","Continuous"])
    assert.ok(logs.includes(label),label);
  assert.doesNotMatch(logs,/name="token"|type="checkbox" checked/);
  const editor=await renderView("ProcessEditor",[],"src/Processes.tsx",{profiles:[]});
  assert.match(editor,/Working instructions/);
  assert.match(editor,/Design document/);
  assert.doesNotMatch(settings,/Synthetic sandbox|DefaultTenant/);
  assert.match(settings,/Gemini API key/);
  assert.doesNotMatch(editor,/Invoice posting|Payment|value="100"|value="120"/);
  const profile=await renderView("Monitor",[],"src/Workspace.tsx",{page:0,navigate:()=>{}});
  assert.match(profile,/Checking connection/);
  assert.doesNotMatch(profile,/Run accelerated demo|PO-4821|Add client/);
});
test("Client review queue links each supplier decision",async()=>{
  const items=start().map((item,index)=>({...item,phase:["Awaiting approval","Verifying","Escalated","Open"][index],
    choice:"Expedite shipment",assessment:undefined}));
  const queue=await renderView("ClientInbox",items,"src/AdminInbox.tsx");
  assert.match(queue,/Review plan for PO-4821/);
  assert.match(queue,/Verify receipt for PO-4822/);
  assert.match(queue,/Review escalation for PO-4823/);
  assert.doesNotMatch(queue,/PO-4824/);
});

test("Process documents can be reviewed and cloud monitoring exposes background options",async()=>{
  const spec={process:"Hotel booking",objective:"Confirmed",target:60,seconds:180,loss:6000,threshold:70,id:3,
    documents:[{kind:"design",name:"plan.md",analysis:{fields:{seconds:240},rules:{critical:["Payment"]}}}]};
  const editor=await renderView("ProcessEditor",[],"src/Processes.tsx",{profiles:[spec],spec});
  assert.match(editor,/Review extracted settings/);
  assert.match(editor,/Maximum retries/);
  assert.match(editor,/value="180"/);
  assert.doesNotMatch(editor,/value="240"/);
  const logs=await renderView("CloudLogs",[],"src/CloudLogs.tsx");
  assert.match(logs,/Background · read only/);
  assert.match(logs,/checks job outcomes automatically/);
  assert.match(logs,/Local history/);
  const context={activity:"Payment",critical:true,status:"Exhausted",review:true,remaining:0,pending:4,contextErrors:3,contextSize:6};
  const alert=await renderView("Assessment",[],"src/Assessment.tsx",{context});
  assert.match(alert,/Retries exhausted/);
  assert.match(alert,/Critical step · Payment/);
  assert.match(alert,/Client review required/);
});

test("Log tracking shows the resolved agent name and the relevant time window",async()=>{
  const record={events:[],scores:[],actions:[],target:{folder:42,process:"Demo.agent.Item.Check"},
    logName:"Item Check",time:"2026-12-16T10:00:00Z",live:false};
  const render=()=>renderView("LogViewer",[],"src/CloudLogs.tsx",{record});
  const snapshot=await render();
  assert.match(snapshot,/Item Check · Folder 42/);
  assert.match(snapshot,/up to 30 days/);
  record.live=true;
  assert.match(await render(),/Historical logs for earlier runs/);
});

test("Client API keeps sandbox scores and raw exports out of the viewer",async()=>{
  const entry="src/CloudLogs.tsx";
  const settings=await renderView("CloudLogs",[],entry,{settings:true});
  assert.match(settings,/Client API · Read only/);
  const record={clientReadOnly:true,events:[],target:{folder:42,process:"Hotel"},scores:[],live:true,actions:[],
    time:"2026-12-16T10:00:00Z",threshold:75,validation:{minimum:20,verified:12,pending:2,faults:1,excluded:0,tested:0}};
  const empty=await renderView("LogViewer",[],entry,{record});
  assert.match(empty,/Reliability is unknown/);
  assert.match(empty,/No estimate/);
  assert.doesNotMatch(empty,/Export recording|trained on synthetic|NaN|undefined%/);
  record.scores=[{job:"test",probability:80,forecastThreshold:75,interval:[58.4,91.9],observed:"10:00",
    observedFaults:16,matches:20,errors:2,warnings:0,retries:1,samples:4,outcome:"Awaiting final state"}];
  Object.assign(record.validation,{tested:4,hits:1,falseAlarms:1,missed:1,brier:.34,baseline:.25});
  const html=await renderView("LogViewer",[],entry,{record});
  for(const phrase of ["16 faults in 20","58.4–91.9%","False alarms","Missed faults","have not beaten","80%"])
    assert.ok(html.includes(phrase),phrase);
});

test("Operations displays API observations, client decisions and empty states",async()=>{
  const props={data:{feeds:[],items:[],pending:0},actions:false,gemini:true};
  const render=()=>renderView("Operations",[],"src/Workspace.tsx",props);
  assert.match(await render(),/Start monitoring a process/);
  props.data.feeds=[{folder:3,process:"Bookings-C",entries:47,faults:2,successful:9,errors:6,pending:1,
    checked:"2026-12-16T15:00:00Z"}];
  const overview=await render();
  assert.match(overview,/Bookings-C/);
  assert.match(overview,/47 entries/);
  props.actions=true;
  assert.match(await render(),/No matching reviews/);
  props.data.items=[{id:"a",version:"b",process:"Bookings-C",folder:3,stamp:"2026-12-16T15:00:00Z",
    job:"masked",reason:"Job log error",facts:{errorsInScan:6}}];
  props.data.pending=1;
  const review=await render();
  assert.match(review,/Explain with Gemini/);
  assert.match(review,/Errors in scan/);
  assert.match(review,/Investigate/);
  assert.doesNotMatch(review,/Approve recovery|PO-4821|Run accelerated demo/);
});

test("Dependencies and recovery use supplied business observations and approved limits",async()=>{
  const entry="src/Resilience.tsx";
  const graph={nodes:[{key:"A",parents:[],process:"Check",rate:30,buffer:0,delay:60,cap:100,folder:1,observed:"2026-12-16T10:00:00Z"},
    {key:"B",parents:["A"],process:"Post"}],impact:[{minutes:60,loss:3000},{minutes:10,loss:1000}]};
  const view=await renderView("Dependencies",[],entry,{graph,selected:"A",pick:()=>{}});
  assert.match(view,/Business dependency graph/);
  assert.match(view,/marker-end/);
  assert.match(view,/₹40.00/);
  const c={id:"one",phase:"Requested",reference:"item",root:"A",audit:[],history:[],choice:"expedite",
    policy:{name:"limit",limit:100,tolerance:30,version:"v"},graphVersion:"g",
    options:[{code:"expedite",total:3000,cost:1000,loss:2000,eligible:true,impact:[],minutes:30,saving:1000}]};
  const html=await renderView("CaseView",[],entry,{c,data:{policies:[c.policy],revision:"g"}});
  assert.match(html,/Authorize selected strategy/);
  assert.doesNotMatch(html,/Dispatch to UiPath/);
});
