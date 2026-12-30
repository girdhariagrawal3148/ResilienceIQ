"""UiPath recovery dispatch uses a one-use credential separate from log monitoring."""
import json
import httpx
from fastapi import HTTPException
from pydantic import Field,SecretStr
from .domain import Strict


class WorkerAccess(Strict):
    version:str=Field(pattern=r"^[a-f0-9]{24}$")
    token:SecretStr=Field(min_length=1,max_length=16384)


def instruction(case):
    p=case["policy"]
    opt=next(x for x in case["options"] if x["code"]==case["choice"])
    return dict(reference=case["reference"],caseId=case["_id"],businessStep=case["root"],
                process=case["process"],strategy=opt["code"],maxCostPaise=opt["cost"],
                currency="INR",policyVersion=p["version"],approval=case["approval"],
                targetMinutes=p["tolerance"],affected=[x["key"] for x in opt["impact"]])


def access(token):
    key=token.get_secret_value()
    if not key.isascii() or not key.isprintable() or " " in key:
        raise HTTPException(422,"Enter a valid queue credential without a prefix.")
    return key


def call(config,case,token,submit):
    key=access(token)
    root=f"https://cloud.uipath.com/{config.organization}/{config.tenant}/orchestrator_/odata/"
    headers={"Authorization":"Bearer "+key,"X-UIPATH-OrganizationUnitId":str(case["folder"])}
    ref=case["reference"]
    expected=instruction(case)
    try:
        with httpx.Client(timeout=15,trust_env=False,follow_redirects=False,headers=headers) as client:
            if submit:
                row=client.post(root+"Queues/UiPathODataSvc.AddQueueItem",json={"itemData":{
                    "Name":case["policy"]["queue"],"Priority":"Normal","Reference":ref,
                    "SpecificContent":{"Instruction":json.dumps(expected,sort_keys=True)}}}).raise_for_status().json()
            else:
                body=client.get(root+"QueueItems",params={"$filter":f"Reference eq '{ref}'","$top":2}).raise_for_status().json()
                if body.get("@odata.nextLink") or len(body["value"])!=1:
                    raise ValueError
                row=body["value"][0]
                content=json.loads(row["SpecificContent"]["Instruction"])
                if content!=expected or (case.get("remoteId") and row["Id"]!=case["remoteId"]):
                    raise ValueError
                if str(row.get("OrganizationUnitId",case["folder"]))!=str(case["folder"]):
                    raise ValueError
            if row["Reference"]!=ref or type(row["Id"]) is not int or row["Id"]<=0:
                raise ValueError
            state="Submitted" if submit else row["Status"]
            if state not in ("Submitted","New","InProgress","Successful","Failed","Abandoned","Deleted","Retried"):
                raise ValueError
            return row["Id"],state
    except (httpx.HTTPError,KeyError,IndexError,ValueError,TypeError,AttributeError):
        raise HTTPException(502,"Queue state unconfirmed. Check the original reference in UiPath. Do not resubmit.") from None
