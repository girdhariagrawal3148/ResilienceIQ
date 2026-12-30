import { useState, useEffect, type ReactNode } from "react";
import {LogIn} from "lucide-react";
export type Workspace={actor:string;catalog:unknown[];items:unknown[];client?:string};
export type Session = { data: Workspace; logout: () => void };
let token = "";
export async function api<T>(
  path: string,
  data?: unknown,
  method = data ? "POST" : "GET",
): Promise<T> {
  const r = await fetch("/api/v1/" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (!r.ok) {
    if (r.status === 401 && token) {
      token = "";
      window.dispatchEvent(new Event("session-expired"));
    }
    throw Error(
      (await r.json().catch(() => ({}))).detail ||
        "Workspace unavailable. Please retry.",
    );
  }
  return r.status === 204 ? (undefined as T) : await r.json();
}
export function liveSocket(subscription:object, path="orchestrator/live"){
  const scheme=location.protocol==="https:"?"wss:":"ws:";
  const socket=new WebSocket(scheme+"//"+location.host+"/api/v1/"+path);
  socket.onopen=()=>socket.send(JSON.stringify({...subscription,authorization:"Bearer "+token}));
  return socket;
}
export function download(fileName: string, data: unknown) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  link.download = fileName;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
export function SignIn({ children }: { children: (session: Session) => ReactNode }) {
  const [state,set] = useState<Workspace>();

  const [mode,choose] = useState<"client"|"admin"|"register">("client");
  const [error,warn] = useState("");
  const [busy,loading] = useState(false);
  const admin=mode==="admin", register=mode==="register";
  async function sign(path:string,body:unknown) {
    loading(true); warn("");
    try {
      type Reply={token?:string;clientId?:string};
      let reply:Reply;
      try { reply=await api<Reply>(path,body) }
      catch(err){
        // A private account called "client" could predate the demo alias.
        if(path!=="session" || String((body as {clientId:string}).clientId).toLowerCase()!=="client" || admin)throw err;
        path="accounts/login";
        const {clientId,password}=body as {clientId:string;password:string};
        reply=await api<Reply>(path,{clientId,password});
      }
      if(!reply.token) {
        choose("client");
        warn("Awaiting Admin approval for "+clientName(reply.clientId??"")+". Sign in again after approval.");
        return;
      }
      token=reply.token;
      set({actor:admin?"admin":"client",catalog:[],items:[],
        client:reply.clientId?clientName(reply.clientId):String((body as {clientId:string}).clientId)});
    } catch(err) {
      token=""; warn((err as Error).message);
    } finally {loading(false)}
  }
  useEffect(()=>{
    const expire=()=>{set(undefined);warn("Session expired. Sign in again.")};
    window.addEventListener("session-expired",expire);
    return ()=>window.removeEventListener("session-expired",expire);
  },[]);
  async function logout(){
    try {await api("session",undefined,"DELETE")}
    finally {token="";set(undefined)}
  }

  if(state && token)return children({data:state,logout});
  return <div className="login"><form className="panel pad" key={mode} onSubmit={e=>{
    e.preventDefault();
    const fields=Object.fromEntries(new FormData(e.currentTarget));
    if(admin || (!register && ["client","user"].includes(String(fields.clientId).toLowerCase()))){
      void sign("session",{role:mode,clientId:fields.clientId,password:fields.password});
    } else void sign(register?"accounts/register":"accounts/login",fields);
  }}>
    <div className="brand"><b>R</b> ResilienceIQ</div>
    <h1>{register?"Create a client account":"Sign in to ResilienceIQ"}</h1>
    <div className="monitor-bar">
      {(["client","admin"] as const).map(m=>
        <button type="button" key={m} disabled={busy} aria-pressed={m==="admin"?admin:!admin}
          onClick={()=>{choose(m);warn("")}}>{m==="admin"?"Admin":"Client"}</button>)}
    </div>
    <p>{admin?"Create client profiles, approve access and manage local passwords.":"Monitor Orchestrator logs and review job outcomes."}</p>
    <label>{admin?"Username":"Client ID"}
      <input required pattern="[a-zA-Z0-9][a-zA-Z0-9_.\-]{2,39}" name="clientId"
        autoComplete="username" placeholder={admin?"admin":"Client ID"}/>
      {register && <sub>3–40 characters. Start with a letter or number. Admin approval is required.</sub>}
    </label>
    <label>Password<input name="password" required type="password" minLength={12} maxLength={150}
      autoComplete={register?"new-password":"current-password"}/>{register && <sub>Use at least 12 characters.</sub>}</label>
    {error && <p role="alert">{error}</p>}
    <button className="primary" disabled={busy}><LogIn size={16}/>{busy?"Please wait…":register?"Create account":"Sign in"}</button>
    <div className="login-links">
      {admin ? <sub>Use the local administrator credentials.</sub> :
        <button disabled={busy} className="plain link" type="button" onClick={()=>{choose(register?"client":"register");warn("")}}>
          {register?"Back to sign in":"Create new account"}
        </button>}
    </div>
  </form></div>;
}

function clientName(id:string){
  return id.replace(/^local:/,"");
}

type Client = {id:string;status:"Pending"|"Approved"};
function Clients(){
  const [rows,list]=useState<Client[]>();
  const [busy,wait]=useState(false);
  const [error,warn]=useState("");
  async function update(action="",data?:unknown){
    wait(true);warn("");
    try{
      list(await api<Client[]>("admin/clients"+action,data));
      return true;
    }catch(err){warn((err as Error).message)}
    finally{wait(false)}
  }
  useEffect(()=>{void update()},[]);
  return <section className="panel">
    <div className="between"><h2>Client management</h2>
      <button disabled={busy} onClick={()=>void update()}>Refresh clients</button></div>
    <p>Approval activates the client’s chosen password. Only clients make process decisions. Resetting a local password signs out all its sessions.</p>
    <form className="monitor-bar" onSubmit={async e=>{
      e.preventDefault();
      const form=e.currentTarget;
      if(await update("",Object.fromEntries(new FormData(form))))form.reset();
    }}>
      <label>Client ID<input required name="clientId" placeholder="Client ID" autoComplete="off"
        pattern="[a-zA-Z0-9][a-zA-Z0-9_.\-]{2,39}"/></label>
      <label>Password<input required name="password" type="password" minLength={12} maxLength={150}
        placeholder="At least 12 characters" autoComplete="new-password"/></label>
      <button disabled={busy} className="primary">Add client</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {rows && <div role="status">{rows.length} clients · {rows.filter(c=>c.status==="Pending").length} pending approval</div>}
    {rows?.map(c=>{
      const path="/"+encodeURIComponent(c.id);
      return <div className="review-task" key={c.id}>
        <strong>{clientName(c.id)}</strong><span>{c.status}</span>
        <div className="monitor-bar">
          {c.status==="Pending" && <button disabled={busy} onClick={()=>void update(path+"/approve",{})}>Approve client</button>}
          <details>
            <summary>Reset password</summary>
            <form className="monitor-bar" onSubmit={async e=>{
              e.preventDefault();
              const form=e.currentTarget;
              if(await update(path+"/password",Object.fromEntries(new FormData(form)))){
                form.reset();
                warn("Password updated for "+clientName(c.id)+".");
              }
            }}>
              <label>New password<input required type="password" name="password" minLength={12} maxLength={150} autoComplete="new-password"/></label>
              <button disabled={busy}>Set password</button>
            </form>
          </details>
          <button disabled={busy} onClick={()=>{
            if(window.confirm("Remove "+clientName(c.id)+"? Access ends immediately. This ID cannot be reused."))
              void update(path+"/remove",{});
          }}>Remove client</button>
        </div>
      </div>
    })}
  </section>
}

export function AdminSummary({section=0}:{section?:number}){
  const [report,set]=useState<{accounts:number;targets:number;reviews:number;verified:number}>();
  const [failed,fail]=useState(false);
  useEffect(()=>{
    let active=true;
    function load(){
      api<NonNullable<typeof report>>("admin/summary").then(r=>{
        if(active){set(r);fail(false)}
      }).catch(()=>{if(active)fail(true)});
    }
    load();
    const timer=setInterval(load,15000);
    return ()=>{active=false;clearInterval(timer)};
  },[]);

  return <section className="monitor">
    {section!==12 && <Clients/>}
    {section!==11 && <>
    {failed && <p role="alert">System activity unavailable. Retrying…</p>}
    <h2>Admin · System activity</h2>
    {report && <>
      <div className="monitor-metrics">
        <div>Client accounts<strong>{report.accounts}</strong></div>
        <div>Process connections queried<strong>{report.targets}</strong></div>
        <div>Open reviews<strong>{report.reviews}</strong></div>
        <div>Verified job outcomes<strong>{report.verified}</strong></div>
      </div>
      <p>Aggregate activity only. Clients review their own evidence and make decisions.</p>
    </>}
    </>}
  </section>;
}
