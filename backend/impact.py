"""Deterministic dependency discovery and delay propagation using integer minutes and paise."""
import base64
import csv
import json
import re
import zipfile
from collections import defaultdict
from email import policy
from email.parser import BytesParser
from graphlib import TopologicalSorter, CycleError
from typing import Annotated, Literal
from xml.etree.ElementTree import ParseError

from fastapi import HTTPException
from pydantic import Field, ValidationError, model_validator

from .domain import Strict
from .imports import read_rows

Identifier=Annotated[str,Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_./:-]{0,79}$")]
Name=Annotated[str,Field(min_length=1,max_length=160,pattern=r"^\S([^\x00-\x1f]*\S)?$")]
Minutes=Annotated[int,Field(ge=0,le=525600)]
Money=Annotated[int,Field(ge=0,le=10**10)]  # INR in whole rupees at input


class Node(Strict):
    key: Identifier
    process: Name
    folder: int=Field(gt=0,le=2**53-1)
    dependsOn: list[Identifier]=Field(default_factory=list,max_length=25)
    inputs: list[Identifier]=Field(default_factory=list,max_length=25)
    outputs: list[Identifier]=Field(default_factory=list,max_length=25)
    delay: Minutes
    buffer: Minutes
    rate: Money
    cap: Money


class Import(Strict):
    kind: Literal["json","xlsx","csv","eml","email","system"]
    data: str=Field(min_length=1,max_length=670000)
    revision: str=Field(max_length=32)
    confirm: bool=False


def parse(body):
    try:
        if body.kind=="system":
            rows=read_rows(body.data.encode(),"json")
        elif body.kind in ("email","eml"):
            text=body.data
            if body.kind=="eml":
                msg=BytesParser(policy=policy.default).parsebytes(base64.b64decode(text,validate=True))
                part=msg.get_body(preferencelist=("plain",))
                if not part:
                    raise ValueError("A plain-text email body is required.")
                text=part.get_content()
            row={}
            for line in text.splitlines():
                key,sep,val=line.partition(":")
                key=key.strip()
                if sep and key in Node.model_fields:
                    if key in row:
                        raise ValueError("Repeated field.")
                    row[key]=val.strip()
            rows=[row]
        else:
            rows=read_rows(base64.b64decode(body.data,validate=True),body.kind)
        nodes=[]
        for row in rows:
            for key in ("folder","rate","delay","cap","buffer"):
                value=row.get(key)
                if isinstance(value,str) and value.strip().isdecimal():
                    row[key]=int(value.strip())
            for key in ("dependsOn","inputs","outputs"):
                if isinstance(row.get(key),str):
                    row[key]=[s.strip() for s in row[key].split("|") if s.strip()]
            nodes.append(Node.model_validate(row).model_dump())
        if len({r["key"] for r in nodes})!=len(nodes):
            raise ValueError("Duplicate keys.")
        return nodes
    except ValidationError as exc:
        field=exc.errors()[0]["loc"][0]
        raise HTTPException(422,f"Invalid or missing {field}. Check the signal format.") from None
    except (ValueError,KeyError,LookupError,csv.Error,ParseError,zipfile.BadZipFile,RuntimeError,
            RecursionError,OSError,TypeError,AttributeError):
        raise HTTPException(422,"Check the source format, unique keys and required columns.") from None


def graph(rows):
    if not rows or len(rows)>500:
        raise HTTPException(422,"Provide between 1 and 500 business steps.")
    by_key={r["key"]:r for r in rows}
    producers={}
    for r in rows:
        for value in r["outputs"]:
            if value in producers:
                raise HTTPException(422,"Output has more than one producer: "+value)
            producers[value]=r["key"]
    parents={}
    for key,r in by_key.items():
        links=set(r["dependsOn"])
        for value in r["inputs"]:
            if value not in producers:
                raise HTTPException(422,"Missing producer for input "+value)
            links.add(producers[value])
        missing=links-by_key.keys()
        if missing:
            raise HTTPException(422,"Missing predecessor "+min(missing))
        parents[key]=sorted(links)
    try:
        order=list(TopologicalSorter(parents).static_order())
    except CycleError:
        raise HTTPException(422,"Circular dependency. Correct the source before importing.") from None
    return [dict(by_key[key],parents=parents[key]) for key in order]


def project(nodes,root=None,saved=0):
    # Each node incurs its own marginal loss once. Parallel branches meet at the latest arrival.
    delays={}
    rows=[]
    for n in nodes:
        prior=max((delays[k] for k in n["parents"]),default=0)
        incoming=max(0,prior-n["buffer"])
        own=max(0,n["delay"]-(saved if n["key"]==root else 0))
        delay=delays[n["key"]]=max(incoming,own)
        loss=min(n["cap"]*100,(delay*n["rate"]*100+30)//60)
        rows.append(dict(key=n["key"],process=n["process"],minutes=delay,inherited=incoming,loss=loss))
    return rows


class Strategy(Strict):
    code: Identifier
    cost: Money
    minutesSaved: int=Field(ge=1,le=525600)


class Policy(Strict):
    node: Identifier
    revision: str=Field(max_length=32)
    name: Name
    queue: str=Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_. -]{0,99}$")
    limit: Money
    tolerance: Minutes
    strategies: list[Strategy]=Field(min_length=2,max_length=8)

    @model_validator(mode="after")
    def distinct(self):
        if len({s.code for s in self.strategies})!=len(self.strategies):
            raise ValueError("Strategy codes must be unique.")
        return self


def scenarios(nodes,key,approved):
    affected={key}
    for node in nodes:
        if affected.intersection(node["parents"]):
            affected.add(node["key"])
    options=[]
    for plan in [None,*approved["strategies"]]:
        impact=[n for n in project(nodes,key,plan["minutesSaved"] if plan else 0) if n["key"] in affected]
        cost=plan["cost"]*100 if plan else 0
        loss=sum(n["loss"] for n in impact)
        late=max(n["minutes"] for n in impact)
        limits=cost<=approved["limit"]*100 and late<=approved["tolerance"]
        options.append(dict(code=plan["code"] if plan else None,cost=cost,loss=loss,total=cost+loss,
                            minutes=late,eligible=bool(plan and limits),impact=impact))
    for o in options:
        o["saving"]=options[0]["total"]-o["total"]
        if o["eligible"] and o["impact"]==options[0]["impact"]:
            o["eligible"]=False
    return options
