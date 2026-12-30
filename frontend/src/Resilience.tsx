import {useEffect,useState,type FormEvent} from "react";
import {ArrowRight,RefreshCw} from "lucide-react";
import {api} from "./Connected.tsx";

type Step={key:string;process:string;folder:number;parents:string[];delay:number;buffer:number;rate:number;cap:number;source:string;observed:string};
type Impact={key:string;minutes:number;loss:number;inherited:number};
type Plan={code:string;cost:number;minutesSaved:number};
type Policy={id:string;version:string;status:string;process:string;folder:number;limit:number;tolerance:number;name:string;queue:string;strategies:Plan[]};
type Option={code:string|null;cost:number;loss:number;total:number;saving:number;minutes:number;eligible:boolean;impact:Impact[]};
type Actual={worst:number;paidPaise:number;receipt:string};
type Case={id:string;version:string;phase:string;reference:string;process:string;root:string;graphVersion:string;choice?:string;
  policy:Policy;options:Option[];recommendation:string|null;workerState?:string;actual?:Actual;source:string;observed:string;
  audit:{time:string;event:string;actor:string;phase:string}[];evidence?:{reason:string;job:string};
  history:{choice:string;updated:string;actual:Actual}[]};
type Graph={nodes:Step[];impact:Impact[]};
type State=Graph & {revision:string;cases:Case[];policies:Policy[];gemini:boolean;verifier:boolean};
type Link={process:string;folder:number;id:string;reason:string};
type Run=(task:()=>Promise<void>)=>void;
const root="resilience";
const money=(paise:number)=>new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR"}).format(paise/100);
const time=(s:string)=>new Date(s).toLocaleString();
const value=(f:FormData,k:string)=>String(f.get(k)??"").trim();

export function Dependencies({graph,selected,pick}:{graph:Graph;selected:string;pick:(key:string)=>void}){
  const {nodes,impact}=graph;
  if(!nodes.length)return <p>No business steps yet. Import operating records to discover their dependencies.</p>;
  const positions=new Map<string,{x:number;y:number}>(),counts:number[]=[];
  let width=0,height=0;
  for(const n of nodes){
    const depth=Math.max(0,...n.parents.map(k=>1+(positions.get(k)?.x??0)/246));
    const x=depth*246,y=(counts[depth]??0)*100;
    counts[depth]=(counts[depth]??0)+1;
    positions.set(n.key,{x,y});width=Math.max(width,x+214);height=Math.max(height,y+88);
  }
  const step=nodes.find(n=>n.key===selected);
  return <>
    <div className="monitor-metrics">
      <div>Business steps<strong>{nodes.length}</strong></div>
      <div>Dependencies<strong>{nodes.reduce((v,n)=>v+n.parents.length,0)}</strong></div>
      <div>Steps at risk<strong>{impact.filter(r=>r.minutes>0).length}</strong></div>
      <div>Estimated exposure<strong>{money(impact.reduce((v,r)=>v+r.loss,0))}</strong></div>
    </div>
    <div className="dependency-map" tabIndex={0} aria-label="Business dependency graph">
      <svg width={width} height={height} aria-hidden="true"><defs><marker id="endArrow" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="#6b7d98"/></marker></defs>
        {nodes.map(n=>n.parents.map(parent=>{
          const a=positions.get(parent)!,b=positions.get(n.key)!;
          return <path key={parent+" "+n.key} d={"M"+(a.x+202)+" "+(a.y+41)+" C"+(a.x+229)+" "+(a.y+41)+" "+(b.x-22)+" "+(b.y+41)+" "+(b.x+3)+" "+(b.y+41)}
            fill="none" stroke="#6b7d98" strokeWidth="1.6" markerEnd="url(#endArrow)"/>;
        }))}
      </svg>
      {nodes.map((n,i)=><button key={n.key} aria-pressed={selected===n.key} onClick={()=>pick(n.key)}
        title={n.key+" · "+n.process} style={{left:positions.get(n.key)!.x+4,top:positions.get(n.key)!.y+3}}>
        <strong>{n.key}</strong><span>{n.process}</span>
        <span className={impact[i].minutes?"high-risk":""}>{impact[i].minutes} min · {money(impact[i].loss)}</span>
      </button>)}
    </div>
    {step && <p><b>{step.key} · {step.process}</b> · Folder {step.folder} · {step.source} · {time(step.observed)}<br/>
      {step.parents.length?"Depends on "+step.parents.join(", "):"No predecessors"} · Own delay {step.delay} min · Buffer {step.buffer} min · {money(step.rate*100)}/hour · Cap {money(step.cap*100)}</p>}
    <details><summary>How impact is calculated</summary>
      <p>Each step inherits the longest incoming delay after its buffer. The larger of its own delay and the inherited delay is charged at its hourly rate, up to its cap. Each step contributes once. Enter only incremental losses.</p>
    </details>
  </>
}

