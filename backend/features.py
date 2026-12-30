"""Features available at prediction time, without future outcome or job identifiers."""
from math import exp
import re

FEATURES = ("Slow output", "Falling throughput", "Rejected items", "Warning logs",
            "Error logs", "Retry or timeout", "Output stall")


def extract(spec, events):
    latest = events[-4:]
    baseline = events[-5] if len(events)>4 else None
    count, elapsed = (baseline["output"],baseline["elapsed"]) if baseline else (0,0)
    rates = []
    for e in latest:
        rates.append((e["output"]-count)/(e["elapsed"]-elapsed)*spec["seconds"]/spec["target"])
        count, elapsed = e["output"], e["elapsed"]
    invalid = latest[-1]["rejected"] - (baseline["rejected"] if baseline else 0)
    produced = count - (baseline["output"] if baseline else 0)
    return (max(0, 1-sum(rates)/len(rates)),
            min(1, max(0, rates[0]-rates[-1])),
            min(1, 5*invalid/max(1,invalid+produced)),
            sum(e["level"]=="Warn" for e in latest)/len(latest),
            float(any(e["level"]=="Error" for e in latest)),
            float(any(re.search(r"retry|timeout|throttl",e["message"],re.I) for e in latest)),
            float(len(rates)>=2 and max(rates[-2:])==0))


def logistic(value):
    return 1/(1+exp(-max(-40,min(40,value))))


def predict(spec, events):
    from .fault_model import BIAS, WEIGHTS, VERSION
    values = extract(spec, events)
    terms = [v*w for v,w in zip(values, WEIGHTS, strict=True)]
    ranked = sorted(zip(terms,FEATURES),reverse=True)
    return dict(version=VERSION, probability=round(logistic(BIAS+sum(terms)),6),
                inputs=dict(zip(FEATURES, (round(v, 4) for v in values))),
                drivers=[name for term,name in ranked if term>0.05][:3])


def log_features(events):
    """RobotLogs has no validated output, elapsed-time or rejection counters."""
    recent = events[-4:]
    return (sum(e["level"].lower() in ("warn", "warning") for e in recent),
            sum(e["level"].lower() in ("error", "fatal", "critical") for e in recent),
            sum(bool(re.search(r"retry|timeout|throttl", e["message"], re.I)) for e in recent),
            len(recent))


def log_risk(events):
    from .log_model import BIAS, WEIGHTS
    features = log_features(events)
    return round(100 * logistic(BIAS + sum(a*b for a,b in zip(features, WEIGHTS, strict=True))), 1)
