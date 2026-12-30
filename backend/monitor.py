import random
import re
from .process_context import evidence


def forecast(spec, samples):
    last = samples[-1]
    reasons, advice = [], []
    recent = evidence(samples[-5:])
    if any(e["level"] == "Error" for e in recent):
        reasons.append("Recent error")
        advice.append("Checkpoint the batch and inspect the failing activity before retrying.")
    if any(e["level"] == "Warn" or re.search(r"timeout|retry|throttl", e["message"], re.I)
           for e in recent):
        reasons.append("Retry or warning")
        advice.append("Check dependency latency and use bounded backoff on safe reads.")
    if last["rejected"] > (recent[0]["rejected"] if len(recent)>1 else 0):
        reasons.append("Rejected output")
        advice.append("Quarantine invalid rows and verify field mappings against the input schema.")

    rates = []
    t = count = 0
    for sample in samples:
        if t or sample["seq"] == 1:
            rates.append((sample["output"] - count) / (sample["elapsed"] - t))
        t, count = sample["elapsed"], sample["output"]
    remaining = spec["seconds"] - t
    needed = spec["target"] - count
    probability = None
    if len(rates) >= 3 and max(rates[-3:]) == 0:
        reasons.append("Output stalled")
        advice.append("Check the queue and worker heartbeat. Save the checkpoint before stopping.")
    achieved = needed <= 0 and remaining >= 0
    if len(samples)>1 and samples[-2]["assessment"].get("achieved"):
        achieved = True
    if achieved:
        probability = 0
    elif remaining <= 0:
        probability = 1
    elif len(rates) >= 3:
        # Resample recent interval rates, weighting newer intervals more heavily.
        rng = random.Random(42)
        weights = [0.75**i for i in reversed(range(len(rates)))]
        steps = max(1, min(30, round(remaining / ((t-samples[0]["elapsed"])/(len(samples)-1)))))
        misses = sum(sum(rng.choices(rates, weights, k=steps))*remaining < needed*steps
                     for _ in range(500))
        probability = misses / 500
        if rates[-1] < rates[-2] < rates[-3]:
            reasons.append("Throughput falling")
            advice.append("Compare recent activity durations and reduce concurrent requests.")
    if probability is not None and probability*100 >= spec["threshold"]:
        reasons.append("Deadline at risk" if remaining > 0 else "Below target at checkpoint")
        advice.append("Pause new intake and review capacity or split the remaining batch.")
    return dict(achieved=achieved, probability=probability, reasons=reasons, advice=advice,
                expected=None if probability is None else round(probability*spec["loss"], 2))
