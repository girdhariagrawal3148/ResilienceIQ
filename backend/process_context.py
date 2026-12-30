"""Local, reviewable process rules. Document text is never executed."""
import io
import re
import zipfile
from xml.etree import ElementTree
from pydantic import Field
from .domain import Strict, Text


class Rules(Strict):
    steps: list[Text] = Field(default_factory=list, max_length=40)
    critical: list[Text] = Field(default_factory=list, max_length=20)
    maxRetries: int | None = Field(default=None, ge=0, le=100)
    recovery: str = Field(default="", max_length=300, pattern=r"^[^\r\n]*$")


def document_text(name, raw):
    if name.endswith(".docx"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            part = z.getinfo("word/document.xml")
            if part.file_size > 2000000:
                raise ValueError
            xml = z.read(part)
            if b"<!" in xml or b"\x00" in xml:
                raise ValueError
            root = ElementTree.fromstring(xml)
            return "\n".join("".join(t.text or "" for t in p.findall(".//{*}t"))
                             for p in root.findall(".//{*}p"))
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted or len(reader.pages)>30:
            raise ValueError
        return "\n".join((page.extract_text() or "")[:20000] for page in reader.pages)
    return raw.decode("utf-8-sig")


def suggestions(name, raw):
    # A scanned, malformed or unsupported file stays available as an attachment.
    try:
        text = document_text(name, raw)
    except Exception:
        return {"notice":"Could not read text. Enter the process rules manually."}
    rules = {"steps":[], "critical":[]}
    fields = {}
    conflicts = set()
    for line in text[:120000].splitlines():
        line = line.strip(" \t#*-").replace("**","")[:500]
        match = re.fullmatch(r"([\w %]+?)\s*[:=-]\s*(.+)", line)
        if not match:
            continue
        key, value = match[1].lower().strip(), match[2].strip()
        if re.fullmatch(r"(critical )?(steps?|activit(?:y|ies))(\s+\d+)?", key):
            dest = "critical" if key.startswith("critical") else "steps"
            for step in re.split(r"\s*(?:,|→|->|\|)\s*",value):
                if (len(rules[dest]) < (20 if dest=="critical" else 40)
                        and re.fullmatch(r"[\w][\w .&()/+-]{0,89}",step) and step not in rules[dest]):
                    rules[dest].append(step)
            continue
        if key in ("recovery", "recovery action", "recovery procedure"):
            rules["recovery"] = value[:300]
            continue
        numeric = re.fullmatch(r"(?:₹|inr\s*)?([\d,]+)\s*(seconds?|s|minutes?|min|hours?|h|%)?",
                               value, re.I)
        if not numeric or not numeric[1].replace(",","").isdigit():
            continue
        number = int(numeric[1].replace(",",""))
        unit = (numeric[2] or "").lower()
        if key in ("sla","deadline","deadline in seconds","sla seconds"):
            if not unit and "seconds" not in key:
                continue
            if unit=="%":
                continue
            number *= 3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1
            field, lo, hi = "seconds", 10, 604800
        elif key in ("retry limit","max retries","maximum retries","retries") and not unit:
            field, lo, hi = "maxRetries",0,100
        elif key in ("target","output target","valid output target") and not unit:
            field, lo, hi = "target",1,10**8
        elif key in ("loss","loss inr","loss if missed") and not unit:
            field, lo, hi = "loss",0,10**9
        elif key in ("threshold","warning threshold") and unit in ("","%"):
            field, lo, hi = "threshold",1,100
        else:
            continue
        if lo <= number <= hi:
            if field in fields and fields[field]!=number:
                conflicts.add(field)
            fields[field]=number
    for field in conflicts:
        fields.pop(field,None)
    if "maxRetries" in fields:
        rules["maxRetries"]=fields.pop("maxRetries")
    result = dict(fields=fields, rules={k:v for k,v in rules.items() if v!=[]})
    if conflicts:
        result["notice"]="Conflicting values omitted. Review " + ", ".join(sorted(conflicts)) + "."
    elif not fields and not result["rules"]:
        result["notice"]="No labelled rules found. Enter them manually or use the example format."
    return result


def signal(event):
    msg=event.get("message","")
    if re.search(r"\b(?:retries (?:were )?exhausted|retry (?:limit (?:reached|exceeded)|exhausted)|no retries (?:left|remaining)|maximum retries reached)\b",msg,re.I):
        return "Exhausted"
    if (re.search(r"\b(?:retr(?:y|ied) (?:was )?success(?:ful|fully)?|retry succeeded|successfully retried|recovered successfully)\b",msg,re.I)
            and not re.search(r"\b(?:not|never|failed|failure|unsuccessful|unresolved|except|but)\b",msg,re.I)):
        return "Recovered"
    return "Open"


def evidence(events):
    """Resolve only matching activity/transaction errors. Keep the original log intact."""
    active = list(events)
    for index,event in enumerate(events):
        if signal(event)!="Recovered":
            continue
        for i in range(index, -1, -1):
            old=events[i]
            if any(old.get(k)!=event.get(k) for k in ("activity","transaction")):
                continue
            # An unscoped message cannot dismiss another entry's error.
            if i!=index and not event.get("transaction"):
                continue
            active[i]=dict(old,level="Info",message="")
    return active


def diagnose(events, rules=None):
    rules=rules or {}
    current=events[-1]
    state=signal(current)
    activity=current.get("activity","")
    recent=events[-12:]
    steps=rules.get("critical",[])+rules.get("steps",[])
    if not activity:
        activity=next((s for s in steps if s.casefold() in current["message"].casefold()),"")
    critical=bool(activity and activity.casefold() in {s.casefold() for s in rules.get("critical",[])})
    retry=current.get("retry")
    maximum=rules.get("maxRetries")
    remaining=max(0,maximum-retry) if maximum is not None and retry is not None else None
    level=current["level"].lower()
    failure=level in ("error","fatal","critical")
    if state=="Open" and failure and remaining==0:
        state="Exhausted"
    exception=current.get("exceptionType") or ""
    msg=(exception+" "+current["message"]).lower()
    if "business" in msg:
        cause="Business rule exception"
    elif "timeout" in msg or "timed out" in msg:
        cause="Dependency timeout"
    elif "throttl" in msg or "rate limit" in msg:
        cause="Rate limiting"
    elif "system" in msg or "application" in msg:
        cause="Application or system exception"
    else:
        cause="Unclassified error" if failure else ""
    errors=sum(e["level"].lower() in ("error","fatal","critical") for e in evidence(recent))
    alert=state!="Recovered" and (state=="Exhausted" or (critical and (failure or level in ("warn","warning")))
                                     or errors>=3)
    if state=="Recovered":
        advice="Recovery reported. Verify the transaction result before closing any case."
    elif alert and rules.get("recovery"):
        advice="Client guidance · "+rules["recovery"]
    elif state=="Exhausted":
        advice="Review the failed transaction before any further retry."
    elif cause=="Business rule exception":
        advice="Review the input and business rule with the process owner."
    elif cause:
        advice="Inspect the activity and check the dependency before retrying."
    elif alert:
        advice="Review repeated errors and verify affected transactions."
    else:
        advice=""
    return dict(activity=activity, critical=critical, status=state, cause=cause,
                remaining=remaining, contextSize=len(recent), contextErrors=errors, review=alert,
                advice=advice, pending=current.get("pending"))
