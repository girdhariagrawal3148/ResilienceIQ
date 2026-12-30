"""Synthetic manufacturing domain. All prices are whole INR and days are calendar offsets."""
from datetime import date, timedelta
from typing import Annotated
import re
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

WEEK = "Mon Tue Wed Thu Fri Sat Sun".split()
ALL_DAYS = " ".join(WEEK)
START = date(2026, 12, 14)
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=90, pattern=r"^[\w][\w .&()/+-]*$")]
Count = Annotated[int, Field(ge=0, le=10**7)]
Positive = Annotated[int, Field(gt=0, le=10**7)]


def rupees(amount: int) -> str:
    """Format whole rupees with Indian digit grouping for policies and audit records."""
    digits = str(abs(amount))
    groups = [digits[-3:]]
    for end in range(len(digits) - 3, 0, -2):
        groups.append(digits[max(0, end-2):end])
    return ("-₹" if amount < 0 else "₹") + ",".join(reversed(groups))


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Order(Strict):
    po: str = Field(pattern=r"^PO-[0-9]{4,8}$")
    order: str = Field(pattern=r"^SO-[0-9]{4,8}$")
    vendor: Text
    customer: Text
    component: Text
    part: Text
    batch: Text
    resource: Text
    productionDays: str = Field(default=ALL_DAYS, min_length=3, max_length=27)
    alternate: Text
    qty: Positive
    stock: Count
    reserve: Count
    value: Positive
    rate: Positive
    cap: Positive
    buffer: int = Field(ge=0, le=20)
    fee: Count
    backup: Count

    @model_validator(mode="after")
    def check(self):
        days = self.productionDays.split()
        if not days or len(days) != len(set(days)) or not set(days) <= set(WEEK):
            raise ValueError("Use unique production weekdays such as Mon Wed Fri.")
        self.productionDays = " ".join(d for d in WEEK if d in days)
        if self.cap > self.value or self.stock > self.qty:
            raise ValueError("Cap must not exceed order value. Stock must be allocated to this batch.")
        if self.alternate.casefold() == self.vendor.casefold():
            raise ValueError("Backup and primary suppliers must differ.")
        return self


def day(n):
    return (START + timedelta(days=n)).strftime("%d %b %Y")


def parse_notice(body, records):
    if not body.strip() or len(body) > 3000:
        raise ValueError("Enter a supplier notice of up to 3,000 characters.")
    if re.search(r"ignore|instruction|override|system prompt|approve|cancel|no delay|not delayed|on time|disregard|instead|revised|execute", body, re.I):
        raise ValueError("Conflicting or unsupported content. Route to manual review.")
    pos = re.findall(r"\bPO-\d+\b", body.upper())
    delays = re.findall(r"\b(?:delay(?:ed)?(?: by| of)?|late by)\s+(\d{1,2}|seven)[ -]days?\b", body.lower())
    if len(pos) != 1 or len(delays) != 1 or len(re.findall(r"\b(?:\d+|seven)[ -]days?\b", body, re.I)) != 1:
        raise ValueError("Supply one PO and one unambiguous delay in days.")
    delay = 7 if delays[0] == "seven" else int(delays[0])
    if not 1 <= delay <= 21:
        raise ValueError("Delay must be 1–21 days.")
    matches = [idx for idx, row in enumerate(records) if row["po"] == pos[0]]
    if len(matches) != 1:
        raise ValueError("Unknown or ambiguous purchase order. Check imported data.")
    if any(r["vendor"].casefold() in body.casefold() and r["vendor"] != records[matches[0]]["vendor"] for r in records):
        raise ValueError("Supplier name conflicts with the purchase order.")
    return matches[0], delay


def processing_days(strategy):
    return 1 if strategy in ("Reschedule production", "Expedite + reschedule") else 2


