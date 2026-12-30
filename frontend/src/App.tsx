import React,{useEffect,useState,useRef} from "react";
import {Network,Activity,Building2,ClipboardCheck,FileText,FolderOpen,Keyboard,LayoutDashboard,ListFilter,Menu,
  PanelLeftClose,PanelLeftOpen,Search,Settings,X} from "lucide-react";
import {AdminSummary,SignIn,type Session} from "./Connected.tsx";
import {Monitor} from "./Workspace.tsx";

const clients=[
  {n:0,name:"Process monitor",Icon:Activity},
  {n:1,name:"Action center",Icon:ClipboardCheck},
  {n:5,name:"Business resilience",Icon:Network},
  {n:2,name:"Log tracking",Icon:ListFilter},
  {n:3,name:"Processes & documents",Icon:FileText},
  {n:4,name:"Connection",Icon:Settings}
];
const admins=[
  {n:0,name:"Admin command center",Icon:LayoutDashboard},
  {n:11,name:"Client management",Icon:Building2},
  {n:12,name:"System activity",Icon:Activity}
];

export function App(){
  const connected=typeof document!=="undefined" && document.querySelector('meta[name="riq-service"][content="connected"]');
  if(!connected)return <div className="login"><section className="panel pad">
    <div className="brand"><b>R</b> ResilienceIQ</div>
    <h1>Open your authenticated workspace</h1>
    <p>Start the local service with Start.bat or Start.command. Sign in there to access Orchestrator.</p>
    <p>This standalone file has no access to client records.</p>
  </section></div>;
  return <SignIn>{session=><Dashboard session={session}/>}</SignIn>;
}

export function Dashboard({session}:{session:Session}){
  const admin=session.data.actor==="admin",nav=admin?admins:clients,home=0;
  const [page,setPage]=useState(home),[mobile,toggle]=useState(false),[collapsed,collapse]=useState(false);
  const [query,search]=useState(""),[title,setTitle]=useState("");
  const dialog=useRef<HTMLDialogElement>(null);
  const heading=useRef<HTMLHeadingElement>(null);
  function go(n:number){
    dialog.current?.close();toggle(false);setPage(n);
    requestAnimationFrame(()=>heading.current?.focus());
  }
  function modal(name:string){search("");setTitle(name)}
  useEffect(()=>{if(title)dialog.current?.showModal()},[title]);
  useEffect(()=>{
    function shortcut(e:KeyboardEvent){
      if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();modal("Search workspace")}
      if(e.key==="Escape")toggle(false);
      if(e.target instanceof HTMLElement && e.target.closest("input,textarea,select,dialog"))return;
      if(e.key==="?")modal("Keyboard shortcuts");
      if(e.altKey && nav[Number(e.key)-1]){e.preventDefault();go(nav[Number(e.key)-1].n)}
    }
    window.addEventListener("keydown",shortcut);
    return ()=>window.removeEventListener("keydown",shortcut);
  },[nav]);
  const matches=nav.filter(p=>p.name.toLowerCase().includes(query.trim().toLowerCase()));
  return <div className={["app",mobile?"mobile":"",collapsed?"collapsed":""].join(" ")}>
    <header>
      <button className="icon burger" aria-label="Navigation" onClick={()=>toggle(!mobile)}><Menu/></button>
      <button className="plain brand" onClick={()=>go(home)} aria-label="ResilienceIQ home">
          <svg width="31" height="31" viewBox="0 0 32 32" aria-hidden="true">
            <rect
              x="1.5"
              y="1.5"
              width="29"
              height="29"
              fill="none"
              stroke="currentColor"
              strokeWidth="3"
            />
            <path
              d="M9 24V8h8a5.2 5.2 0 010 10H9m7 0 7 7"
              fill="none"
              stroke="currentColor"
              strokeWidth="3.2"
            />
          </svg>
          ResilienceIQ
        </button>
      <span className="context">{admin?"Administration":"Client · "+(session.data.client||session.data.actor)}</span>
      <div className="tools">
        <button className="icon" title="Keyboard shortcuts" aria-label="Keyboard shortcuts" onClick={()=>modal("Keyboard shortcuts")}><Keyboard/></button>
        {!admin && <button className="plain link" onClick={session.logout}>Switch client</button>}
        <button className="account" onClick={session.logout}>Sign out</button>
      </div>
    </header>
      {mobile && (
        <button
          className="shade"
          aria-label="Close navigation"
          onClick={() => toggle(false)}
        />
      )}
      <aside>
        <button
          className="find"
          aria-label="Search workspace"
          title="Search workspace"
          onClick={() => modal("Search workspace")}
        >
          <Search size={16} />
          <span>Search</span>
          <kbd>⌘ K</kbd>
        </button>
        <div className="scope" title={admin ? "Administration" : "Operations"}>
          <FolderOpen />
          <span>{admin ? "Administration" : "Operations"}</span>
        </div>
        <nav aria-label="Workspace">
          {nav.map(({name, Icon, n}) => (
            <React.Fragment key={name}>
              {n === home && <div className="cap">{admin ? "Oversight" : "Monitoring"}</div>}
              {n === 3 && <div className="cap">Process tools</div>}
              <button
                aria-current={page === n ? "page" : undefined}
                aria-label={name}
                title={name}
                className="nav"
                onClick={()=>go(n)}
              >
                <Icon />
                <span>{name}</span>
              </button>
            </React.Fragment>
          ))}
        </nav>
        <button
          className="nav collapse"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          onClick={() => collapse(!collapsed)}
        >
          {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
          <span>Collapse sidebar</span>
        </button>
      </aside>
    <main><article>
      <div className="between title"><h1 tabIndex={-1} ref={heading}>{nav.find(p=>p.n===page)?.name}</h1></div>
      {admin?<AdminSummary section={page}/>:<Monitor page={page} navigate={go}/>}
    </article></main>
    <dialog ref={dialog} onClose={()=>setTitle("")} aria-label={title} className="workspace-dialog">
      <div className="between"><h2>{title}</h2><button className="icon" aria-label="Close" onClick={()=>dialog.current?.close()}><X/></button></div>
      {title==="Search workspace"?<div className="finder">
        <input autoFocus aria-label="Search pages" placeholder="Search pages" value={query} onChange={e=>search(e.target.value)}
          onKeyDown={e=>{if(e.key==="Enter"&&matches.length)go(matches[0].n)}}/>
        {matches.map(p=><button className="plain" key={p.n} onClick={()=>go(p.n)}><p.Icon/>{p.name}</button>)}
        {!matches.length&&<p>No matching pages.</p>}
      </div>:<p>Ctrl or ⌘ + K opens search. Alt + a page number opens that page. Press Escape to close.</p>}
    </dialog>
  </div>
}
