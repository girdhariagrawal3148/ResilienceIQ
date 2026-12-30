"""Client-scoped Automation Cloud log reader. Credentials live only in the authenticated session."""
import asyncio
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
import time
from typing import Literal

import httpx
from fastapi import Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import Field, PrivateAttr, SecretStr
from starlette.concurrency import run_in_threadpool

from .domain import Strict
from .features import log_features
from .store import now
from . import mongo_history as history
from .cloud_history import API_MODEL
from .mongo import register_profiles
from .cloud_feed import Feed
from .monitor import forecast
from .process_context import diagnose, evidence

ROOT = "/api/v1/orchestrator/"
INTERVAL = 1.0  # Minimum time between request starts, including response latency.
JOB_KEY = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", re.I)


class ClientConnection(Strict):
    organization: str = Field(pattern=r"^[A-Za-z0-9_-]{1,120}$")
    tenant: str = Field(pattern=r"^[A-Za-z0-9_-]{1,120}$")
    sandbox: Literal[False] = False
    clientReadOnly: Literal[True] = True
    folderRead: bool = False
    token: SecretStr = Field(min_length=1, max_length=16384)
    geminiKey: SecretStr | None = Field(default=None,min_length=1,max_length=512)
    # Only Releases discovery or this client's saved shortcuts can supply aliases.
    _agent_names: dict[int, dict[str, str]] = PrivateAttr(default_factory=dict)

    def log_target(self, target):
        # Resolve once per read/stream. History and Jobs retain the package key.
        name = self._agent_names.get(target.folder, {}).get(target.process, target.process)
        return Target(folder=target.folder, process=name)


class Folder(Strict):
    folder: int = Field(gt=0, le=2**53-1)


class Target(Folder):
    process: str = Field(min_length=1, max_length=256, pattern=r"^\S([^\x00-\x1f]*\S)?$")


class LogQuery(Target):
    hours: Literal[1, 24, 168, 720] = 24
    limit: Literal[50, 100, 500] = 100


class Subscription(Target):
    authorization: SecretStr
    threshold: int = Field(ge=60, le=100, default=75)
    autoStop: bool = False
    continuous: bool = False
    background: bool = False
    learn: bool = False


def request(config, folder, endpoint, params=None, payload=None):
    if payload is not None or endpoint not in ("RobotLogs","Releases","Jobs"):
        raise HTTPException(403,"This client connection is read only.")
    url = f"https://cloud.uipath.com/{config.organization}/{config.tenant}/orchestrator_/odata/{endpoint}"
    headers = {"Authorization": "Bearer " + config.token.get_secret_value(),
               "X-UIPATH-OrganizationUnitId": str(folder)}
    try:
        with httpx.Client(timeout=12, trust_env=False, follow_redirects=False) as client:
            response = client.get(url, headers=headers, params=params)
            response.raise_for_status()
            body = response.json()
            rows = body["value"]
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise ValueError
            return rows, bool(body.get("@odata.nextLink"))
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        reason = {401: "Check the token and its expiry.", 403: "Check folder permissions and token scopes.",
                  404: "Check organization, tenant and folder.", 429: "Rate limit reached. Retry later."}
        retry=exc.response.headers.get("Retry-After","")
        headers={"Retry-After":retry} if code==429 and retry.isdecimal() and len(retry)<9 else None
        raise HTTPException(502, f"UiPath returned {code}. " + reason.get(code, "Check the connection and query."),
                            headers=headers) from None
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "Cannot read UiPath data. Check the connection and tenant.") from None