function Importer({data,run,refresh}:{data:State;run:Run;refresh:()=>Promise<void>}){
  const [kind,set]=useState("csv"),[preview,view]=useState<(Graph & {count:number;data:string})>();
  function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    const form=new FormData(e.currentTarget);
    run(async()=>{
      let input=value(form,"text");
      if(!["email","system"].includes(kind)){
        const file=form.get("file") as File;
        if(!file.size||file.size>500000)throw Error("Select a file up to 500 KB.");
        input=btoa(Array.from(new Uint8Array(await file.arrayBuffer()),b=>String.fromCharCode(b)).join(""));
      }
      const result=await api<Graph & {count:number}>(root+"/import",{kind,data:input,revision:data.revision});
      view({...result,data:input});
    });
  }
  return <section className="panel">
    <h2>Collect business signals</h2>
    <p>Upload a single sheet, paste a structured email or supply business system records. A matching key updates its existing step.</p>
    <details><summary>Required fields and matching rules</summary>
      <p>Use columns <code>key, process, folder, delay, buffer, rate, cap</code>. Use the exact Orchestrator process and numeric folder. Delay and buffer are in minutes. Hourly loss and cap are in whole INR.</p>
      <p>Optional columns <code>dependsOn, inputs, outputs</code> contain IDs separated by |. Each input links to the step producing that output. Use one labelled field per line for emails, with a colon between its name and value. JSON must be an array of records.</p>
      <p>Live worker logs can update delay using riqNode and riqDelayMinutes on the matching process and folder.</p>
    </details>
    <form onSubmit={submit} onChange={()=>view(undefined)}>
      <label>Source<select value={kind} onChange={e=>set(e.target.value)}>
        <option value="csv">CSV spreadsheet</option><option value="xlsx">Excel workbook</option><option value="eml">Email file</option>
        <option value="email">Email body</option><option value="system">Business system JSON</option><option value="json">JSON file</option>
      </select></label>
      {["email","system"].includes(kind)?<textarea aria-label="Source records" rows={6} name="text" required/>:
        <input key={kind} aria-label="Source file" type="file" name="file" accept={"."+kind} required/>}
      <button>Preview changes</button>
    </form>
    {preview && <div className="next-step">
      <p>{preview.count} source records · {preview.nodes.length} resulting steps</p>
      <div className="cloud-results" tabIndex={0}>{preview.nodes.map((n,i)=><p key={n.key}>{n.key} · {n.process} · {n.parents.join(", ")||"Root"} · {preview.impact[i].minutes} min · {money(preview.impact[i].loss)}</p>)}</div>
      <p>Saving changes invalidates unexecuted plans based on the previous graph.</p>
      <button className="primary" onClick={()=>run(async()=>{
        await api(root+"/import",{kind,data:preview.data,revision:data.revision,confirm:true});view(undefined);await refresh();
      })}>Save signals</button>
    </div>}
  </section>
}

