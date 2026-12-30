import { useState } from "react";
import { Download, FileText, Save } from "lucide-react";
import { api } from "./Connected.tsx";

export type Definition = {process:string;objective:string;target:number;seconds:number;loss:number;threshold:number};
type Rules={steps:string[];critical:string[];maxRetries:number|null;recovery:string};
type Analysis={fields?:Partial<Definition>;rules?:Partial<Rules>;notice?:string};
type Attachment={kind:string;name:string;stamp:string;analysis?:Analysis};
export type Profile = Definition & {id:number;rules:Rules;documents:Attachment[]};
const blank:Partial<Definition>={};
export function DefinitionFields({spec,locked,children}:{spec:Partial<Definition>;locked?:boolean;children?:React.ReactNode}){
  return <div className="monitor-fields">
    <label>Process name<input name="process" required readOnly={locked} maxLength={90} defaultValue={spec.process}/></label>
    <label>Expected output<input name="objective" required maxLength={90} defaultValue={spec.objective}/></label>
    <label>Valid output target<input name="target" required type="number" min="1" max="100000000" defaultValue={spec.target}/></label>
    <label>Deadline in seconds<input name="seconds" required type="number" min="10" max="604800" defaultValue={spec.seconds}/></label>
    <label>Loss if target missed (₹)<input name="loss" required type="number" min="0" max="1000000000" defaultValue={spec.loss}/></label>
    <label>Warning threshold (%)<input name="threshold" required type="number" min="1" max="100" defaultValue={spec.threshold}/></label>
    {children}
  </div>
}
export function definition(form:HTMLFormElement):Definition{
  const v=Object.fromEntries(new FormData(form));
  return {process:String(v.process).trim(),objective:String(v.objective).trim(),target:Number(v.target),
    seconds:Number(v.seconds),loss:Number(v.loss),threshold:Number(v.threshold)};
}