def metadata(row):
    # Accept explicit fields and a narrow allowlist from the structured log envelope.
    raw=row.get("RawMessage")
    try:
        raw=json.loads(raw) if isinstance(raw,str) and len(raw)<=100000 else {}
    except (ValueError, RecursionError):
        raw={}
    raw=raw if isinstance(raw,dict) else {}
    result={}
    for key, names in {
        "version":("ProcessVersion","processVersion"),
        "activity":("ActivityName","activityName","activity"),
        "transaction":("TransactionId","transactionId","queueItemId"),
        "exceptionType":("ExceptionType","exceptionType"),
        "retry":("RetryNumber","retryNumber","retryCount"),
        "pending":("PendingCount","pendingCount")
    }.items():
        value=next((obj[name] for obj in (row,raw) for name in names if obj.get(name) is not None),None)
        if key in ("retry","pending"):
            if type(value) is int and 0<=value<=10**9:
                result[key]=value
        elif isinstance(value,str) and value.strip():
            result[key]=value.strip()[:100]
        elif key=="transaction" and type(value) is int:
            result[key]=str(value)[:80]
    for obj in (row,raw):
        key,minutes=obj.get("riqNode"),obj.get("riqDelayMinutes")
        if (isinstance(key,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,79}",key)
                and type(minutes) is int and 0<=minutes<=525600):
            result.update(node=key,delayMinutes=minutes)
            break
    # Business counters are opt-in custom fields, never inferred from log counts.
    keys=("riqSeq","riqElapsed","riqOutput","riqRejected")
    for obj in (row,raw):
        if all(type(obj.get(key)) is int for key in keys):
            seq,elapsed,output,rejected=(obj[k] for k in keys)
            if 1<=seq<=100000 and 1<=elapsed<=6048000 and 0<=output<=10**9 and 0<=rejected<=10**9:
                result["progress"]=dict(seq=seq,elapsed=elapsed,output=output,rejected=rejected)
            break
    return result


def read_logs(config, target, since, limit, offset=0, until=None):
    stamp = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    name = target.process.replace("'", "''")
    query = f"ProcessName eq '{name}' and TimeStamp ge {stamp}"
    if until:
        query += " and TimeStamp le " + until.isoformat().replace("+00:00","Z")
    params={"$filter":query,"$orderby":"TimeStamp desc,Id desc","$top":limit,"$skip":offset}
    if config.folderRead:
        # Elasticsearch-backed RobotLogs only accepts a restricted set of filters.
        params.update({"$filter":"TimeStamp gt "+stamp,"$orderby":"TimeStamp desc"})
    try:
        rows, more = request(config, target.folder, "RobotLogs", params)
    except HTTPException as exc:
        if not config.folderRead and "UiPath returned 400" in exc.detail:
            raise HTTPException(502,exc.detail+" If process filters are unsupported, review folder-wide reading in Client settings.") from None
        raise
    events = {}
    for row in rows[:limit]:
        if config.folderRead and row.get("ProcessName")!=target.process:
            continue
        if (row.get("ProcessName") != target.process or
                str(row.get("OrganizationUnitId", target.folder)) != str(target.folder)):
            raise HTTPException(502, "UiPath did not confirm the selected process and folder.")
        event = dict(time=str(row.get("TimeStamp") or "")[:50], level=str(row.get("Level") or "Unknown")[:40],
                     message=str(row.get("Message") or "")[:1000], job=str(row.get("JobKey") or "")[:64].lower())
        if config.folderRead and (event_time(event)<since or (until and event_time(event)>until)):
            continue
        event.update(metadata(row))
        # Some RobotLogs providers return Id=0. Preserve distinct simultaneous
        # events when the original log supplies a fingerprint.
        fingerprint = row.get("Fingerprint") or row.get("Id")
        if not fingerprint and isinstance(row.get("RawMessage"), str) and len(row["RawMessage"])<=100000:
            try:
                raw = json.loads(row["RawMessage"])
                if isinstance(raw, dict):
                    fingerprint = raw.get("fingerprint")
            except (ValueError, RecursionError):
                pass
        key = sha256(json.dumps([event["job"], fingerprint or event]).encode()).hexdigest()[:32]
        events[key] = dict(event, id=key)
    return list(events.values()), more or len(rows) >= limit, len(rows)


def event_time(event):
    try:
        stamp = datetime.fromisoformat(event["time"].replace("Z", "+00:00"))
        if stamp.tzinfo:
            return stamp
    except ValueError:
        pass
    return datetime.min.replace(tzinfo=timezone.utc)


