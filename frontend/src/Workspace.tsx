import {useEffect,useState} from "react";
import {Activity,ArrowUpRight,RefreshCw} from "lucide-react";
import {api} from "./Connected.tsx";
import {Resilience} from "./Resilience.tsx";
import {CloudLogs} from "./CloudLogs.tsx";
import {ProcessEditor,type Profile} from "./Processes.tsx";

type Target={process:string;folder:number};
type Feed=Target & {checked:string;incomplete:boolean;entries:number;errors:number;successful:number;faults:number;pending:number};
type Item=Target & {id:string;version:string;reason:string;job:string;stamp:string;
  facts:Record<string,string|boolean|number>;decision?:string;decided?:string};
type Overview={graphRisk?:{count:number;minutes:number;loss:number};feeds:Feed[];items:Item[];pending:number};
type Settings={connected:boolean;organization?:string;tenant?:string;gemini?:boolean;collector?:Target};
const path="orchestrator/";
const stamp=(date:string)=>new Date(date).toLocaleString();
type Evidence={events:{stamp:string;level:string;status:string}[];decisions:{stamp:string;decision:string}[];
  state?:{outcome:string;checked:string}};
const labels:Record<string,string>={possibleCause:"Possible cause",errorsInScan:"Errors in scan",retry:"Retry status",missPercent:"Deadline miss (%)",
  threshold:"Threshold (%)",rate:"Initial fault rate (%)",partial:"Partial scan",source:"Source"};
const open=(r:Item)=>!r.decision||r.decision==="Investigating";

function Task({item:r,gemini,show,refresh,link}:{link?:(item:Item)=>void;item:Item;gemini:boolean;show:(t:Target)=>void;refresh:()=>void}){
  const [text,explain]=useState(""),[busy,wait]=useState(false),[error,warn]=useState("");
  const url=path+"actions/"+r.id;
  const [evidence,view]=useState<Evidence>();
  async function inspect(){
    wait(true);warn("");
    try{view(await api<Evidence>(url+"/evidence",{version:r.version}))}
    catch(e){warn((e as Error).message)}
    finally{wait(false)}
  }
  async function submit(decision?:string){
    wait(true);warn("");
    try{
      if(decision){
        await api(url+"/decision",{decision,version:r.version});
        refresh();
      }else{
        const reply=await api<{text:string;model:string}>(url+"/explain",{version:r.version});
        explain(reply.text);
      }
    }catch(e){warn((e as Error).message)}
    finally{wait(false)}
  }
  return <section className="panel review-evidence">
    <div className="between"><h3>{r.reason}</h3><strong>{r.decision??"Needs review"}</strong></div>
    <p>{r.process} · Folder {r.folder}{r.job && " · Job "+r.job} · {stamp(r.stamp)}</p>
    <dl>{Object.entries(r.facts).map(([k,v])=><div key={k}>
      <dt>{labels[k]??k}</dt><dd>{typeof v==="boolean"?v?"Yes":"No":v}</dd></div>)}</dl>
    {r.decided && <p>Client decision recorded {stamp(r.decided)}</p>}
    <div className="monitor-bar">
      <button onClick={()=>void inspect()} disabled={busy}>{evidence?"Refresh evidence":"View evidence"}</button>
      {link && <button onClick={()=>link(r)}>Investigate impact</button>}
      <button onClick={()=>show(r)}>Open log tracking <ArrowUpRight size={14}/></button>
      {open(r)&&<>
        {!r.decision && <button className="primary" disabled={busy} onClick={()=>void submit("Investigating")}>Investigate</button>}
        <button disabled={busy} onClick={()=>void submit("Continue monitoring")}>Continue monitoring</button>
        <button disabled={busy} onClick={()=>void submit("Acknowledged")}>Acknowledge</button>
      </>}
    </div>
    {evidence && <div>
      <p>{evidence.state?"Job check · "+evidence.state.outcome+" · "+stamp(evidence.state.checked):"No verified job state available."}</p>
      {evidence.events.length>0 && <div className="cloud-results" tabIndex={0} aria-label="Recent job entries">
        {evidence.events.map((e,i)=><div key={i}>{stamp(e.stamp)} · {e.level} · Retry status {e.status}</div>)}</div>}
      {evidence.decisions.map((d,i)=><p key={i}>{stamp(d.stamp)} · {d.decision}</p>)}
    </div>}
    {gemini && <details><summary>Gemini explanation</summary>
      <p>Send the review category and its measurements to Google. Log messages, job IDs, process names and connection details stay local.</p>
      <button disabled={busy} onClick={()=>void submit()}>Explain with Gemini</button>
      {text && <p role="status"><strong>AI suggestion · Verify against the logs</strong><br/>{text}</p>}
    </details>}
    {error && <p role="alert">{error}</p>}
  </section>
}