function Rules({step,data,run,refresh}:{step:Step;data:State;run:Run;refresh:()=>Promise<void>}){
  const existing=data.policies.find(p=>p.folder===step.folder&&p.process===step.process);
  const [size,resize]=useState(existing?.strategies.length??2);
  return <section className="panel">
    <h2>Recovery policy · {step.process} · Folder {step.folder}</h2>
    {existing && <div className="next-step">
      <strong>{existing.name} · {existing.status}</strong>
      <p>Queue {existing.queue} · Spend limit {money(existing.limit*100)} · Maximum delay {existing.tolerance} min</p>
      {existing.strategies.map(s=><p key={s.code}>{s.code} · {money(s.cost*100)} · {s.minutesSaved} min saved</p>)}
      {existing.status==="Draft"&&<button className="primary" onClick={()=>run(async()=>{
        await api(root+"/policies/"+existing.id+"/approve",{version:existing.version});await refresh();
      })}>Approve policy</button>}
    </div>}
    <details open={!existing||undefined}><summary>{existing?"Replace with a new draft":"Define authorized recovery options"}</summary>
      <p>Use strategy codes supported by the worker and its actual UiPath queue. Replacing the policy suspends new dispatches until approval.</p>
      <form onSubmit={e=>{
        e.preventDefault();const f=new FormData(e.currentTarget);
        run(async()=>{await api(root+"/policies",{node:step.key,revision:data.revision,name:value(f,"name"),queue:value(f,"queue"),
          limit:Number(f.get("limit")),tolerance:Number(f.get("tolerance")),strategies:Array.from({length:size},(_,i)=>({
            code:value(f,"code"+i),cost:Number(f.get("cost"+i)),minutesSaved:Number(f.get("saved"+i))}))});await refresh()});
      }}>
        <div className="monitor-fields">
          <label>Policy name<input name="name" defaultValue={existing?.name} required/></label>
          <label>Queue name<input name="queue" defaultValue={existing?.queue} required/></label>
          <label>Spending limit (₹)<input name="limit" type="number" min="0" defaultValue={existing?.limit} required/></label>
          <label>Maximum delay (min)<input name="tolerance" type="number" min="0" defaultValue={existing?.tolerance} required/></label>
        </div>
        {Array.from({length:size},(_,i)=><div className="monitor-fields" key={i}>
          <label>Strategy {i+1}<input name={"code"+i} required defaultValue={existing?.strategies[i]?.code}/></label>
          <label>Cost (₹)<input name={"cost"+i} type="number" min="0" required defaultValue={existing?.strategies[i]?.cost}/></label>
          <label>Minutes saved<input name={"saved"+i} type="number" min="1" required defaultValue={existing?.strategies[i]?.minutesSaved}/></label>
        </div>)}
        <div className="monitor-bar">
          <button type="button" disabled={size>=8} onClick={()=>resize(size+1)}>Add strategy</button>
          <button type="button" disabled={size<=2} onClick={()=>resize(size-1)}>Remove last</button>
          <button className="primary">Save policy draft</button>
        </div>
      </form>
    </details>
  </section>
}