def business_impact(entries, spec):
    if not spec or "progress" not in entries[-1]:
        return None
    samples=[]
    for e in entries[-13:]:
        if "progress" not in e:
            continue
        point=e["progress"]
        if samples:
            prev=samples[-1]
            if (point["seq"]!=prev["seq"]+1 or point["elapsed"]<=prev["elapsed"]
                    or point["output"]<prev["output"] or point["rejected"]<prev["rejected"]):
                return None
        samples.append(dict(**point, level=e["level"],message=e["message"],assessment={}))
    last=samples[-1]
    # A truncated window cannot establish when a target was reached.
    if last["elapsed"]>spec["seconds"] and last["output"]>=spec["target"]:
        return None
    if len(samples)<(3 if samples[0]["seq"]==1 else 4):
        return None
    estimate=forecast(spec,samples)
    return dict(output=last["output"],target=spec["target"],seconds=spec["seconds"],
                elapsed=last["elapsed"],miss=estimate["probability"],expected=estimate["expected"],
                threshold=spec["threshold"])


def forecasts(events, since, until, rules=None, spec=None):
    by_job = {}
    for event in sorted(reversed(events), key=event_time):
        if event["job"] and since <= event_time(event) <= until:
            by_job.setdefault(event["job"], []).append(event)
    scores = []
    for job, history in by_job.items():
        context=diagnose(history, rules)
        recent = evidence(history[-12:])[-4:]
        if len(recent) < 2:
            continue
        warnings, errors, retries, _ = log_features(recent)
        # Business exceptions require a client decision, even if a later entry is informational.
        context["businessException"]=any("business" in
            (e.get("exceptionType","")+" "+e["message"]).lower()
            and e["level"].lower() in ("error","fatal","critical") for e in recent)
        score=dict(job=job,context=context,impact=business_impact(history,spec),samples=len(recent),
                   warnings=warnings,retries=retries,errors=errors,latest=recent[-1]["time"])
        score.update(probability=None,version=history[-1].get("version",""))
        scores.append(score)
    return scores


async def scan(config, target, since, until, check):
    # Freeze the upper bound while paging. Never follow an upstream URL with credentials.
    events={}
    offset=0
    for _ in range(10):
        check()
        page, more, count=await run_in_threadpool(read_logs,config,target,since,500,offset,until)
        check()
        fresh={e["id"]:e for e in page if e["id"] not in events}
        events.update(fresh)
        if offset and page and not fresh:
            break
        if not more:
            return list(events.values()),False
        if not count or (not fresh and not config.folderRead):
            break
        offset+=count
    return list(events.values()),True


async def scan_backlog(config,target,since,cutoff,check):
    # A saturated scan may hide older records. Split bounded time windows and
    # deduplicate boundary timestamps. Keep cursor unchanged on any partial page.
    events,more=await scan(config,target,since,cutoff,check)
    if not more or len(events)<5000:
        return events,more
    pending=[(since,cutoff)]
    found={e["id"]:e for e in events}
    for _ in range(3):
        if not pending or len(found)>=10000:
            break
        lo,hi=pending.pop()
        if (hi-lo).total_seconds()<2:
            return list(found.values()),True
        mid=lo+(hi-lo)/2
        for start,end in ((lo,mid),(mid,hi)):
            part,partial=await scan(config,target,start,end,check)
            found.update((e["id"],e) for e in part)
            if partial:
                pending.append((start,end))
    return sorted(found.values(),key=event_time,reverse=True)[:10000],bool(pending) or len(found)>10000


def lookup_job(config, target, key):
    if not JOB_KEY.fullmatch(key):
        return None
    rows, more = request(config, target.folder, "Jobs", {
        "$filter": f"Key eq {key}", "$expand": "Release", "$top": 2})
    if len(rows) != 1 or more:
        return None
    row = rows[0]
    release = row.get("Release")
    if (str(row.get("Key")).lower() != key or not isinstance(release, dict) or
            release.get("ProcessKey") != target.process or
            str(row.get("OrganizationUnitId", target.folder)) != str(target.folder) or
            type(row.get("Id")) is not int or row["Id"] < 1):
        return None
    return row