export function Operations({data,actions,gemini,refresh,go,show,link}:{link?:(item:Item)=>void;data:Overview;actions:boolean;gemini:boolean;
  refresh:()=>void;go:(n:number)=>void;show:(t:Target)=>void}){
  const [all,include]=useState(false),[query,find]=useState("");
  const rows=data.items.filter(r=>(all||open(r)) && [r.process,r.reason,r.job,String(r.folder)]
    .some(s=>s.toLowerCase().includes(query.trim().toLowerCase())));
  const sum=(k:"entries"|"errors"|"faults"|"successful")=>data.feeds.reduce((n,f)=>n+f[k],0);
  const risk=data.graphRisk;
  const propagation=risk && <section className="panel">
    <div className="between"><h2>Downstream exposure</h2><button onClick={()=>go(5)}>Inspect dependencies</button></div>
    <p>{risk.count} delayed steps · Longest delay {risk.minutes} min · Estimated loss {(risk.loss/100).toLocaleString("en-IN",{style:"currency",currency:"INR"})}</p>
  </section>;
  if(actions)return <>
    {propagation}
    <div className="panel">
      <div className="between"><h2>{data.pending} open reviews</h2>
        <button onClick={refresh}><RefreshCw size={14}/> Refresh</button></div>
      <p>Log errors, critical activity warnings, deadline risks and verified faults appear here. Decisions record your review only. They never change or resolve an Orchestrator job.</p>
      <div className="monitor-bar">
        <input aria-label="Search reviews" placeholder="Process, job or reason" value={query} onChange={e=>find(e.target.value)}/>
        <button aria-pressed={all} onClick={()=>include(!all)}>Include reviewed</button>
      </div>
      {data.items.length===500 && <p>Showing up to 500 items, open reviews first.</p>}
      {!gemini && <p>Add an optional Gemini key in Connection to request explanations.</p>}
    </div>
    {rows.map(r=><Task key={r.id+r.version} item={r} show={show} link={link} gemini={gemini} refresh={refresh}/>)}
    {!rows.length && <div className="panel"><p>No matching reviews in the collected logs.</p>
      <button onClick={()=>go(2)}>Open log tracking</button></div>}
  </>;
  if(!data.feeds.length)return <>{propagation}<section className="panel">
    <h2>Start monitoring a process</h2>
    <p>Select a folder and process in Log tracking, then fetch logs or start live tracking.</p>
    <button className="primary" onClick={()=>go(2)}>Open log tracking</button>
  </section></>;
  return <>
    {propagation}
    <div className="monitor-metrics">
      <div>Retained log entries<strong>{sum("entries")}</strong></div>
      <div>Error and fatal entries<strong>{sum("errors")}</strong></div>
      <div>Verified job faults<strong>{sum("faults")}</strong><sub>{sum("successful")} successful jobs</sub></div>
      <div>Open reviews<strong>{data.pending}</strong><button className="plain link" onClick={()=>go(1)}>Open Action center</button></div>
    </div>
    <section className="panel">
      <div className="between"><h2>Monitored processes</h2><button onClick={refresh}><RefreshCw size={14}/> Refresh</button></div>
      <p>Counts reflect retained observations from Orchestrator. A log error alone does not confirm a job fault.</p>
      {data.feeds.map(f=><div className="review-task" key={f.folder+"-"+f.process}>
        <div><strong>{f.process}</strong><sub>Folder {f.folder} · Last scan {stamp(f.checked)}</sub>
          {!!f.incomplete && <span role="alert">Partial scan</span>}</div>
        <div>{f.entries} entries · {f.errors} errors<sub>{f.faults} faulted · {f.successful} successful · {f.pending} awaiting outcome</sub></div>
        <button onClick={()=>show(f)}>View logs <ArrowUpRight size={14}/></button>
      </div>)}
      <button onClick={()=>go(2)}>Track another process</button>
    </section>
  </>
}

