import { useEffect, useRef, useState } from "react";
import { Activity, Minus, Plus, Settings, Square } from "lucide-react";
const currency=new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR",maximumFractionDigits:2});
const money=(amount:number)=>currency.format(amount);
import { Assessment, type Context } from "./Assessment.tsx";
import { api, liveSocket } from "./Connected.tsx";

type Target = {folder:number;process:string};
type Collector=Target & {threshold:number;continuous:boolean;background:boolean;learn:boolean;time?:string};
type Validation={minimum:number;verified:number;faults:number;pending:number;excluded:number;tested:number;hits:number;falseAlarms:number;missed:number;brier:number|null;baseline:number|null};
type Check={job:string;observed:string;outcome:string;estimate:number;threshold:number;matches:number};
type Archive={checks?:Check[];validation?:Validation;events:Entry[];total:number;outcomes:{state:string;total:number}[]};
type Profile = {clientReadOnly?:boolean;folderRead?:boolean;connected:boolean;otherCollector?:boolean;collector?:Collector;organization?:string;tenant?:string;targets:(Target & {logName?:string})[]};
type Directory = {processes:{key:string;name:string;logName:string}[];more:boolean};
type Entry = {id:string;time:string;level:string;message:string;job:string;activity?:string;exceptionType?:string;transaction?:string;retry?:number;pending?:number};
type Impact={output:number;target:number;elapsed:number;seconds:number;miss:number;expected:number;threshold:number};
type Score = {observed?:string;forecastThreshold?:number;interval?:number[];version?:string;outcome?:string;checked?:string;impact?:Impact|null;context?:Context;matches?:number;historical?:number|null;observedFaults?:number;job:string;probability:number|null;samples:number;warnings:number;retries:number;errors:number;latest:string};
type Action = {job:string;probability:number;time:string;status:string};
type Batch = {logName?:string;clientReadOnly?:boolean;validation?:Validation;reviews?:{job:string;context:Context}[];limited?:boolean;rules?:boolean;learning?:string;warning?:string;trimmed?:boolean;events:Entry[];more:boolean;scores:Score[];time:string;model:string};
type Recording = Batch & {target:Target;live:boolean;trimmed:boolean;threshold:number;actions:Action[]};
const empty:Profile={connected:false,targets:[]};
const root="orchestrator/";

function Reliability({stats:v}:{stats:Validation}){
  return <div>
    <h3>Prediction reliability</h3>
    <p>{v.verified} verified outcomes · {v.faults} faults · {v.pending} awaiting a result · {v.excluded} excluded</p>
    <p>Each forecast uses the fault rate in at least {v.minimum} comparable jobs that had already finished when UiPath first confirmed this job was running. Only one prediction per job is tested.</p>
    {v.tested>0 ? <>
      <div className="monitor-metrics">
        <div>Forecasts checked<strong>{v.tested}</strong></div>
        <div>Faults flagged<strong>{v.hits}</strong></div>
        <div>False alarms<strong>{v.falseAlarms}</strong></div>
        <div>Missed faults<strong>{v.missed}</strong></div>
      </div>
      <p>Prediction error (Brier score) <strong>{v.brier}</strong> · Using the overall process fault rate <strong>{v.baseline}</strong>. Lower is better.</p>
      <p>{v.brier!>=v.baseline!?"The forecasts have not beaten the overall process rate on these jobs.":"The forecasts had less error than the overall process rate on these jobs."} Small samples and missed short jobs can distort the result. Use these figures for review only.</p>
    </> : <p>No forecasts checked yet. Reliability is unknown.</p>}
    <details><summary>What counts as a correct warning?</summary>
      <p>A warning counts when the initial estimate meets the threshold saved for that job. If UiPath later reports Faulted, the warning caught a fault. If it reports Successful, the warning was a false alarm. A fault below the threshold is a miss.</p>
      <p>The error comparison uses the same jobs and only earlier outcomes. Jobs without forecasts, stopped jobs and jobs first seen after completion are excluded from the comparison. A successful job can still have business errors.</p>
    </details>
  </div>
}