export function CaseView({c,data,run,refresh}:{c:Case;data:State;run:Run;refresh:()=>Promise<void>}){
  const [insight,ai]=useState("");
  const base=root+"/cases/"+c.id+"/";
  const selected=c.options.find(o=>o.code===c.choice);
  const editable=["Investigated","Rejected"].includes(c.phase);
  const approved=c.phase==="Approved";
  const stale=c.graphVersion!==data.revision||!data.policies.some(p=>p.version===c.policy.version);
  function decide(action:string,choice?:string){
    run(async()=>{await api(base+"decision",{version:c.version,action,choice});await refresh()});
  }
  return <section className="panel">
    <div className="between"><h2>{c.reference} · {c.root}</h2><strong>{c.phase}</strong></div>
    <p>{c.process} · {c.source} · {time(c.observed)} · Policy {c.policy.name} · Limit {money(c.policy.limit*100)} · Delay limit {c.policy.tolerance} min</p>
    {c.evidence && <p>Linked review · {c.evidence.reason} · {c.evidence.job}</p>}
    {stale && (editable||approved||c.phase==="Requested")&&<p role="alert">The graph or policy changed. Cancel this case and investigate the latest inputs.</p>}
    <div className="case-scroll" tabIndex={0}><table><thead><tr>
      <th>Strategy</th><th>Worst delay</th><th>Cost</th><th>Remaining loss</th><th>Total</th><th>Net saving</th><th>Policy</th>
    </tr></thead><tbody>{c.options.map(o=><tr key={o.code??""}>
      <td>{o.code?(c.options.indexOf(o)+". "+o.code):"No intervention"}{o.code && o.code===c.recommendation && <sub>Lowest eligible total</sub>}</td>
      <td>{o.minutes} min</td><td>{money(o.cost)}</td><td>{money(o.loss)}</td><td>{money(o.total)}</td><td>{money(o.saving)}</td>
      <td>{!o.code?"Baseline":!o.eligible?"Outside limits or no improvement":editable?
        <button disabled={stale} onClick={()=>decide("request",o.code!)}>Request {o.code}</button>:c.choice===o.code?"Selected":"Eligible"}</td>
    </tr>)}</tbody></table></div>
    <details><summary>Downstream impact by strategy</summary>
      {c.options.map(o=><div key={o.code??""}><h3>{o.code??"No intervention"}</h3>
        {o.impact.map(n=><p key={n.key}>{n.key} · {n.minutes} min · {money(n.loss)}</p>)}</div>)}
    </details>
    <details><summary>Verified resolutions for this process ({c.history.length})</summary>
      {c.history.map((h,i)=><p key={i}>{time(h.updated)} · {h.choice} · {money(h.actual.paidPaise)} · {h.actual.worst} min</p>)}
    </details>
    {data.gemini && <details><summary>AI investigation</summary>
      <p>Send scenario measurements, policy limits, normalized exception facts and verified performance to Gemini. The agent checks impact and history. Option 0 is the baseline. Compare suggestions with the evidence.</p>
      <button onClick={()=>run(async()=>ai((await api<{text:string}>(base+"investigation",{version:c.version})).text))}>Investigate with Gemini</button>
      {insight&&<p>{insight}</p>}
    </details>}
    {selected && <p>Selected · {selected.code} · {money(selected.cost)} · Queue {c.policy.queue} · Folder {c.policy.folder}</p>}
    <div className="monitor-bar">
      {c.phase==="Requested"&&<><button className="primary" disabled={stale} onClick={()=>decide("approve")}>Authorize selected strategy</button>
        <button onClick={()=>decide("reject")}>Reject</button></>}
      {(editable||approved||c.phase==="Requested")&&<button onClick={()=>decide("cancel")}>Cancel case</button>}
    </div>
    {(approved||c.phase==="Executing")&&<>
      {!data.verifier&&<p role="alert">Configure the independent business receipt secret before dispatch.</p>}
      <form onSubmit={e=>{
        e.preventDefault();const form=e.currentTarget;
        if(approved&&!window.confirm("Dispatch "+c.choice+" for "+c.reference+" to the live UiPath queue "+c.policy.queue+"?"))return;
        const token=value(new FormData(form),"token");form.reset();
        run(async()=>{try{await api(base+(approved?"execute":"check"),{version:c.version,token})}finally{await refresh()}});
      }}>
        <label>One-request queue token<input type="password" name="token" autoComplete="new-password" required/></label>
        <button className="primary" disabled={approved&&(stale||!data.verifier)}>{approved?"Dispatch to UiPath":"Check original transaction"}</button>
      </form>
    </>}
    {c.workerState&&<p>Worker · {c.workerState} · Case ID {c.id}</p>}
    {c.phase==="Verifying"&&<p role="status">Waiting for an independent signed business receipt covering all affected steps.</p>}
    {c.actual&&<p>Business receipt {c.actual.receipt} · Paid {money(c.actual.paidPaise)} · Worst observed delay {c.actual.worst} min</p>}
    <details><summary>Audit trail</summary>{c.audit.map((a,i)=><p key={i}>{time(a.time)} · {a.actor} · {a.event} · {a.phase}</p>)}</details>
  </section>
}