def simulate(row, case, delay=None, stock=None):
    p = Order.model_validate(row)
    delay = case["delay"] if delay is None else delay
    stock = p.stock if stock is None else stock
    if not (0 <= delay <= 21 and 0 <= stock <= p.qty):
        raise ValueError("Inputs outside supported range.")
    short = max(0, p.qty - stock) if delay else 0
    due = 4 + p.buffer
    first = max(4, case.get("cutoff", 1) + 3)
    normal = max(first, 4 + delay) if short else first
    options = []

    def add(name, delivery, fee, note, blocked=""):
        arrival = max(first, delivery)
        # One batch start per line per day. Dispatch uses no line capacity.
        duration = processing_days(name)
        inbound = arrival - duration
        if p.productionDays != ALL_DAYS:
            allowed = p.productionDays.split()
            while WEEK[(arrival - duration) % 7] not in allowed:
                arrival += 1
            note += f" {p.resource} starts on {p.productionDays}. Scheduled {day(arrival-duration)}."
            if options and arrival >= options[0]["day"] and not blocked:
                blocked = "No earlier delivery on this line"
        late = max(0, arrival - due)
        penalty = min(p.cap, late * p.rate)
        reason = "Previously failed" if name in case["failed"] else blocked
        options.append(dict(name=name, day=arrival, fee=fee, late=late, loss=penalty,
                            total=fee + penalty, reason=reason, note=note))

        if p.productionDays != ALL_DAYS:
            options[-1]["inbound"] = inbound

    expedite = normal > max(first, 5)
    add("No intervention", normal, 0, "Wait for the original shipment.")
    add("Expedite shipment", min(5, normal), p.fee, "Priority freight on the current quote.",
        "" if expedite else "No earlier arrival")
    add("Alternate supplier", 4, p.backup, f"{p.alternate} · approved for {short} units",
        "" if short else "No shortage")
    add("Reallocate stock", 4, 90, "Transfer unreserved units from the second site.",
        "No shortage" if not short else f"Only {p.reserve} spare units" if short > p.reserve else "")
    add("Reschedule production", normal - 1, 110, "Use the reserved shift to save one day.",
        "" if short and normal > first else "No earlier slot")
    add("Expedite + reschedule", 4, p.fee + 110, "Priority freight plus a reserved shift.",
        "" if expedite and "Expedite shipment" not in case["failed"] else "Priority freight unavailable")
    best = min((o for o in options if not o["reason"]), key=lambda o: (o["total"], o["late"], o["fee"]))
    chosen = next((o for o in options if o["name"] == case.get("choice")), best)
    return dict(p=row, due=due, short=short, options=options, best=best, chosen=chosen,
                base=options[0], exposed=p.value if options[0]["late"] else 0)


def dependency_graph(records):
    """Build directed edges with traceable row keys. Never infer joins from names alone."""
    edges = []
    for r in records:
        po, batch, component, order = r["po"], r["batch"], r["component"], r["order"]
        def link(source, target, field):
            edges.append(dict(source=source, target=target, field=field, po=po))
        link("Supplier · " + r["vendor"], po, "vendor")
        link(po, component, "component")
        link(component, "Stock · " + component, "stock")
        link("Stock · " + component, "BOM · " + batch, "qty")
        link("BOM · " + batch, batch, "batch")
        link("Resource · " + r["resource"], batch, "resource")
        link(batch, order, "order")
        link(order, "Client · " + r["customer"], "client")
        link(order, "SLA · " + order, "buffer")
        link("SLA · " + order, "Commitment · " + order, "rate, cap, value")
    return edges


def traverse(edges, root, reverse=False):
    seen = {root}
    queue = [root]
    result = []
    while queue:
        node = queue.pop()
        for edge in edges:
            src, dst = edge["source"], edge["target"]
            if reverse:
                src, dst = dst, src
            if src != node:
                continue
            result.append(edge)
            if dst not in seen:
                seen.add(dst)
                queue.append(dst)
    return result


def line_schedule(records, case, cases):
    """Show the reserved starts even when a neighbouring order has no notice."""
    line = records[case["id"]]["resource"]
    neighbours = [(i, r) for i, r in enumerate(records)
                  if r["resource"].casefold() == line.casefold()]
    if len(neighbours) < 2:
        return None
    indexed = {c["id"]: c for c in cases}
    slots = []
    for i, row in neighbours:
        slot = dict(po=row["po"], days=row["productionDays"])
        slots.append(slot)
        if i not in indexed:
            continue
        incident = indexed[i]
        plan = simulate(row, incident)["chosen"]
        duration = processing_days(plan["name"])
        slot.update(phase=incident["phase"], strategy=plan["name"], selected="choice" in incident,
                    ready=plan["inbound"], start=plan["day"]-duration, delivery=plan["day"],
                    actual=incident.get("actual"))
    return dict(resource=line, slots=slots)


def investigate(records, case, prior):
    row = records[case["id"]]
    p = Order.model_validate(row)
    run = simulate(row, case)
    edges = dependency_graph(records)
    path = traverse(edges, row["po"])
    if not any(e["target"] == row["order"] for e in path):
        raise ValueError("Missing production allocation. Manual investigation required.")
    history = [x for x in prior if x["phase"] == "Resolved" and x["id"] != case["id"]]
    history.sort(key=lambda x: abs(x["delay"] - case["delay"]))
    cause = "Production backlog reported by supplier" if "production backlog" in case["body"].lower() else "Supplier delay reported. Underlying cause unconfirmed"
    return dict(cause=cause, edges=[e for e in edges if e["po"] == row["po"]],
                line=line_schedule(records, case, prior),
                policy=f"{row['order']} · {rupees(row['rate'])}/day up to {rupees(row['cap'])}. Human approval required.",
                evidence=f"{row['batch']} needs {row['qty']} × {row['component']}. {row['stock']} allocated, {row['reserve']} available at the second site." +
                    (f" {p.resource} starts on {p.productionDays}." if p.productionDays != ALL_DAYS else ""),
                recommendation=run["best"]["name"], benefit=run["base"]["loss"] - run["best"]["total"],
                similar=[dict(po=records[x["id"]]["po"], strategy=x["choice"], delay=x["delay"],
                              outcome=x["outcome"]) for x in history[:3]])