export function LogViewer({record}:{record:Recording}){
  const [search,find]=useState("");
  const [issues,filter]=useState(false);
  const {events,scores,threshold,target}=record;
  const errors=events.filter(e=>/error|fatal|critical/i.test(e.level));
  const warnings=events.filter(e=>/warn/i.test(e.level));
  const visible=events.filter(e=>(!issues || errors.includes(e) || warnings.includes(e)) &&
    [e.message,e.job,e.level,e.activity??"",e.transaction??"",e.exceptionType??""].some(s=>s.toLowerCase().includes(search.toLowerCase())));
  const peak=scores[0]?.probability;
  const high=(s:Score)=>s.probability!=null && s.probability>=(s.forecastThreshold??threshold);
  return <div className="cloud-view">
    <div className="between">
      <h2>{record.logName??target.process} · Folder {target.folder}</h2>
    </div>
    <p>{record.live?"Live recording":"Historical snapshot"} · Last update {new Date(record.time).toLocaleTimeString()} · {new Set(events.map(e=>e.job).filter(Boolean)).size} jobs</p>
    <div className="monitor-metrics">
      <div>Entries<strong>{events.length}</strong></div>
      <div>Warnings<strong>{warnings.length}</strong></div>
      <div>Errors &amp; fatal events<strong>{errors.length}</strong></div>
      <div>Highest initial fault rate<strong className={scores[0] && high(scores[0])?"high-risk":""}>{peak==null?"No estimate":peak+"%"}</strong></div>
    </div>
    {record.warning && <p role="alert">{record.warning}</p>}
    {record.limited && <p role="alert">Catch-up reached the 24-hour limit. Older entries may be missing.</p>}
    {record.learning && <p role="status">{record.learning}</p>}
    {record.live && <p>{record.rules?"Using the saved process rules.":"No matching rules. Save a profile with the exact process name to add critical steps and retry limits."}</p>}
    <>
      <p>UiPath API · Read only · {record.live?"Job outcome forecast":"Historical evidence only. Predictions start while jobs are running."}</p>
      {record.validation && <Reliability stats={record.validation}/>}
      <details><summary>How are jobs matched?</summary>
        <p>We group logs by job and compare activity, process version when available, rules, error type, retry signals and warnings within the same client, tenant, folder and process. Live checks need at least two new logs within two minutes and Jobs read access.</p>
        <p>The estimate stays fixed at the first running check. Current log counts and rule warnings can change. The 95% interval describes uncertainty in the historical rate. It cannot guarantee an individual outcome.</p>
      </details>
    </>
    {record.reviews?.map(r=><div key={r.job}><strong>Job {r.job} · Awaiting a second entry for a forecast</strong><Assessment context={r.context}/></div>)}
    {scores.some(high) && <p role="alert">Review jobs flagged at their initial threshold.</p>}
    {scores.some(s=>s.impact && s.impact.miss*100>=s.impact.threshold) && <p role="alert">Deadline at risk. Review business progress by job.</p>}
    {scores.some(s=>s.context?.review) && <p role="alert">Review flagged jobs below. Process rules can flag an issue even below the probability threshold.</p>}
    {record.actions.map(a=><p key={a.job} role="status"><strong>{a.status}</strong> · {a.job} · {a.probability}% · {a.time}</p>)}
    {scores.length>0 && <details open={scores.some(s=>s.context?.review)||undefined}>
      <summary>Risk by job ({scores.length})</summary>
      {scores.map(s=><div key={s.job}><div className="monitor-bar">
        <button onClick={()=>{find(s.job);filter(false)}}>{s.job}</button>
        <strong className={high(s)?"high-risk":""}>{s.probability==null?"No estimate":s.probability+"%"}</strong>
        <span>{s.errors} errors · {s.warnings} warnings · {s.retries} retry or timeout matches in {s.samples} entries · {s.latest}</span>
      </div>
      {record.live && !s.outcome && <p>Awaiting a verified running job. Check the job key and Jobs read access.</p>}
      {s.observed && <p>At {s.observed} · {s.observedFaults} faults in {s.matches} comparable jobs
        {s.interval && " · 95% interval "+s.interval[0]+"–"+s.interval[1]+"% · Alert threshold "+s.forecastThreshold+"%"}
        {record.validation && s.matches!<record.validation.minimum && " · Insufficient history for this job."}</p>}
      {s.outcome && <p>Orchestrator · {s.outcome} · Last check {s.checked}</p>}
      <Assessment context={s.context}/>
      {s.impact && <p>{s.impact.output} / {s.impact.target} valid · {s.impact.elapsed} / {s.impact.seconds}s ·
        <strong className={s.impact.miss*100>=s.impact.threshold?"high-risk":""}> Deadline miss {(100*s.impact.miss).toFixed(1)}%</strong> · Expected deadline loss {money(s.impact.expected)}</p>}
      </div>)}
    </details>}
    {record.more && <p role="alert">An incomplete query or interruption occurred. Some entries may be missing. </p>}
    {record.trimmed && <p>The viewer retains at most 1,000 entries.</p>}
    {!events.length ? <p role="status">{record.live
      ?"No recent logs. Use Historical logs for earlier runs."
      :"No matching logs in this snapshot. Check the folder, process name and time range. You can search up to 30 days."}</p> : <>
      <div className="monitor-bar">
        <input aria-label="Search logs" placeholder="Message, activity, exception or ID" value={search} onChange={e=>find(e.target.value)}/>
        <button aria-pressed={issues} onClick={()=>filter(!issues)}>Warnings and errors only</button>
        <span>{visible.length} matching</span>
      </div>
      <div className="cloud-results" tabIndex={0} aria-label="Process log entries">
        {visible.map(e=><div key={e.id}><b>{e.level}</b> · {e.time} {e.job && " · Job "+e.job}<p>{e.message}</p>
          <sub>{[e.activity,e.exceptionType,e.transaction&&"Transaction "+e.transaction,e.retry!=null&&"Retry "+e.retry,e.pending!=null&&e.pending+" pending"].filter(Boolean).join(" · ")}</sub></div>)}
      </div>
    </>}
  </div>
}

