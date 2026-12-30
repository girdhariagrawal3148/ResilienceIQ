"""Bounded read-only Gemini tool loop over one frozen recovery investigation."""
import httpx
from fastapi import HTTPException
from .operations import GEMINI_MODEL


def investigate(key,case):
    options=case["options"]
    codes=[r["code"] for r in options]
    evidence=case.get("evidence") or {}
    def impact():
        return dict(steps=[dict(index=i,delayMinutes=n["minutes"],inheritedMinutes=n["inherited"],
                                lossPaise=n["loss"]) for i,n in enumerate(options[0]["impact"][:40])],
                    totalSteps=len(options[0]["impact"]),exception=evidence.get("reason"),
                    measurements=evidence.get("facts",{}))

    def history():
        return dict(verified=[dict(option=codes.index(r["choice"]) if r["choice"] in codes else None,
                                   paidPaise=r["actual"]["paidPaise"],maximumMinutes=r["actual"]["worst"])
                               for r in case["history"]])

    policy=case["policy"]
    comparison=dict(limitPaise=policy["limit"]*100,toleranceMinutes=policy["tolerance"],
        strategies=[dict(index=i,eligible=o["eligible"],costPaise=o["cost"],residualLossPaise=o["loss"],
                         totalPaise=o["total"],worstMinutes=o["minutes"]) for i,o in enumerate(options)])
    tools={"inspect_impact":(impact,"Trace the observed exception and the first 40 downstream step measurements."),
           "verified_history":(history,"Read up to ten previous independently verified outcomes for this process.")}
    prompt=("Investigate business risk for a client reviewer. Read both impact and history tools. "
            "Index 0 means no intervention. Other indices are strategies in the displayed order. "
            "Give the likely bottleneck, evidence gaps, approved constraints, comparative costs and one safe "
            "manual check in at most 130 words. Distinguish modeled savings from actual payments. "
            "No invented causes, approvals or probabilities. Amounts are in paise. "+str(comparison))
    conversation=[dict(role="user",parts=[{"text":prompt}])]
    used=[]
    try:
        with httpx.Client(timeout=20,trust_env=False,follow_redirects=False) as client:
            for _ in range(3):
                payload={"contents":list(conversation),"generationConfig":{"maxOutputTokens":1800}}
                remaining=[{"name":k,"description":v[1]} for k,v in tools.items() if k not in used]
                if remaining:
                    payload["tools"]=[{"functionDeclarations":remaining}]
                    payload["toolConfig"]={"functionCallingConfig":{"mode":"ANY"}}
                reply=client.post("https://generativelanguage.googleapis.com/v1beta/models/"+GEMINI_MODEL+":generateContent",
                    headers={"x-goog-api-key":key.get_secret_value()},json=payload)
                reply.raise_for_status()
                candidate=reply.json()["candidates"][0]
                content=candidate["content"]
                if candidate.get("finishReason")!="STOP":
                    raise ValueError
                results=[]
                for part in content["parts"]:
                    if "functionCall" not in part:
                        continue
                    call=part["functionCall"]
                    name=call["name"]
                    if name not in tools or name in used or call.get("args"):
                        raise ValueError
                    used.append(name)
                    response=dict(name=name,response=tools[name][0]())
                    if call.get("id"):
                        response["id"]=call["id"]
                    results.append({"functionResponse":response})
                if results:
                    conversation.extend([content,dict(role="user",parts=results)])
                    continue
                answer=" ".join(p["text"] for p in content["parts"] if not p.get("thought")).strip()
                if answer and len(used)==len(tools):
                    return dict(text=answer[:2200],model=GEMINI_MODEL,checks=used)
                break
    except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError,AttributeError):
        pass
    raise HTTPException(502,"Gemini could not complete the evidence checks. Review the server calculation and verified history.")
