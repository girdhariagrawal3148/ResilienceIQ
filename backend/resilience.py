"""Business signals, causal impact, authorization, execution and independent reconciliation."""
from datetime import datetime,timezone
from hashlib import sha256
import hmac
import os
import secrets
from threading import RLock
from typing import Literal

from fastapi import Depends,Header,HTTPException,Request
from pydantic import Field,ValidationError
from pymongo.errors import DuplicateKeyError

from .domain import Strict
from .impact import graph,parse,project,scenarios,Policy,Import,Identifier,Minutes,Node
from .operations import space,Review
from .cloud_history import fingerprint
from .store import now
from . import worker

ROOT="/api/v1/resilience"
lock=RLock()


def version():
    return secrets.token_hex(12)


def conflict(message="This record has changed. Refresh before continuing."):
    raise HTTPException(409,message)


def current(m,client):
    return m.graphs.find_one({"_id":client}) or dict(revision="",nodes=[])


def get_node(state,key):
    row=next((r for r in state["nodes"] if r["key"]==key),None)
    if not row:
        raise HTTPException(404,"Business step unavailable.")
    return row


def save_graph(m,client,state,nodes):
    data=dict(revision=version(),nodes=graph(nodes),updated=now())
    try:
        result=m.graphs.update_one({"_id":client,"revision":state["revision"]},{"$set":data},
                                   upsert=not state["revision"])
        if not result.matched_count and not result.upserted_id:
            conflict()
    except DuplicateKeyError:
        conflict()
    return data


def worker_signals(db,owner,config,target,events):
    changes={}
    for e in events:
        if "delayMinutes" in e and e.get("node") and e.get("job"):
            from .cloud_logs import event_time
            stamp=event_time(e)
            if stamp.year<=1 or stamp>datetime.now(timezone.utc):
                continue
            value=(stamp.astimezone(timezone.utc).isoformat(),e["delayMinutes"])
            changes[e["node"]]=max(value,changes.get(e["node"],value))
    if not changes:
        return
    with lock:
        client=space(owner,config)
        state=current(db.data,client)
        changed=refreshed=False
        for n in state["nodes"]:
            if n["key"] not in changes or n["process"]!=target.process or n["folder"]!=target.folder:
                continue
            stamp,minutes=changes[n["key"]]
            if stamp<=n["observed"]:
                continue
            changed=changed or n["delay"]!=minutes
            n.update(delay=minutes,source="RobotLogs",observed=stamp)
            refreshed=True
        if changed:
            save_graph(db.data,client,state,state["nodes"])
        elif refreshed:
            db.data.graphs.update_one({"_id":client,"revision":state["revision"]},{"$set":{"nodes":state["nodes"]}})


def policy_for(m,client,n):
    return m.policies.find_one(dict(client=client,process=n["process"],folder=n["folder"]))


def get_case(m,client,item,expected):
    case=m.cases.find_one({"_id":item,"client":client})
    if not case:
        raise HTTPException(404,"Recovery case unavailable.")
    if case["version"]!=expected:
        conflict()
    return case


def update(m,case,actor,event,phase,**fields):
    stamp=now()
    fields.update(phase=phase,version=version(),updated=stamp)
    log=dict(time=stamp,actor=actor,event=event,phase=phase)
    result=m.cases.update_one({"_id":case["_id"],"client":case["client"],"version":case["version"]},
                              {"$set":fields,"$push":{"audit":log}})
    if not result.modified_count:
        conflict()
    case.update(fields)
    case["audit"].append(log)


def public(row):
    return dict(id=row["_id"],**{k:v for k,v in row.items() if k not in ("_id","client","activeKey")})


def ensure_current(m,case):
    state=current(m,case["client"])
    approved=policy_for(m,case["client"],case)
    if (state["revision"]!=case["graphVersion"] or not approved or approved["status"]!="Approved"
            or approved["version"]!=case["policy"]["version"]):
        conflict("Signals or policy changed. Cancel and investigate again.")
    options=scenarios(state["nodes"],case["root"],approved)
    if options!=case["options"]:
        conflict("Pricing or impact changed. Reopen the case.")


class Investigation(Strict):
    node: Identifier
    revision: str=Field(max_length=32)
    reference: Identifier
    reviewId: str | None=Field(default=None,pattern="^[a-f0-9]{64}$")


class Action(Review):
    action: Literal["request","approve","reject","cancel"]
    choice: Identifier | None=None


class SystemBatch(Strict):
    revision:str=Field(max_length=32)
    rows:list[Node]=Field(min_length=1,max_length=100)