export function CloudLogs({settings=false,navigate,initial="",initialFolder}:{initialFolder?:number;settings?:boolean;navigate:(page:number)=>void;initial?:string}){
  const [profile,setProfile]=useState<Profile>(empty);
  const editing=settings;
  const [folderRead,allowFolder]=useState(false);
  const [folder,setFolder]=useState("");
  const [process,select]=useState(initial);
  const [directory,list]=useState<Directory>();
  const [record,show]=useState<Recording>();
  const [error,warn]=useState("");
  const [busy,wait]=useState(true);
  const [state,status]=useState<"Offline"|"Connecting"|"Live"|"Paused">("Offline");
  const [mode,cadence]=useState("background");
  const [archive,history]=useState<Archive>();
  const [background,collect]=useState(false);
  const socket=useRef<WebSocket|null>(null);
  const active=state==="Connecting" || state==="Live";
  const connected=profile.connected;
  const target={process:process.trim(),folder:Number(folder)};
  const saved=profile.targets.findIndex(t=>t.folder===target.folder && t.process===target.process);
  const logName=directory?.processes.find(p=>p.key===target.process)?.logName??profile.targets[saved]?.logName;
  const agentName=logName!==target.process?logName:undefined;
  useEffect(()=>{
    let mounted=true;
    api<Profile>(root+"settings").then(p=>{
      if(mounted){
        setProfile(p);allowFolder(!!p.folderRead);
        const requested=initialFolder?{folder:initialFolder,process:initial}:undefined;
        const match=requested??p.collector??(initial?p.targets.find(t=>t.process===initial):p.targets[0]);
        changeTarget(match);
        if(!match)select(initial);
        if(p.collector && !editing && match?.process===p.collector.process && match.folder===p.collector.folder){
          cadence("background");
          start(p.collector.threshold,false,true,p.collector.learn,{folder:p.collector.folder,process:p.collector.process});
        }
      }
    }).catch(e=>{if(mounted)warn(e.message)}).finally(()=>{if(mounted)wait(false)});
    return ()=>{mounted=false;socket.current?.close();socket.current=null};
  },[]);
  async function perform(fn:()=>Promise<void>){
    wait(true);warn("");
    try{await fn()}catch(err){warn((err as Error).message)}
    finally{wait(false)}
  }
  function changeTarget(next?:Target){
    setFolder(next?String(next.folder):"");select(next?.process??"");
    list(undefined);warn("");show(undefined);history(undefined);
  }
  function pause(){
    socket.current?.close();socket.current=null;status("Paused");
  }
  async function stop(){
    pause();
    if(background||profile.collector||profile.otherCollector){
      await perform(async()=>{
        setProfile(await api<Profile>(root+"collector",undefined,"DELETE"));
        collect(false);
      });
    }
  }
  function start(threshold:number,continuous:boolean,keep:boolean,learn:boolean,source=target){
    warn("");show(undefined);history(undefined);status("Connecting");collect(keep);
    const ws=liveSocket({...source,threshold,continuous,background:keep,learn,autoStop:false});
    socket.current=ws;
    ws.onmessage=e=>{
      if(socket.current!==ws)return;
      const packet=JSON.parse(e.data) as Batch & {error?:string;action?:Action};
      if(packet.error){
        warn(packet.error);pause();
        if(keep)void api<Profile>(root+"settings").then(p=>{setProfile(p);collect(!!p.collector)}).catch(()=>collect(false));
        return
      }
      status("Live");
      const action=packet.action;
      if(action){show(old=>old && {...old,actions:[action,...old.actions].slice(0,100)});return}
      show(old=>{
        const unique=new Map([...packet.events,...(old?.events??[])].map(e=>[e.id,e]));
        const events=Array.from(unique.values()).sort((a,b)=>Date.parse(b.time)-Date.parse(a.time));
        return {...packet,events:events.slice(0,1000),trimmed:!!packet.trimmed||!!old?.trimmed||events.length>1000,
          actions:old?.actions??[],more:packet.more||!!old?.more,threshold,target:source,live:true};
      });
    };
    ws.onclose=()=>{
      if(socket.current===ws){pause();warn(keep?"Viewer disconnected. Reopen Log tracking to reconnect to background collection.":"Live feed disconnected. Restart tracking to resume.")}
    };
  }

  return <section className="panel cloud-logs">
    <div className="between">
      <h2><Activity size={18}/> UiPath Orchestrator</h2>
      <button disabled={active||busy} onClick={()=>navigate(editing?2:4)}>
        <Settings size={15}/>{editing?"Open log tracking":"Connection settings"}</button>
    </div>
    <p>{connected?profile.organization+" / "+profile.tenant+" · Client API · Read only":"Open Connection settings to start reading Orchestrator logs."}</p>
    {profile.otherCollector && <div className="monitor-bar">
      <strong>Another session is collecting logs for this client.</strong>
      <button disabled={busy} onClick={()=>void stop()}>Stop background collection</button>
    </div>}
    {!editing && <div className="next-step">
      Cloud entries may arrive late. Local history keeps event times, levels, retry status and masked job references. Raw messages stay in memory. Forecasts use only verified outcomes for this process.
    </div>}
    {editing && <form className="cloud-settings" autoComplete="off" onSubmit={e=>{
      e.preventDefault();
      const form=e.currentTarget;
      const data=Object.fromEntries(new FormData(form));
      void perform(async()=>{
        const p=await api<Profile>(root+"settings",{organization:data.organization,tenant:data.tenant,
          token:String(data.token).trim().replace(/^Bearer\s+/i,""),geminiKey:String(data.geminiKey||"").trim()||null,
          folderRead:data.folderRead==="on"});
        form.reset();setProfile(p);changeTarget(p.targets[0]);if(!p.targets.length)select(initial);status("Offline");
      });
    }}>
      <h2><Settings size={15}/> Client API · Read only</h2>
      <fieldset disabled={busy||active}>
        <div className="monitor-fields">
          <label>Organization name<input name="organization" defaultValue={profile.organization} pattern="[A-Za-z0-9_\-]+" maxLength={120} required/></label>
          <label>Tenant name<input name="tenant" defaultValue={profile.tenant} pattern="[A-Za-z0-9_\-]+" maxLength={120} required/></label>
          <label>Bearer token / API key<input type="password" name="token" maxLength={16384} autoComplete="new-password" required/></label>
          <label>Gemini API key (optional)<input type="password" name="geminiKey" maxLength={512} autoComplete="new-password"/></label>
        </div>
        <p>Gemini is used only when you request an explanation in Action center. Both keys remain in session memory.</p>
        <p>Use your UiPath personal access token. It stays in server memory until disconnect, sign-out or session expiry. The first query checks access.</p>
        <>
          <p>Use a read-only token for RobotLogs and Jobs. Process discovery also needs Releases access. No job controls or raw log exports. The local database stores masked events, job keys, outcomes and forecast statistics.</p>
          <label className="cloud-confirm"><input type="checkbox" name="folderRead" checked={folderRead} onChange={e=>allowFolder(e.target.checked)}/>Read folder-wide logs and filter locally. Enable only if process filters are unsupported and you have permission to read every process in the selected folder.</label>
        </>
        <label className="cloud-confirm"><input type="checkbox" required/>I am authorized to read client logs and keep local job outcome records.</label>
        <div className="monitor-bar">
          <button className="primary">{connected?"Replace connection":"Save connection"}</button>
          {connected && <button type="button" onClick={()=>void perform(async()=>{
            setProfile(await api<Profile>(root+"settings",undefined,"DELETE"));
            show(undefined);changeTarget();allowFolder(false);status("Offline");
          })}>Disconnect</button>}
        </div>
      </fieldset>
    </form>}
    {!editing && <form hidden={!connected} onSubmit={e=>{
      e.preventDefault();
      const data=Object.fromEntries(new FormData(e.currentTarget));
      const action=(e.nativeEvent as SubmitEvent).submitter?.getAttribute("value");
      if(!target.process){warn("Enter the exact process name.");return}
      const threshold=Number(data.threshold);
      if(action==="live"){start(threshold,mode==="continuous",mode==="background",true);return}
      if(action==="archive"){
        void perform(async()=>{history(await api<Archive>(root+"archive",target));show(undefined)});
        return;
      }
      history(undefined);
      void perform(async()=>{
        if(action==="history"){
          const result=await api<Batch>(root+"logs",{...target,hours:Number(data.hours),limit:Number(data.limit)});
          status("Offline");
          show({...result,target,threshold,live:false,actions:[],trimmed:false});
        }else{
          if(!action)return;
          if(saved!==-1 && !window.confirm("Remove "+target.process+" from saved processes?"))return;
          setProfile(await api<Profile>(root+"targets/"+(saved===-1?"add":"remove"),target));
        }
      });
    }}>
      <fieldset disabled={busy||active||!connected||editing}>
        <div className="monitor-bar">
          <select aria-label="Saved processes" value={saved} onChange={e=>changeTarget(profile.targets[Number(e.target.value)])}>
            <option value={-1}>New process</option>
            {profile.targets.map((t,i)=><option key={i} value={i}>{t.process} · Folder {t.folder}</option>)}
          </select>
          <button type="submit" value="save">{saved===-1?<Plus size={15}/>:<Minus size={15}/>}{saved===-1?"Add process":"Remove saved process"}</button>
        </div>
        <div className="monitor-fields">
          <label>Folder ID<input name="folder" placeholder="Folder ID" type="number" required min="1" max={Number.MAX_SAFE_INTEGER}
            value={folder} onChange={e=>{setFolder(e.target.value);list(undefined);show(undefined);history(undefined)}}/></label>
          <label>{agentName?"Package key":"Process name"}<input name="process" required placeholder="Exact ProcessName" maxLength={256}
            value={process} onChange={e=>{select(e.target.value);show(undefined);history(undefined)}}/></label>
          <label>Initial fault rate alert (%)<input name="threshold" type="number" min="60" max="100" required key={profile.collector?.threshold??75} defaultValue={profile.collector?.threshold??75}/></label>
        </div>
        <div className="monitor-bar">
          <button type="button" disabled={!Number.isSafeInteger(target.folder)||target.folder<=0}
            onClick={()=>void perform(async()=>{
              list(await api<Directory>(root+"processes",{folder:target.folder}));
              show(undefined);history(undefined);
            })}>Load processes</button>
          {directory && <select aria-label="Folder processes" value={process} onChange={e=>{select(e.target.value);show(undefined);history(undefined)}}>
            <option value="">Choose a deployed package</option>
            {directory.processes.map(p=><option key={p.key} value={p.key}>{p.name} · {p.key}</option>)}
          </select>}
        </div>
        {agentName && <p role="status">RobotLogs process name · <strong>{agentName}</strong></p>}
        {directory?.more && <p>Discovery reached 1,000 releases. Enter missing packages by name.</p>}
        {directory && !directory.processes.length && <p>No packages found. Check the folder or enter a process name.</p>}
        <p>Read-only tracking checks job outcomes automatically. A forecast needs 20 comparable finished jobs. Log warnings are available immediately.</p>
        <div className="monitor-bar">
          <label>Cloud refresh
            <select name="cadence" value={mode} onChange={e=>{cadence(e.target.value)}}>
              <option value="background">Background · read only</option>
              <option value="continuous">Continuous · next request immediately</option>
              <option value="paced">Paced · up to once per second</option>
            </select>
          </label>
          <button className="primary" disabled={profile.otherCollector||!!profile.collector} value="live"><Activity size={15}/>Start live tracking</button>
          <span>{mode==="background"?"Continues after leaving this view until stopped, disconnected, signed out or the session ends.":"Keep this view open. Continuous requests may reach tenant limits."}</span>
        </div>
        <details>
          <summary>Historical logs</summary>
          <div className="monitor-bar">
            <label>Time range<select name="hours" defaultValue="24">
              <option value="1">Last hour</option><option value="24">Last 24 hours</option>
              <option value="168">Last 7 days</option><option value="720">Last 30 days</option>
            </select></label>
            <label>Latest entries<select name="limit" defaultValue="100">{[50,100,500].map(n=><option key={n}>{n}</option>)}</select></label>
            <button value="archive">Local history</button>
            <button value="history">Fetch and analyze logs</button>
          </div>
        </details>
      </fieldset>
    </form>}
    {active && <div className="monitor-bar">
      {background && <button disabled={busy} onClick={()=>void perform(async()=>{
        history(await api<Archive>(root+"archive",target));
      })}>Local history</button>}
      <strong role="status">{state} · {background?"Background collection · read only":"Read only"}</strong>
      <button disabled={busy} onClick={()=>void stop()}><Square size={14}/>Stop tracking</button>
    </div>}
    {!active && (background||profile.collector) && <div className="monitor-bar">
      <span>Background collection · {profile.collector?.process??target.process}</span>
      <button disabled={busy} onClick={()=>void stop()}>Stop background collection</button>
    </div>}
    {state==="Paused" && !background && <p role="status">Viewer paused.</p>}
    {archive && <div className="cloud-view">
      <h2>Local history · {archive.total} retained events</h2>
      <button className="plain link" onClick={()=>history(undefined)}>Close history</button>
      <p>Latest {archive.events.length} entries. Job references are masked. Raw messages are excluded.</p>
      {archive.validation && <Reliability stats={archive.validation}/>}
      {archive.checks && archive.checks.length>0 && <details>
        <summary>Recent predictions compared with final job states</summary>
        <div className="cloud-results" tabIndex={0}>{archive.checks.map(c=>
          <div key={c.job}>{c.job} · {c.observed} · {c.estimate}% from {c.matches} jobs · Threshold {c.threshold}% · {c.outcome} · <strong>
            {c.estimate>=c.threshold?(c.outcome==="Faulted"?"Fault flagged":"False alarm"):(c.outcome==="Faulted"?"Missed fault":"No alarm needed")}
          </strong></div>)}</div>
      </details>}
      <p>{archive.outcomes.map(o=>o.state+" "+o.total).join(" · ")}</p>
      <div className="cloud-results" tabIndex={0}>{archive.events.map(e=>
        <div key={e.id}>{e.time} · {e.level} · {e.job||"No job"} · {e.message}</div>)}</div>
    </div>}
    {busy && <p role="status">Loading…</p>}
    {error && <p role="alert">{error}</p>}
    {!editing && record && <LogViewer key={record.time.slice(0,10)+record.target.folder+record.target.process} record={record}/>}
  </section>
}
