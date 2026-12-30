import { useEffect, useState } from "react";
import { Activity, Bell, ChartColumn, Plus } from "lucide-react";
import { api, liveSocket } from "./Connected.tsx";
import { DefinitionFields, definition, type Definition } from "./Processes.tsx";
import { Assessment, type Context } from "./Assessment.tsx";
import { money } from "./model.ts";

export const templates:Definition[]=[
  {process:"Hotel booking",objective:"Confirmed reservations",target:60,seconds:180,loss:6000,threshold:65},
  {process:"Invoice posting",objective:"Valid invoices posted",target:100,seconds:120,loss:2500,threshold:60},
  {process:"Supplier fulfilment",objective:"Purchase orders confirmed by vendors",target:80,seconds:240,loss:4000,threshold:70},
];
type Run = {id:string; process:string; state:string; started:string};
type Score = {context?:Context;ml?:{baseline?:number;comparable?:number;nearFaults?:number;medianSeconds?:number;completionRate?:number;version:string;probability:number;drivers:string[];inputs?:Record<string,number>};probability:number|null; faultProbability:number|null; matches:number;
  expected:number|null; reasons:string[]; advice:string[]};
type Checkpoint = {seq:number; elapsed:number; output:number; rejected:number;
  message:string; level:string; assessment:Score};
type Details = {id:string;seq:number;decisions:{seq:number;action:string;stamp:string}[]; spec:{process:string; objective:string; target:number; seconds:number;
  threshold:number; loss:number; demo:boolean; channel:string}; age:number; requested:string|null;
  state:string; delivery:string|null; events:Checkpoint[]; alert:string|null;
  history:{total:number; faults:number; misses:number; scored:number; brier:number|null}};
export const percent = (n:number|null|undefined) => n == null ? "Pending" : (100*n).toFixed(1)+"%";
const channels = ["Off","Email","Teams"];
const tabs = [["Early warnings", Activity],["Alerts", Bell],["History & accuracy", ChartColumn]] as const;