def register_logs(app, db, session):
    app.state.collectors=set()
    owners={}  # A client can stop its own unattended feed after closing a tab.

    async def cancel_feed(auth):
        feed=auth[1].pop("collector",None)
        if feed:
            await feed.cancel()

    @app.delete(ROOT+"collector")
    async def stop_collector(auth=Depends(session)):
        feed=owners.get(auth[0])
        if feed:
            await feed.cancel()
        return settings(auth)

    def configured(auth=Depends(session)):
        owner, state = auth
        config = state.get("cloud")
        if not config:
            raise HTTPException(409, "Connect UiPath in Client settings first.")
        return owner, config

    def profile_owner(connection=Depends(configured)):
        return history.space(*connection)

    register_profiles(app,db,profile_owner)
    history.register(app,db,configured)

    def settings(auth):
        owner, state = auth
        config = state.get("cloud")
        current=state.get("collector")
        active=owners.get(owner)
        other=active is not None and active is not current
        if not config:
            return {"connected": False, "targets": [], "otherCollector":other}
        targets=list(db.data.targets.find({"client":history.space(owner,config)},{"folder":1,"process":1,"logName":1,"_id":0}).sort("process"))
        return dict(connected=True, organization=config.organization, tenant=config.tenant,
                    clientReadOnly=config.clientReadOnly,folderRead=config.folderRead,gemini=bool(config.geminiKey),
                    collector=current.info() if current else None, otherCollector=other,
                    targets=[dict(t) for t in targets])

    @app.get(ROOT+"settings")
    def status(auth=Depends(session)):
        return settings(auth)

    @app.post(ROOT+"settings")
    async def connect(config: ClientConnection, auth=Depends(session)):
        if config.geminiKey and not re.fullmatch(r"[A-Za-z0-9_.-]+",config.geminiKey.get_secret_value()):
            raise HTTPException(422,"Check the Gemini API key.")
        key = config.token.get_secret_value()
        if not key.isascii() or not key.isprintable() or " " in key:
            raise HTTPException(422, "Paste the token without the Bearer prefix.")
        await cancel_feed(auth)
        auth[1]["cloud"] = config
        profile = settings(auth)
        for item in profile["targets"]:
            if item.get("logName"):
                config._agent_names.setdefault(item["folder"], {})[item["process"]] = item["logName"]
        return profile

    @app.delete(ROOT+"settings")
    async def disconnect(auth=Depends(session)):
        await cancel_feed(auth)
        auth[1].pop("cloud", None)
        return settings(auth)

    @app.post(ROOT+"targets/{operation}")
    def save(operation: Literal["add", "remove"], target: Target, auth=Depends(session)):
        owner, config = configured(auth)
        query=dict(client=history.space(owner,config),folder=target.folder,process=target.process)
        if operation=="add":
            name = config.log_target(target).process
            update = {"$set":{"logName":name}} if name != target.process else {"$unset":{"logName":""}}
            db.data.targets.update_one(query,update,upsert=True)
        else:
            db.data.targets.delete_one(query)
        return settings(auth)

    @app.post(ROOT+"processes")
    def processes(target: Folder, connection=Depends(configured)):
        owner, config = connection
        options = {}
        for page in range(10):
            rows, more = request(config, target.folder, "Releases",
                                 {"$top": 100, "$skip": page*100, "$orderby": "Id asc"})
            for row in rows:
                key = row.get("ProcessKey")
                if (isinstance(key, str) and key and
                        str(row.get("OrganizationUnitId",target.folder)) == str(target.folder)):
                    name = row.get("Name")
                    options[key] = name.strip() if isinstance(name,str) and name.strip() else key
            if not more and len(rows) < 100:
                break
        else:
            more = True
        # Agent packages use a qualified key but emit the release name in RobotLogs.
        # Ordinary packages keep their existing ProcessName, even when renamed.
        aliases = config._agent_names.get(target.folder, {}).copy()
        for key, name in options.items():
            if ".agent." in key.casefold() and name != key and len(name) <= 256 and not re.search(r"[\x00-\x1f]", name):
                aliases[key] = name
            else:
                aliases.pop(key, None)
        config._agent_names[target.folder] = aliases
        # Refresh existing shortcuts too, including those saved before name discovery.
        scope = dict(client=history.space(owner,config),folder=target.folder)
        for saved in db.data.targets.find(scope):
            key = saved["process"]
            if key in options and aliases.get(key) != saved.get("logName"):
                update = {"$set":{"logName":aliases[key]}} if key in aliases else {"$unset":{"logName":""}}
                db.data.targets.update_one({"_id":saved["_id"]},update)
        return {"processes": [{"key": k, "name": v, "logName": aliases.get(k,k)}
                              for k, v in sorted(options.items())], "more": more}

    @app.post(ROOT+"logs")
    def logs(query: LogQuery, connection=Depends(configured)):
        owner, config = connection
        end = datetime.now(timezone.utc)
        since = end - timedelta(hours=query.hours)
        log_target = config.log_target(query)
        events, more, _ = read_logs(config, log_target, since, query.limit)
        rules,spec=history.profile_for(db,history.space(owner,config),query)
        scores=forecasts(events,since,end,rules,spec if not more else None)
        history.archive(db,history.partition(owner,config,query),events,None)
        history.record(db,owner,config,query,events,scores,more,False)
        return dict(events=events,more=more,scores=scores,model=API_MODEL,time=now(),logName=log_target.process,
                    clientReadOnly=config.clientReadOnly)

    @app.post(ROOT+"archive")
    def archived(target: Target, connection=Depends(configured)):
        owner,config=connection
        scope=history.partition(owner,config,target)
        view=history.archive_view(db,scope)
        view["validation"]=history.api_results(db,scope)
        view["checks"]=history.recent_checks(db,scope)
        return view

    @app.websocket(ROOT+"live")
    async def live(ws: WebSocket):
        if ws.headers.get("origin") != "http://" + ws.headers.get("host", ""):
            await ws.close(code=1008)
            return
        await ws.accept()
        try:
            data = await asyncio.wait_for(ws.receive_text(), 10)
            if len(data) > 4096:
                raise ValueError
            target = Subscription.model_validate_json(data)
            auth = target.authorization.get_secret_value()
            owner, config = configured(session(auth))

            if target.autoStop:
                raise HTTPException(403,"Client logs are read only. Automatic stops are disabled.")

            def check():
                current, active = configured(session(auth))
                if current != owner or active is not config:
                    raise HTTPException(409, "Settings changed. Start tracking again.")

            async def collect(send):
                started = datetime.now(timezone.utc)
                log_target = config.log_target(target)
                seen = set()
                scope = history.partition(owner,config,target)
                cursor = await run_in_threadpool(history.load_cursor,db,scope)
                backfill_limited = bool(cursor and cursor<started-timedelta(hours=24))
                cursor = max(cursor or started,started-timedelta(hours=24))
                failures = 0
                last_saved = last_lookup = -100
                learning = ""
                prefer_new = False
                while True:
                    check()
                    cycle = time.monotonic()
                    cutoff = datetime.now(timezone.utc)
                    # Replay from the last complete scan. Overlap catches late arrivals.
                    since = cursor-timedelta(minutes=2)
                    try:
                        events,more=await scan_backlog(config,log_target,since,cutoff,check)
                    except HTTPException as exc:
                        if (exc.status_code!=502 or "did not confirm" in exc.detail or
                                any(str(code) in exc.detail for code in (400,401,403,404))):
                            raise
                        failures+=1
                        wait=min(60,2**min(failures,6))
                        if "429" in exc.detail:
                            wait=max(wait,30,int((exc.headers or {}).get("Retry-After","0")))
                        await send(dict(events=[],scores=[],more=True,model=API_MODEL,time=now(),
                                        clientReadOnly=config.clientReadOnly,
                                        warning=f"{exc.detail} Retrying in {wait}s. No automatic stops."))
                        await asyncio.sleep(wait)
                        continue
                    failures=0
                    end = datetime.now(timezone.utc)
                    rules,spec=await run_in_threadpool(history.profile_for,db,
                        history.space(owner,config),target)
                    window=max(started,end-timedelta(minutes=2))
                    scores=await run_in_threadpool(forecasts,events,window,end,rules,
                                                   spec if not more else None)
                    scored={s["job"] for s in scores}
                    reviews=[]
                    for event in events:
                        if (event["job"] and event["job"] not in scored and
                                window<=event_time(event)<=end):
                            context=diagnose([event],rules)
                            if context["review"]:
                                reviews.append(dict(job=event["job"],context=context))
                    updates=[e for e in events if e["id"] not in seen]
                    seen={e["id"] for e in events}
                    if not more:
                        cursor=cutoff
                    check()
                    save_cycle=bool(updates) or cycle-last_saved>=15
                    if save_cycle:
                        await run_in_threadpool(history.archive,db,scope,updates,None if more else cutoff)
                        last_saved=cycle
                    validation=await run_in_threadpool(history.api_results,db,scope,scores,not more)
                    if save_cycle or any(s.get("probability") is not None for s in scores):
                        await run_in_threadpool(history.record,db,owner,config,target,updates,scores,more)
                    scores.sort(key=lambda s: -1 if s["probability"] is None else s["probability"],reverse=True)
                    check()
                    packet=dict(events=updates, more=more, scores=scores, model=API_MODEL, time=now(),
                                logName=log_target.process,
                                validation=validation,clientReadOnly=config.clientReadOnly,
                                limited=backfill_limited, learning=learning, rules=bool(rules),
                                reviews=reviews[:100])
                    await send(packet)
                    if not more and cycle-last_lookup>=5:
                        last_lookup=cycle
                        eligible=[s for s in scores if JOB_KEY.fullmatch(s["job"])]
                        item=await run_in_threadpool(history.next_observation,db,scope,eligible,rules,prefer_new)
                        if item:
                            # Alternate new observations and rechecks under sustained load.
                            prefer_new=not item[2]
                            check()
                            try:
                                row=await run_in_threadpool(lookup_job,config,target,item[0])
                                check()
                                await run_in_threadpool(history.observed,db,scope,item,row,
                                                        target.threshold)
                                learning="Checking matched job outcomes."
                            except HTTPException as exc:
                                learning="Outcome check unavailable. "+exc.detail
                                last_lookup=cycle+55
                    if more:
                        await asyncio.sleep(3)
                    elif target.background or not target.continuous:
                        await asyncio.sleep(max(0, INTERVAL - (time.monotonic() - cycle)))

            state=session(auth)[1]
            if target.background:
                feed=state.get("collector")
                if feed and feed.spec!=target.model_dump(exclude={"authorization"}):
                    raise HTTPException(409,"Stop the active background collector before changing its settings.")
                if not feed:
                    if owner in owners:
                        raise HTTPException(409,"This client already has a background collector. Stop it first.")
                    feed=Feed(config,target)
                    state["collector"]=feed
                    owners[owner]=feed

                    async def background():
                        try:
                            await collect(feed.publish)
                        except HTTPException as exc:
                            await feed.publish({"error":str(exc.detail)})
                        except Exception:
                            await feed.publish({"error":"Collection interrupted. Check the connection and restart."})
                        finally:
                            if owners.get(owner) is feed:
                                owners.pop(owner,None)
                            if state.get("collector") is feed:
                                state.pop("collector",None)

                    feed.task=asyncio.create_task(background())
                    app.state.collectors.add(feed.task)
                    feed.task.add_done_callback(app.state.collectors.discard)
                task=asyncio.create_task(feed.follow(ws,check))
            else:
                if owner in owners:
                    raise HTTPException(409,"Stop background collection before starting a foreground feed.")
                task=asyncio.create_task(collect(ws.send_json))
            closed = asyncio.create_task(ws.receive())
            try:
                done, _ = await asyncio.wait([task, closed], return_when=asyncio.FIRST_COMPLETED)
                if closed in done:
                    return
                await task
            finally:
                task.cancel()
                closed.cancel()
                await asyncio.gather(task, closed, return_exceptions=True)
        except (WebSocketDisconnect, asyncio.CancelledError):
            return
        except (ValueError, asyncio.TimeoutError, KeyError):
            await ws.send_json({"error": "Invalid live monitoring request."})
        except HTTPException as exc:
            await ws.send_json({"error": exc.detail})
        await ws.close()