export function ProcessEditor({spec,profiles,update,start}:{spec?:Definition;profiles:Profile[];
  update:(profiles:Profile[],name:string)=>void;start:()=>void}){
  const [busy,wait]=useState(false);
  const [error,warn]=useState("");
  const [message,report]=useState("");
  const current=profiles.find(p=>p.process===spec?.process);
  const base="profiles/"+current?.id+"/documents/";
  const [draft,review]=useState<{spec:Definition;rules:Partial<Rules>;source:string}>();
  const rules=draft?.rules??current?.rules;
  const [version,reset]=useState(0);
  function preview(doc:Attachment){
    const a=doc.analysis;
    if(!a || !current)return;
    review({spec:{...current,...a.fields},rules:{...current.rules,...a.rules},source:doc.name});
    reset(n=>n+1);
    report("");warn("");
    document.getElementById("process-settings")?.scrollIntoView({block:"start"});
  }
  async function perform(fn:()=>Promise<void>){
    wait(true);warn("");report("");
    try{await fn()}catch(e){warn((e as Error).message)}finally{wait(false)}
  }
  async function upload(kind:string,file:File){
    if(!file.size||file.size>500000)throw Error("Choose a non-empty file up to 500 KB.");
    const content=btoa(Array.from(new Uint8Array(await file.arrayBuffer()),b=>String.fromCharCode(b)).join(""));
    const rows=await api<Profile[]>(base+kind,{name:file.name.replace(/\.[^.]+$/,x=>x.toLowerCase()),content});
    update(rows,current!.process);report("Saved "+file.name);
  }
  async function download(kind:string){
    const doc=await api<{name:string;content:string}>(base+kind);
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([Uint8Array.from(atob(doc.content),c=>c.charCodeAt(0))],{type:"application/octet-stream"}));
    link.download=doc.name;link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  }
  return <>
    <form id="process-settings" key={version} className="panel" style={{scrollMarginTop:70}} onSubmit={e=>{
      e.preventDefault();
      const form=new FormData(e.currentTarget);
      const lines=(key:string)=>String(form.get(key)??"").split(/[\n,]/).map(v=>v.trim()).filter(Boolean);
      const body={...definition(e.currentTarget),rules:{steps:lines("steps"),critical:lines("critical"),
        maxRetries:form.get("maxRetries")===""?null:Number(form.get("maxRetries")),
        recovery:String(form.get("recovery")??"").trim()}};
      void perform(async()=>{
        if(!current && profiles.some(p=>p.process===body.process))throw Error("Select the saved process above to edit it.");
        update(await api<Profile[]>("profiles",body),body.process);
        review(undefined);reset(n=>n+1);
        report("Process saved. You can attach documents below.");
      });
    }}>
      <h2>{current?"Process settings":"Add a process"}</h2>
      <p>Use the exact Orchestrator process name. Targets and rules apply only to matching API logs.</p>
      {draft && <p className="next-step" role="status">Review suggestions from {draft.source}. Only saving the process applies these settings.</p>}
      <DefinitionFields spec={draft?.spec??spec??blank} locked={!!current}/>
      <details open={!!draft || undefined}>
        <summary>Process steps and recovery rules</summary>
        <p>Use one activity per line or separate names with commas. Match the activity names in your robot logs.</p>
        <div className="monitor-fields">
          <label>Process steps<textarea rows={4} name="steps" defaultValue={rules?.steps?.join("\n")}/></label>
          <label>Critical steps<textarea rows={4} name="critical" defaultValue={rules?.critical?.join("\n")}/></label>
          <label>Maximum retries<input type="number" name="maxRetries" min="0" max="100" placeholder="Unknown" defaultValue={rules?.maxRetries??""}/></label>
          <label>Recovery guidance<input name="recovery" maxLength={300} defaultValue={rules?.recovery??""}/></label>
        </div>
      </details>
      <div className="monitor-bar">
        <button className="primary" disabled={busy}><Save size={15}/>Save process</button>
        {draft && <button type="button" onClick={()=>{review(undefined);reset(n=>n+1)}}>Discard suggestions</button>}
        {current && <button type="button" disabled={!!draft} onClick={start}>Open log tracking</button>}
      </div>
    </form>
    {error && <p role="alert">{error}</p>}
    {message && <div role="status">{message}</div>}
    <section className="panel">
      <h2><FileText size={17}/> Process documents</h2>
      <p>{!current && "Save the process first. "}Attach working instructions and a design document for client review. Read labelled fields locally from text PDFs, DOCX, TXT or Markdown · 500 KB each. Preview one document at a time and save only the settings you approve.</p>
      {["working","design"].map(kind=>{
        const doc=current?.documents.find(d=>d.kind===kind);
        return <div key={kind} className="review-task">
          <div><strong>{kind==="working"?"Working instructions":"Design document"}</strong>
            {doc?.analysis?.notice && <p>{doc.analysis.notice}</p>}
            {doc && !doc.analysis && <button disabled={busy} onClick={()=>void perform(async()=>{
              update(await api<Profile[]>(base+kind+"/analyze",{}),current!.process);
            })}>Read document</button>}
            {doc?.analysis && (Object.keys(doc.analysis.fields??{}).length+Object.keys(doc.analysis.rules??{}).length>0) &&
              <div><button disabled={busy} onClick={()=>preview(doc)}>Review extracted settings</button></div>}
          </div>
          {doc?<button onClick={()=>void perform(()=>download(kind))}><Download size={15}/>{doc.name}</button>:<span>No document</span>}
          <label>{doc?"Replace":"Upload"} {kind} document
            <input type="file" accept=".txt,.md,.pdf,.docx" disabled={!current||busy||!!draft} onChange={e=>{
              const file=e.target.files?.[0];e.target.value="";
              if(file && (!doc||window.confirm("Replace "+doc.name+"?")))void perform(()=>upload(kind,file));
            }}/>
          </label>
        </div>
      })}
    </section>
  </>
}