export function RunView({runs,initial:selected,onSelect,spec,children}:{children?:React.ReactNode;runs:Run[];initial:string;onSelect:(id:string)=>void;spec?:Definition}) {
  const [access,key] = useState("");
  const [data,show] = useState<Details>();
  const [error,warn] = useState("");
  const [offline,disconnected] = useState(false);
  const [busy,wait] = useState(false);
  const [tab,view] = useState(0);
  function switchRun(id:string, secret="") {
    key(secret); onSelect(id); show(undefined); warn(""); view(0);
  }
  useEffect(()=>{
    if(!selected){show(undefined);key("");return}
    let active=true,timer:number,ws:WebSocket,cursor:number|undefined;
    function connect(){
      ws=liveSocket({after:cursor},"runs/"+selected+"/live");
      ws.onmessage=e=>{
        if(!active)return;
        const packet=JSON.parse(e.data) as Details;
        cursor=packet.events.at(-1)?.seq??cursor??0;
        show(previous=>{
          const earlier=previous?.id===packet.id?previous.events:[];
          return {...packet,events:[...earlier,...packet.events].slice(-1000)};
        });
        disconnected(false);
      };
      ws.onclose=e=>{
        if(!active)return;
        disconnected(true);
        if(e.code===1008){
          void api("runs/"+selected).catch(e=>warn(e.message));
          return;
        }
        timer=window.setTimeout(connect,1000);
      };
    }
    connect();
    return ()=>{active=false;clearTimeout(timer);ws.close()};
  },[selected]);

  useEffect(()=>{
    if(!data?.spec.demo || data.seq!==(data.events.at(-1)?.seq??0) || data.state!=="Running" || offline)return;
    const timer=window.setTimeout(()=>{
      api("runs/"+selected+"/demo",{seq:(data.events.at(-1)?.seq??0)+1})
        .catch(e=>warn(e.message));
    },2200);
    return ()=>clearTimeout(timer);
  },[selected,data?.seq,data?.events.at(-1)?.seq,data?.state,offline,data?.spec.demo]);
  async function act(fn:()=>Promise<void>) {
    wait(true);warn("");
    try {await fn()} catch(e){warn((e as Error).message)}
    finally{wait(false)}
  }
  const last=data?.events.at(-1), score=last?.assessment, h=data?.history;
  const live=data?.state==="Running";
  const ml=data?.events.slice().reverse().find(e=>e.assessment.ml)?.assessment.ml;
  const stale=live && data.age>30;
  const decision=data?.decisions.find(d=>d.seq===last?.seq);
  return <section className="monitor">
    <div className="monitor-bar">
      {children}
      <select aria-label="Process run" value={selected} onChange={e=>switchRun(e.target.value)}>
        <option value="">Choose a run</option>
        {runs.map(r=><option key={r.id} value={r.id}>{r.process} · {r.id===data?.id?data.state:r.state} · {r.started.slice(0,19).replace("T"," ")} UTC</option>)}
      </select>
      <button onClick={()=>switchRun("")}><Plus size={15}/>New run</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {!selected && <form className="panel pad" onSubmit={e=>{
      e.preventDefault();
      const demo=(e.nativeEvent as SubmitEvent).submitter?.getAttribute("value")==="demo";
      const fields=definition(e.currentTarget);
      const channel=new FormData(e.currentTarget).get("channel");
      void act(async()=>{
        const r=await api<{id:string;key:string}>("runs",{...fields,demo,channel});
        switchRun(r.id,demo?"":r.key);
      });
    }}>
      <h2>Define success for this run</h2>
      <p>Use synthetic data only. Start a demo or send real-time checkpoints from a local Studio robot. A new name saves a process for this client.</p>
      <DefinitionFields spec={spec??templates[1]} locked={!!spec}>
        <label>Local alert channel<select name="channel">{channels.map(c=><option key={c}>{c}</option>)}</select></label>
      </DefinitionFields>
      <div className="monitor-bar">
        <button className="primary" disabled={busy} value="demo">Run accelerated demo</button>
        <button disabled={busy} value="studio">Connect UiPath</button>
      </div>
      <sub>Choose early warnings, alerts or history once the run starts. Demo time advances in 12 checkpoints while this run is open.</sub>
    </form>}
    {selected && offline && <p role="alert">Connection lost. Values may be outdated. Retrying…</p>}
    {selected && !data && !offline && <p role="status">Loading checkpoints…</p>}
    {data && <>
      <div className="panel pad">
        <div className="between"><h2>{data.spec.process}</h2><strong role="status">{data.spec.demo?"Demo":"Studio"} · {data.state}{stale?" · No recent signal":""}</strong></div>
        <p>{data.spec.objective} · {last?.output??0} / {data.spec.target} valid · {last?.elapsed??0} / {data.spec.seconds}s · {last?.rejected??0} rejected</p>
        <progress aria-label="Valid output" max={data.spec.target} value={last?.output??0}/>
        {access && live && <details open={!last}>
          <summary>Studio connection · keep the key private</summary>
          <p>Send synthetic checkpoints to this URL with the X-Run-Key header. Copy the key before leaving this page. See docs/monitor.md.</p>
          <code>{location.origin}/api/v1/runs/{selected}/events</code>
          <label>Run key<input readOnly type="password" value={access} onFocus={e=>e.target.select()}/></label>
          <button onClick={()=>void act(()=>navigator.clipboard.writeText(access))}>Copy key</button>
        </details>}
      </div>
      <div className="monitor-bar">{tabs.map(([name,Icon],i)=>
        <button key={name} aria-pressed={tab===i} onClick={()=>view(i)}><Icon size={16}/>{name}</button>)}</div>
      {tab===0 && <>
        <div className="monitor-metrics">
          <div>Deadline miss<strong>{percent(score?.probability)}</strong><sub>500 simulated paths after 3 samples</sub></div>
          <div>{live?"ML fault probability":"Last ML forecast"}<strong>{percent(ml?.probability)}</strong><sub>Next 4 checkpoints · {(ml?.comparable??0)>=5?"adjusted with process history":"synthetic model"}</sub></div>
          <div>Expected deadline loss<strong>{score?.expected==null?"Pending":money(score.expected)}</strong><sub>{money(data.spec.loss)} at stake</sub></div>
        </div>
        <div className="panel pad">
          <h2 role="status">{!live?"Last checkpoint · "+data.state:score?.reasons.join(" · ") || (last?"Monitoring progress":"Waiting for the first checkpoint")}</h2>
          <Assessment context={score?.context}/>
          {score?.advice.filter(a=>a!==score.context?.advice).map(a=><p key={a}>{a}</p>)}
          {ml?.comparable!=null && <p>Similar finished runs · {ml.comparable} · {ml.nearFaults} faulted within four checkpoints.
            {ml.comparable<5 ? " At least five matches are needed to adjust the estimate." :
              " Synthetic baseline "+percent(ml.baseline)+". Adjusted with this client’s matching history."}
            {ml.completionRate!=null && <sub>{percent(ml.completionRate)} eventually completed after a similar warning. Completion can still miss the target.</sub>}
            {ml.medianSeconds!=null && <sub>Among matching faults, the median time from this checkpoint to failure was {ml.medianSeconds}s. This is historical timing.</sub>}
          </p>}
          {ml && <p><strong>{ml.version}</strong> · {ml.drivers.length?"Main risk factors — "+ml.drivers.join(", "):"No strong positive risk factors"}</p>}
          <details>
            <summary>How is risk calculated?</summary>
            <p>The synthetic model estimates a fault in the next four checkpoints. The last four intervals use valid output and elapsed seconds against the target pace, rejected items, log level and retry, timeout or throttling messages.</p>
            {ml?.inputs && <div className="monitor-bar">{Object.entries(ml.inputs).map(([field,value])=>
              <span key={field}>{field} <strong>{value}</strong></span>)}</div>}
            <p>Values above are model inputs on a 0–1 scale. Deadline risk uses 500 simulations of recent output rates and the time left. Loss only affects the rupee estimate. A warning appears at {data.spec.threshold}% for either probability. Errors, retries and stalled output can also raise a warning.</p>
            <p>For five or more matching outcomes, the adjusted four-step estimate weights the synthetic baseline like five runs. Matches require this client, process, source, checkpoint, target, deadline, rules and similar warning context. Stopped jobs are excluded.</p>
            <p>Historical fault probability uses (faults + 1) / (matches + 2) after five comparable runs.</p>
          </details>
          {live && last && <p>Review checkpoint #{last.seq}. Continuing records a decision for this checkpoint only. A stop still requires independent verification.</p>}
          {data.requested && <p>Stop requested at {data.requested}. Verify the job independently in Orchestrator.</p>}
          {last && !decision && (data.state==="Faulted" || (live && !data.requested)) &&
            <button disabled={busy||offline} onClick={()=>void act(async()=>{
              await api("runs/"+selected+"/decisions",{seq:last.seq,action:live?"Continue":"Acknowledge fault"});
            })}>{live?"Approve continued monitoring":"Acknowledge fault"}</button>}
          {decision && <p role="status">Client decision · {decision.action} at checkpoint {decision.seq}</p>}
          {live && !data.requested && <button disabled={!last||busy||offline} onClick={()=>{
            if(last && window.confirm("Request a graceful stop at the next safe checkpoint?"))
              void act(async()=>{await api("runs/"+selected+"/stop",{seq:last.seq,confirm:true})});
          }}>Request graceful stop</button>}
        </div>
        {data.events.length>1 && <div className="panel pad">
          <h2>Output against target</h2>
          <p>Blue shows valid output. The dashed line shows the pace needed to meet the deadline.</p>
          <svg viewBox="0 0 640 120" width="100%" role="img" aria-label="Valid output over elapsed time relative to the target">
            {[10,60,110].map(y=><path key={y} d={`M10 ${y}H630`} stroke="#dce1e9"/>)}
            <path d="M10 110L630 10" stroke="#535e71" strokeDasharray="6 4" fill="none"/>
            <polyline fill="none" stroke="#0563c9" strokeWidth="3" points={data.events.map(e=>
              [10+620*Math.min(1,e.elapsed/data.spec.seconds),110-100*Math.min(1,e.output/data.spec.target)].join(",")).join(" ")}/>
          </svg>
          <div className="between"><sub>0s</sub><sub>{data.spec.seconds}s · {data.spec.target} valid</sub></div>
        </div>}
        <div className="panel pad"><h2>Recent logs and output</h2>
          <sub>Live push · Latest 50 on opening, up to 1,000 in this view. Reconnects resume from the last received sequence.</sub>
          {data.events.slice().reverse().map(e=><div className="checkpoint" key={e.seq}>
            <span>#{e.seq} · {e.elapsed}s</span><b>{e.level}</b><span>{e.message}</span>
            <span>{e.output} valid · {e.rejected} rejected</span><span>{percent(e.assessment.probability)} miss</span>
          </div>)}
        </div>
      </>}
      {tab===1 && <div className="panel pad">
        <h2>Alert delivery</h2>
        <p>New warning types queue a local draft. The optional sandbox worker delivers only to local test receivers.</p>
        <select aria-label="Alert channel" disabled={busy} value={data.spec.channel} onChange={e=>{
          const channel=e.target.value;
          void act(async()=>{await api("runs/"+selected+"/channel",{channel})});
        }}>{channels.map(c=><option key={c}>{c}</option>)}</select>
        {data.alert ? <><p>{data.alert}</p><p role="status">{data.delivery} · Local sandbox</p>
          {data.spec.channel==="Email" && <a href={"mailto:?subject=ResilienceIQ%20warning&body="+encodeURIComponent(data.alert)}>Open email draft</a>}
          {data.spec.channel==="Teams" && <button onClick={()=>void act(()=>navigator.clipboard.writeText(data.alert!))}>Copy for Teams</button>}
        </>:<p>No draft for this channel yet.</p>}
      </div>}
      {tab===2 && h && <div className="panel pad">
        <h2>Client decisions</h2>
        {data.decisions.map(d=><p key={d.seq}>#{d.seq} · {d.action} · {d.stamp}</p>)}
        {data.requested && <p>Stop requested · {data.requested}</p>}
        <h2>Comparable outcomes</h2>
        <p>Historical fault estimate by the end of the run · {percent(score?.faultProbability)} · {score?.matches??0} comparable checkpoints, minimum 5.</p>
        <p>{h.total} other finished runs · {h.faults} faults · {h.misses} deadline misses</p>
        <h2>Deadline Brier score · {h.brier==null?"Pending":h.brier.toFixed(3)}</h2>
        <p>First eligible forecast across {h.scored} runs. Lower is better, from 0 to 1. Stopped runs are excluded. Demo and Studio histories stay separate.</p>
        <p>The logistic regression model estimates faults over the next four checkpoints using recent log severity, retries, falling throughput, stalled output and rejections. Its training data is synthetic.</p>
        <p>Matched by process name, target and deadline. Fault estimates also match checkpoint, threshold and warning presence.</p>
      </div>}
    </>}
  </section>;
}