export function Monitor({page,navigate:go}:{page:number;navigate:(n:number)=>void}){
  const [linked,link]=useState<Item>();
  const [status,set]=useState<Settings>(),[data,update]=useState<Overview>(),[error,warn]=useState("");
  const [selected,select]=useState<Target>(),[profiles,list]=useState<Profile[]>([]),[name,choose]=useState("");
  const [revision,reload]=useState(0);
  const refresh=()=>reload(n=>n+1);
  function show(t:Target){select({process:t.process,folder:t.folder});go(2)}
  useEffect(()=>{
    let active=true,timer:number;
    async function load(){
      if(page===2||page===4)return;
      try{
        const s=await api<Settings>(path+"settings");
        if(!active)return;
        if(s.connected){
          if(page===3){
            const profiles=await api<Profile[]>("profiles");
            if(active)list(profiles);
          }else if(page!==5){
            const result=await api<Overview>(path+"overview");
            if(active)update(result);
          }
        }else{update(undefined);list([])}
        if(active){set(s);warn("")}
      }catch(e){if(active)warn((e as Error).message)}
      if(active && page!==3 && page!==5)timer=window.setTimeout(load,10000);
    }
    void load();
    return ()=>{active=false;clearTimeout(timer)};
  },[page,revision]);
  useEffect(()=>{if(page!==5)link(undefined);if(page===4){set(undefined);select(undefined);choose("");list([]);update(undefined)}},[page]);
  const profile=profiles.find(p=>p.process===name);
  return <section className="monitor">
    {page===4||page===2?<CloudLogs key={page} settings={page===4} initial={selected?.process??name}
      initialFolder={selected?.folder} navigate={go}/>:error?<p role="alert">{error} <button onClick={refresh}>Retry</button></p>
    :!status?<p role="status">Checking connection…</p>:!status.connected?<div className="panel">
      <h2><Activity size={18}/> Connect UiPath Orchestrator</h2>
      <p>Sign in to your organization and tenant to see process logs, job outcomes and actions for this client.</p>
      <button className="primary" onClick={()=>go(4)}>Connection settings</button>
    </div>:<>
      <div className="between">
        <strong>{status.organization} / {status.tenant}</strong>
        <span>{status.collector?"Collecting · "+status.collector.process:"No background collection"}</span>
      </div>
      {page===3?<>
        <select aria-label="Process" value={name} onChange={e=>choose(e.target.value)}>
          <option value="">New process profile</option>
          {profiles.map(p=><option key={p.id}>{p.process}</option>)}
        </select>
        <ProcessEditor key={name} spec={profile} profiles={profiles}
          update={(rows,next)=>{list(rows);choose(next)}} start={()=>{select(undefined);go(2)}}/>
      </>:page===5?<Resilience link={linked}/>:data && <Operations data={data} link={r=>{link(r);go(5)}} actions={page===1} gemini={!!status.gemini} refresh={refresh} go={go} show={show}/>}
    </>}
  </section>
}
