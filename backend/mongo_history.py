"""MongoDB storage for scoped RobotLogs, verified outcomes and versioned client reviews."""
from collections import Counter
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
import secrets

from fastapi import Depends, HTTPException
from pymongo import UpdateOne
from pymongo.errors import DuplicateKeyError

from .cloud_history import partition, fingerprint, cohort, evaluate, MIN_MATCHES
from .operations import ROOT, collect_flags, space, Review, Decision, explain
from .process_context import signal
from .store import now


def trim(collection,scope,sort,limit):
    stale=[r["_id"] for r in collection.find({"scope":scope},{"_id":1}).sort(
        [(sort,-1),("_id",-1)]).skip(limit)]
    if stale:
        collection.delete_many({"scope":scope,"_id":{"$in":stale}})


def load_cursor(db,scope):
    doc=db.data.cursors.find_one({"_id":scope})
    return datetime.fromisoformat(doc["stamp"]) if doc else None


def archive(db,scope,events,cutoff):
    from .cloud_logs import event_time
    writes=[]
    for e in events:
        stamp=event_time(e)
        if stamp.year==1:
            continue
        level=e["level"].lower()
        if level not in ("info","information","warning","warn","error","fatal","critical","trace","debug"):
            level="other"
        row=dict(scope=scope,id=e["id"],stamp=stamp.astimezone(timezone.utc).isoformat(),
                 level=level,status=signal(e),job=fingerprint([scope,e["job"]])[:12] if e["job"] else "")
        writes.append(UpdateOne({"_id":fingerprint([scope,e["id"]])},{"$setOnInsert":row},upsert=True))
    if writes:
        db.data.events.bulk_write(writes,ordered=False)
        trim(db.data.events,scope,"stamp",10000)
    if cutoff:
        db.data.cursors.update_one({"_id":scope},{"$max":{"stamp":cutoff.isoformat()}},upsert=True)


def archive_view(db,scope):
    q={"scope":scope}
    rows=db.data.events.find(q).sort("stamp",-1).limit(1000)
    counts=Counter(r["outcome"] or "Pending" for r in db.data.outcomes.find(q,{"outcome":1}))
    return dict(events=[dict(id=r["id"],time=r["stamp"],job=r["job"],level=r["level"],message=r["status"])
                        for r in rows],total=db.data.events.count_documents(q),
                outcomes=[dict(state=k,total=v) for k,v in counts.items()])


def profile_for(db,owner,target):
    row=db.data.profiles.find_one(dict(owner=owner,process=target.process),{"spec":1})
    if not row:
        return {},None
    spec=row["spec"]
    return {k:v for k,v in spec.pop("rules",{}).items() if v not in (None,[],"")},spec


def next_observation(db,scope,scores,rules,prefer_new=False):
    after=(datetime.now(timezone.utc)-timedelta(seconds=30)).isoformat(timespec="seconds")
    table=db.data.outcomes
    pending=table.find_one({"scope":scope,"outcome":None,"checked":{"$lte":after}},sort=[("checked",1)])
    if not pending or prefer_new:
        known=set(table.distinct("job",{"scope":scope,"job":{"$in":[s["job"] for s in scores]}}))
        for s in scores:
            if s["job"] not in known:
                return s["job"],cohort(s,rules),True
    if pending:
        return pending["job"],pending["cohort"],False


def observed(db,scope,observation,job,threshold=None):
    key,group,first=observation
    state=job.get("State") if job else None
    table=db.data.outcomes
    q=dict(scope=scope,job=key)
    stamp=now()
    if first:
        data=dict(**q,cohort=group,observed=stamp,checked=stamp,matches=None,faults=None,baseline=None,
                  threshold=threshold,outcome=None if state=="Running" else "Excluded")
        if state=="Running" and threshold is not None:
            prior=list(table.find({"scope":scope,"outcome":{"$in":["Successful","Faulted"]}},
                                  {"cohort":1,"outcome":1}))
            same=[r for r in prior if r["cohort"]==group]
            data.update(matches=len(same),faults=sum(r["outcome"]=="Faulted" for r in same),
                        baseline=sum(r["outcome"]=="Faulted" for r in prior)/len(prior) if prior else None)
        table.update_one(q,{"$setOnInsert":data},upsert=True)
        trim(table,scope,"observed",5000)
    else:
        result=state if state in ("Successful","Faulted","Stopped") else None
        changed=table.update_one(dict(q,outcome=None),{"$set":dict(checked=stamp,outcome=result)})
        if result=="Faulted" and changed.matched_count:
            flag(db,scope,key,stamp,"Verified job fault",dict(state=result))


def api_results(db,scope,scores=(),complete=True):
    rows=[SimpleNamespace(**r) for r in db.data.outcomes.find({"scope":scope})]
    return evaluate(rows,scores,complete)


def recent_checks(db,scope):
    rows=db.data.outcomes.find({"scope":scope,"matches":{"$gte":MIN_MATCHES},
        "outcome":{"$in":["Successful","Faulted"]}}).sort("checked",-1).limit(25)
    return [dict(job=fingerprint([scope,r["job"]])[:12],observed=r["observed"],outcome=r["outcome"],
                 estimate=round(100*r["faults"]/r["matches"],1),threshold=r["threshold"],matches=r["matches"])
            for r in rows]


