"""Client-owned reviews generated exclusively from Orchestrator observations."""
from collections import defaultdict
import json

import httpx
from fastapi import HTTPException
from pydantic import Field

from .cloud_history import fingerprint
from .domain import Strict
from .process_context import signal, diagnose

ROOT="/api/v1/orchestrator/"
GEMINI_MODEL="gemini-3.5-flash-lite"


def space(owner, config):
    return "api:"+fingerprint([owner,config.organization,config.tenant])


def collect_flags(events,scores,partial,live,emit):
    from .cloud_logs import event_time
    from datetime import timezone
    groups=defaultdict(list)
    for event in events:
        if event_time(event).year>1:
            groups[event["job"]].append(event)
    for key,entries in groups.items():
        failures=[e for e in entries if e["level"].lower() in ("fatal","critical","error")
                  or signal(e)=="Exhausted"]
        if not failures:
            continue
        last=max(failures,key=event_time)
        level=last["level"].lower()
        stamp=event_time(last).astimezone(timezone.utc).isoformat()
        context=diagnose([last])
        reason="Retries exhausted" if signal(last)=="Exhausted" else "Job log error"
        facts=dict(level=level if level in ("error","critical","fatal") else "other",
                   retry=signal(last),errorsInScan=len(failures),partial=partial,
                   source="live" if live else "history")
        if context["cause"]:
            facts["possibleCause"]=context["cause"]
        emit(key,stamp,reason if key else "Error without a job key",facts)
    for s in scores:
        context=s["context"]
        stamp=event_time({"time":s["latest"]}).astimezone(timezone.utc).isoformat()
        if context["review"] and (context["critical"] or context["status"]=="Exhausted"):
            emit(s["job"],stamp,"Critical step warning" if context["critical"] else "Retries exhausted",
                 dict(errors=s["errors"],warnings=s["warnings"],retry=context["status"],partial=partial))
        p=s.get("probability")
        if live and p is not None and not partial and p>=s["forecastThreshold"]:
            emit(s["job"],s["observed"],"Initial fault rate above threshold",
                 dict(rate=p,threshold=s["forecastThreshold"],matches=s["matches"],faults=s["observedFaults"]))
        impact=s.get("impact")
        if live and impact and impact["miss"] is not None and impact["miss"]*100>=impact["threshold"]:
            emit(s["job"],stamp,"Deadline at risk",
                 dict(missPercent=round(100*impact["miss"],1),threshold=impact["threshold"],
                      completed=impact["output"],target=impact["target"]))


class Review(Strict):
    version: str=Field(pattern=r"^[0-9a-f]{24}$")


class Decision(Review):
    decision: str=Field(pattern=r"^(Acknowledged|Investigating|Continue monitoring)$")


def explain(key,reason,facts):
    # Only server-generated categories, counts and flags. No client text, logs or identifiers.
    prompt=("Explain this Orchestrator observation in plain business language in up to 80 words. "
            "State what was observed, what remains unknown and one safe manual check. "
            "Never invent figures, causes, job outcomes or instructions to stop or retry. "
            "Do not estimate a new probability. "+json.dumps(dict(reason=reason,evidence=facts)))
    try:
        with httpx.Client(timeout=18,trust_env=False,follow_redirects=False) as client:
            result=client.post("https://generativelanguage.googleapis.com/v1beta/models/"+GEMINI_MODEL+":generateContent",
                headers={"x-goog-api-key":key.get_secret_value()},
                json={"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"maxOutputTokens":1024}})
            result.raise_for_status()
            candidate=result.json()["candidates"][0]
            message=" ".join(p["text"] for p in candidate["content"]["parts"] if not p.get("thought")).strip()
            if not message or candidate.get("finishReason")!="STOP":
                raise ValueError
            return {"text":message[:1500],"model":GEMINI_MODEL}
    except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError,AttributeError):
        raise HTTPException(502,"Gemini could not provide an explanation. Check the key, quota and model access.") from None