export function Resilience({link}:{link?:Link}){
  const [data,set]=useState<State>(),[tab,open]=useState(0),[selected,pick]=useState(""),[item,select]=useState("");
  const [error,warn]=useState(""),[busy,wait]=useState(false);
  async function refresh(){set(await api<State>(root))}
  function run(task:()=>Promise<void>){
    wait(true);warn("");void task().catch(e=>warn(e.message)).finally(()=>wait(false));
  }
  useEffect(()=>{run(refresh)},[]);
  const step=data?.nodes.find(n=>n.key===selected)??data?.nodes.find(n=>n.process===link?.process&&n.folder===link.folder)??data?.nodes[0];
  const policy=data?.policies.find(p=>p.process===step?.process&&p.folder===step?.folder);
  const c=data?.cases.find(r=>r.id===item)??data?.cases[0];
  const match=link&&step&&link.process===step.process&&link.folder===step.folder;
  return <fieldset className="monitor resilience" disabled={busy}>
    <div className="monitor-bar">
      {["Signals & graph","Policy & investigation","Cases & history"].map((s,i)=><button key={i} aria-pressed={i===tab} onClick={()=>open(i)}>{s}</button>)}
      <button onClick={()=>run(refresh)}><RefreshCw size={14}/> Refresh</button>
    </div>
    {busy&&<p role="status">Updating…</p>}{error&&<p role="alert">{error}</p>}
    {data&&<>
      {link&&<p>From Action center · {link.process} · {link.reason} {match?"":" · Select or import the corresponding process and folder to link it."}</p>}
      {tab!==2&&step&&<label>Business step<select value={step.key} onChange={e=>pick(e.target.value)}>
        {data.nodes.map(n=><option key={n.key} value={n.key}>{n.key} · {n.process} · Folder {n.folder}</option>)}</select></label>}
      {tab===0&&<>
        <section className="panel">
          <div className="between"><h2>Dependency graph</h2>{step&&<button onClick={()=>open(1)}>Review selected step <ArrowRight size={14}/></button>}</div>
          <Dependencies graph={data} selected={step?.key??""} pick={pick}/>
        </section>
        <Importer key={data.revision} data={data} run={run} refresh={refresh}/>
      </>}
      {tab===1&&(step?<>
        <Rules key={step.key+policy?.version} data={data} step={step} run={run} refresh={refresh}/>
        {policy?.status==="Approved"&&<section className="panel"><h2>Investigate {step.key}</h2>
          <form onSubmit={e=>{
            e.preventDefault();const reference=value(new FormData(e.currentTarget),"reference");
            run(async()=>{const result=await api<Case>(root+"/investigate",{node:step.key,revision:data.revision,reference,reviewId:match?link?.id:null});
              select(result.id);await refresh();open(2)});
          }}>
            <label>Unique business reference<input name="reference" required maxLength={80}/></label>
            <button className="primary">Compare recovery options</button>
          </form>
        </section>}
      </>:<p>Import your business steps first.</p>)}
      {tab===2&&(c?<>
        <label>Recent cases<select value={c.id} onChange={e=>select(e.target.value)}>
          {data.cases.map(r=><option value={r.id} key={r.id}>{r.reference} · {r.process} · {r.phase}</option>)}</select></label>
        <CaseView key={c.id} c={c} data={data} run={run} refresh={refresh}/>
      </>:<p>Investigate an affected step under an approved policy to compare recovery strategies.</p>)}
    </>}
  </fieldset>
}
