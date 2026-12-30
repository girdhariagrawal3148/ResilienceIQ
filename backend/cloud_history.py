"""Bounded local observations, partitioned by client, data source and target."""
from collections import Counter
from hashlib import sha256
import json


MIN_MATCHES = 20
API_MODEL = "Observed outcomes v1"


def fingerprint(fields):
    return sha256(json.dumps(fields,sort_keys=True).encode()).hexdigest()


def partition(owner, config, target):
    fields=[owner,config.organization,config.tenant,target.folder,target.process]
    return fingerprint(["client-api",*fields])


def cohort(score, rules):
    context=score["context"]
    fields=[rules,context["activity"],context["cause"],context["status"],
            context["review"],min(2,score["errors"]),bool(score["warnings"])]
    if "version" in score:
        fields.extend([API_MODEL,bool(score["retries"]),score["version"]])
    return fingerprint(fields)


def interval(faults, n):
    """Wilson interval for the observed proportion, conditional on the sample."""
    p=faults/n
    z=1.96
    center=p+z*z/(2*n)
    width=z*((p*(1-p)+z*z/(4*n))/n)**0.5
    return [round(100*(center+sign*width)/(1+z*z/n),1) for sign in (-1,1)]


def evaluate(rows,scores,complete):
    by_job={r.job:r for r in rows}
    for score in scores:
        row=by_job.get(score["job"])
        score["probability"]=None
        if not row:
            continue
        score.update(outcome=row.outcome or "Awaiting final state", checked=row.checked)
        if row.matches is None:
            continue
        score.update(matches=row.matches,observedFaults=row.faults,observed=row.observed,
                     forecastThreshold=row.threshold)
        if complete and not row.outcome and row.matches>=MIN_MATCHES:
            score.update(probability=round(100*row.faults/row.matches,1),
                         interval=interval(row.faults,row.matches))
    counts=Counter(r.outcome for r in rows)
    verified=counts["Successful"]+counts["Faulted"]
    hits=false_alarms=misses=total=0
    loss=baseline=0.
    for row in rows:
        if row.outcome not in ("Faulted","Successful") or (row.matches or 0)<MIN_MATCHES:
            continue
        p=row.faults/row.matches
        alarm=round(100*p,1)>=row.threshold
        fault=row.outcome=="Faulted"
        total+=1
        hits+=int(alarm and fault)
        false_alarms+=int(alarm and not fault)
        misses+=int(not alarm and fault)
        loss+=(p-fault)**2
        baseline+=(row.baseline-fault)**2
    return dict(minimum=MIN_MATCHES,verified=verified,faults=counts["Faulted"],pending=counts[None],
                excluded=counts["Excluded"]+counts["Stopped"],tested=total,hits=hits,
                falseAlarms=false_alarms,missed=misses,
                brier=round(loss/total,4) if total else None,
                baseline=round(baseline/total,4) if total else None)