class Receipt(Strict):
    caseId:str=Field(pattern="^[a-f0-9]{24}$")
    reference:Identifier
    receipt:Identifier
    observedAt:str=Field(max_length=50)
    paidPaise:int=Field(ge=0,le=10**12)
    minutes:dict[Identifier,Minutes]=Field(min_length=1,max_length=500)


def register_resilience(app,db,configured):
    m=db.data

    @app.get(ROOT)
    def overview(connection=Depends(configured)):
        client=space(*connection)
        state=current(m,client)
        cases=[public(c) for c in m.cases.find({"client":client}).sort("updated",-1).limit(100)]
        policies=[public(p) for p in m.policies.find({"client":client})]
        return dict(nodes=state["nodes"],revision=state["revision"],impact=project(state["nodes"]),
                    policies=policies,cases=cases,gemini=bool(connection[1].geminiKey),
                    verifier=len(os.getenv("RIQ_OUTCOME_SECRET",""))>=32)

    def ingest(connection,rows,revision,source,confirm):
        client=space(*connection)
        with lock:
            state=current(m,client)
            if state["revision"]!=revision:
                conflict()
            merged={n["key"]:n for n in state["nodes"]}
            if len({n["key"] for n in rows})!=len(rows):
                raise HTTPException(422,"Duplicate step IDs.")
            stamp=datetime.now(timezone.utc).isoformat()
            for row in rows:
                merged[row["key"]]=dict(row,observed=stamp,source=source)
            nodes=graph(list(merged.values()))
            if not confirm:
                return dict(count=len(rows),nodes=nodes,impact=project(nodes))
            saved=save_graph(m,client,state,nodes)
            return dict(revision=saved["revision"],count=len(rows))

    @app.post(ROOT+"/import")
    def upload(body:Import,connection=Depends(configured)):
        return ingest(connection,parse(body),body.revision,body.kind,body.confirm)

    @app.post(ROOT+"/signals")
    def signals(body:SystemBatch,connection=Depends(configured)):
        return ingest(connection,[r.model_dump() for r in body.rows],body.revision,"business system",True)

    @app.post(ROOT+"/policies")
    def draft(body:Policy,connection=Depends(configured)):
        client=space(*connection)
        with lock:
            state=current(m,client)
            if state["revision"]!=body.revision:
                conflict()
            n=get_node(state,body.node)
            q=dict(client=client,process=n["process"],folder=n["folder"])
            p=dict(**q,**body.model_dump(exclude={"node","revision"}),version=version(),status="Draft",
                   created=now(),author=connection[0])
            m.policies.update_one(q,{"$set":p,"$setOnInsert":{"_id":version()},"$unset":{"approved":"","approver":""}},upsert=True)
            return public(policy_for(m,client,n))

    @app.post(ROOT+"/policies/{item}/approve")
    def approve_policy(item:str,body:Review,connection=Depends(configured)):
        with lock:
            q=dict(client=space(*connection),_id=item,version=body.version,status="Draft")
            if not m.policies.update_one(q,{"$set":dict(status="Approved",approved=now(),
                                            approver=connection[0],version=version())}).modified_count:
                conflict()
        return dict(approved=True)

    @app.post(ROOT+"/investigate")
    def investigate(body:Investigation,connection=Depends(configured)):
        client=space(*connection)
        with lock:
            state=current(m,client)
            if state["revision"]!=body.revision:
                conflict()
            n=get_node(state,body.node)
            p=policy_for(m,client,n)
            if not p or p["status"]!="Approved":
                conflict("Approve the recovery policy for this process first.")
            evidence=None
            if body.reviewId:
                r=m.reviews.find_one({"_id":body.reviewId})
                if not r or not m.feeds.find_one(dict(_id=r["scope"],client=client,folder=n["folder"],process=n["process"])):
                    conflict("Review does not match this process and folder.")
                evidence=dict(id=r["id"],reason=r["reason"],facts=r["facts"],stamp=r["stamp"],job=r["job"])
            options=scenarios(state["nodes"],n["key"],p)
            if not options[0]["minutes"] and not evidence:
                conflict("There is no measured delay or linked exception to investigate.")
            candidates=[o for o in options if o["eligible"]]
            best=min(candidates,key=lambda o:(o["total"],o["minutes"],o["code"])) if candidates else None
            past=list(m.cases.find(dict(client=client,phase="Resolved",process=n["process"],folder=n["folder"]),
                        {"choice":1,"actual":1,"updated":1,"_id":0}).sort("updated",-1).limit(10))
            item=version()
            stamp=now()
            c=dict(_id=item,client=client,reference=body.reference,graphVersion=state["revision"],
                  process=n["process"],folder=n["folder"],root=n["key"],policy=public(p),options=options,
                  source=n["source"],observed=n["observed"],evidence=evidence,history=past,
                  recommendation=best["code"] if best else None,phase="Investigated",version=version(),
                  updated=stamp,audit=[dict(time=stamp,actor=connection[0],event="Impact and policy checked",phase="Investigated")])
            try:
                m.cases.insert_one(c)
            except DuplicateKeyError:
                conflict("Business reference already used. Open the existing case.")
            return public(c)

    @app.post(ROOT+"/cases/{item}/investigation")
    def ai(item:str,body:Review,connection=Depends(configured)):
        c=get_case(m,space(*connection),item,body.version)
        if not connection[1].geminiKey:
            conflict("Configure Gemini in Connection first.")
        from .investigator import investigate as analyze
        return analyze(connection[1].geminiKey,c)

    @app.post(ROOT+"/cases/{item}/decision")
    def decision(item:str,body:Action,connection=Depends(configured)):
        actor=connection[0]
        with lock:
            c=get_case(m,space(*connection),item,body.version)
            phase=c["phase"]
            if body.action=="cancel" and phase in ("Investigated","Requested","Approved","Rejected"):
                update(m,c,actor,"Cancelled before execution","Cancelled")
            elif body.action=="reject" and phase=="Requested":
                update(m,c,actor,"Request rejected","Rejected")
            elif body.action=="request" and phase in ("Investigated","Rejected"):
                ensure_current(m,c)
                opt=next((o for o in c["options"] if o["code"]==body.choice and o["eligible"]),None)
                if not opt:
                    conflict("Select a strategy within the approved limits.")
                update(m,c,actor,"Requested "+body.choice,"Requested",choice=body.choice)
            elif body.action=="approve" and phase=="Requested":
                ensure_current(m,c)
                update(m,c,actor,"Approved "+c["choice"],"Approved",approval=version(),approver=actor)
            else:
                conflict("Invalid authorization step.")
        return public(c)

    @app.post(ROOT+"/cases/{item}/{operation}")
    def execute(item:str,operation:Literal["execute","check"],body:worker.WorkerAccess,connection=Depends(configured)):
        submit=operation=="execute"
        worker.access(body.token)
        with lock:
            c=get_case(m,space(*connection),item,body.version)
            if submit:
                if c["phase"]!="Approved":
                    conflict("A client approval is required and each authorization can run only once.")
                if len(os.getenv("RIQ_OUTCOME_SECRET",""))<32:
                    conflict("Configure independent business verification before dispatch.")
                ensure_current(m,c)
                update(m,c,connection[0],"Reserved UiPath queue instruction","Executing",
                       dispatched=now(),workerState="Unconfirmed")
            elif c["phase"]!="Executing":
                conflict("No pending worker dispatch.")
        remote,status=worker.call(connection[1],c,body.token,submit)
        phase="Verifying" if status=="Successful" else "Escalated" if status in ("Failed","Abandoned","Deleted","Retried") else "Executing"
        update(m,c,connection[0],"UiPath queue · "+status,phase,workerState=status,remoteId=remote)
        return public(c)

    @app.post(ROOT+"/outcomes")
    async def verify(request:Request,x_riq_signature:str=Header(default="")):
        raw=await request.body()
        secret=os.getenv("RIQ_OUTCOME_SECRET","")
        if (len(raw)>100000 or len(secret)<32 or not hmac.compare_digest(
                hmac.new(secret.encode(),raw,sha256).hexdigest(),x_riq_signature)):
            raise HTTPException(403,"Independent signed evidence required.")
        try:
            receipt=Receipt.model_validate_json(raw)
            observed=datetime.fromisoformat(receipt.observedAt.replace("Z","+00:00"))
        except (ValidationError,ValueError):
            raise HTTPException(422,"Invalid outcome format.") from None
        with lock:
            c=m.cases.find_one(dict(_id=receipt.caseId,reference=receipt.reference,phase="Verifying"))
            if not c or c["workerState"]!="Successful":
                conflict("No matching case waiting for verification.")
            if not observed.tzinfo or not datetime.fromisoformat(c["dispatched"])<=observed<=datetime.now(timezone.utc):
                conflict("Outcome time must be after dispatch and no later than now.")
            selected=next(o for o in c["options"] if o["code"]==c["choice"])
            if set(receipt.minutes)!={n["key"] for n in selected["impact"]}:
                conflict("All and only affected business steps require evidence.")
            worst=max(receipt.minutes.values())
            passed=worst<=c["policy"]["tolerance"] and receipt.paidPaise<=selected["cost"]
            actual=dict(receipt=receipt.receipt,minutes=receipt.minutes,observedAt=receipt.observedAt,
                        worst=worst,paidPaise=receipt.paidPaise)
            update(m,c,"Business system","Independent evidence checked","Resolved" if passed else "Escalated",actual=actual)
            return dict(phase=c["phase"])