def flag(db,scope,key,stamp,reason,facts):
    item=fingerprint([scope,key or stamp,reason])
    record=dict(scope=scope,id=item,job=fingerprint([scope,key])[:12] if key else "",stamp=stamp,reason=reason,
                facts=facts,version=secrets.token_hex(12),decision=None,decided=None)
    try:
        db.data.reviews.update_one({"_id":item,"stamp":{"$lt":stamp}},{"$set":record},upsert=True)
    except DuplicateKeyError:
        # Replayed or older evidence must never overwrite the client's decision.
        db.data.reviews.update_one({"_id":item,"stamp":{"$lt":stamp}},{"$set":record})


def record(db,owner,config,target,events,scores,partial,live=True):
    scope=partition(owner,config,target)
    db.data.feeds.update_one({"_id":scope},{"$set":dict(client=space(owner,config),folder=target.folder,
        process=target.process,checked=now(),incomplete=partial)},upsert=True)
    collect_flags(events,scores,partial,live,lambda *args:flag(db,scope,*args))
    if live and not partial:
        from .resilience import worker_signals
        worker_signals(db,owner,config,target,events)


PENDING={"$in":[None,"Investigating"]}


def system_summary(db):
    m=db.data
    return dict(accounts=m.clients.count_documents({"_id":{"$regex":"^local:"},"status":{"$ne":"Removed"}}),
                targets=m.feeds.count_documents({}),reviews=m.reviews.count_documents({"decision":PENDING}),
                verified=m.outcomes.count_documents({"outcome":{"$in":["Successful","Faulted"]}}))


def dashboard(db,client):
    m=db.data
    feeds=[]
    targets={}
    for row in m.feeds.find({"client":client}).sort("checked",-1):
        scope=row["_id"]
        targets[scope]=dict(process=row["process"],folder=row["folder"])
        counts=Counter(r["outcome"] for r in m.outcomes.find({"scope":scope},{"outcome":1}))
        feeds.append(dict(**targets[scope],checked=row["checked"],incomplete=row["incomplete"],
            entries=m.events.count_documents({"scope":scope}),errors=m.events.count_documents(
                {"scope":scope,"level":{"$in":["error","fatal","critical"]}}),
            faults=counts["Faulted"],successful=counts["Successful"],pending=counts[None]))
    query={"scope":{"$in":list(targets)}}
    items=[]
    for decision in (PENDING,{"$nin":[None,"Investigating"]}):
        if len(items)>=500:
            break
        for r in m.reviews.find(dict(query,decision=decision),{"_id":0,"history":0}).sort("stamp",-1).limit(500-len(items)):
            r.update(targets[r.pop("scope")])
            items.append(r)
    from .impact import project
    from .resilience import current
    risks=[r for r in project(current(m,client)["nodes"]) if r["minutes"]>0]
    return dict(feeds=feeds,items=items,pending=m.reviews.count_documents(dict(query,decision=PENDING)),
                graphRisk=dict(count=len(risks),minutes=max((r["minutes"] for r in risks),default=0),
                               loss=sum(r["loss"] for r in risks)) if risks else None)


def lookup(db,client,item,version):
    row=db.data.reviews.find_one({"_id":item})
    if not row or not db.data.feeds.find_one({"_id":row["scope"],"client":client}):
        raise HTTPException(404,"Review unavailable.")
    if row["version"]!=version:
        raise HTTPException(409,"Evidence changed. Refresh and review again.")
    return row


def register(app,db,configured):
    from .resilience import register_resilience
    register_resilience(app,db,configured)

    @app.get(ROOT+"overview")
    def overview(connection=Depends(configured)):
        return dashboard(db,space(*connection))

    @app.post(ROOT+"actions/{item}/evidence")
    def evidence(item:str,body:Review,connection=Depends(configured)):
        r=lookup(db,space(*connection),item,body.version)
        events=[]
        state=None
        if r["job"]:
            events=list(db.data.events.find(dict(scope=r["scope"],job=r["job"]),
                {"stamp":1,"level":1,"status":1,"_id":0}).sort("stamp",-1).limit(25))
            for j in db.data.outcomes.find({"scope":r["scope"]}):
                if fingerprint([r["scope"],j["job"]])[:12]==r["job"]:
                    state=dict(outcome=j["outcome"] or "Awaiting final state",checked=j["checked"])
                    break
        return dict(events=events,state=state,decisions=r.get("history",[])[-25:][::-1])

    @app.post(ROOT+"actions/{item}/decision")
    def decide(item:str,body:Decision,connection=Depends(configured)):
        client=space(*connection)
        row=lookup(db,client,item,body.version)
        if row["decision"] in ("Acknowledged","Continue monitoring",body.decision):
            raise HTTPException(409,"Decision already recorded.")
        stamp=now()
        changed=db.data.reviews.update_one({"_id":item,"version":body.version},{
            "$set":dict(decision=body.decision,decided=stamp,version=secrets.token_hex(12)),
            "$push":{"history":dict(stamp=stamp,decision=body.decision,version=body.version)}})
        if not changed.modified_count:
            raise HTTPException(409,"Review changed.")
        return dashboard(db,client)

    @app.post(ROOT+"actions/{item}/explain")
    def guidance(item:str,body:Review,connection=Depends(configured)):
        r=lookup(db,space(*connection),item,body.version)
        if not connection[1].geminiKey:
            raise HTTPException(409,"Add a Gemini key in Connection first.")
        return explain(connection[1].geminiKey,r["reason"],r["facts"])
