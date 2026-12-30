import base64
import hashlib
import hmac
import json
import os
import secrets
from unittest.mock import patch
from datetime import datetime,timezone,timedelta
import httpx
from fastapi import HTTPException
from backend import impact
from backend.tests import test_operations as ops
from backend.cloud_logs import ClientConnection,Target,metadata
from backend.resilience import worker_signals


class Recovery(ops.MongoCase):
    setUp=ops.OperationsTest.setUp
    connect=ops.OperationsTest.connect
    base="/api/v1/resilience"

    def post(self,path,body,expected=200):
        r=self.client.post(self.base+path,headers=self.user,json=body)
        self.assertEqual(r.status_code,expected,r.text[:300])
        return r.json()

    def state(self):
        return self.client.get(self.base,headers=self.user).json()

    def prepare(self):
        self.connect()
        row=dict(process=self.target["process"],folder=23,delay=90,buffer=0,rate=60,cap=200,key="A",outputs=["x"])
        other=dict(row,process="B",key="B",delay=0,buffer=10,inputs=["x"],outputs=[])
        self.rows=[row,other,dict(other,key="C",buffer=20),dict(other,key="D",inputs=[],dependsOn=["B","C"],cap=50)]
        self.rev=self.post("/signals",dict(rows=self.rows,revision=""))["revision"]
        self.assertEqual([r["minutes"] for r in self.state()["impact"]],[90,80,70,70])
        p=self.post("/policies",dict(node="A",revision=self.rev,name="Test rules",queue="Test",
                    limit=100,tolerance=40,strategies=[dict(code="X",cost=65,minutesSaved=60),
                    dict(code="Y",cost=200,minutesSaved=90),dict(code="Z",cost=80,minutesSaved=80)]))
        self.inquiry=dict(node="A",revision=self.rev,reference="work-1")
        self.post("/investigate",self.inquiry,409)
        self.post("/policies/"+p["id"]+"/approve",dict(version=p["version"]))
        c=self.post("/investigate",self.inquiry)
        self.url="/cases/"+c["id"]
        self.assertEqual(c["recommendation"],"Z")
        self.assertEqual([o["total"] for o in c["options"]],[29000,13500,20000,9000])
        self.assertFalse(c["options"][2]["eligible"])
        return c

    def approve(self):
        c=self.prepare()
        self.post(self.url+"/decision",dict(version=c["version"],action="approve"),409)
        self.post(self.url+"/decision",dict(version=c["version"],action="request",choice="Y"),409)
        self.post(self.url+"/decision",dict(version=c["version"],action="request",choice="Z",cost=0),422)
        requested=self.post(self.url+"/decision",dict(version=c["version"],action="request",choice="Z"))
        self.post(self.url+"/decision",dict(version=c["version"],action="approve"),409)
        return self.post(self.url+"/decision",dict(version=requested["version"],action="approve"))

    def test_graph_versions_and_worker_signal(self):
        c=self.approve()
        stamp=(datetime.now(timezone.utc)+timedelta(milliseconds=5)).isoformat()
        import time
        time.sleep(.01)
        event=dict(time=stamp,job=self.key,**metadata(dict(RawMessage='{"riqNode":"A","riqDelayMinutes":101}')))
        worker_signals(self.db,"user",ClientConnection(**self.conn),Target(**self.target),[event])
        self.assertEqual(self.state()["impact"][0]["minutes"],101)
        with patch.dict(os.environ,RIQ_OUTCOME_SECRET=secrets.token_hex(32)),patch("backend.worker.call") as remote:
            self.post(self.url+"/execute",dict(version=c["version"],token="temporary"),409)
            remote.assert_not_called()
        self.connect(tenant="different")
        self.assertFalse(self.state()["cases"])
        self.assertFalse(self.state()["nodes"])
        self.assertEqual(self.client.get(self.base,headers=self.admin).status_code,403)

    def test_queue_and_independent_business_receipt(self):
        c=self.approve()
        secret=secrets.token_hex(32)
        def signed(data,status):
            raw=json.dumps(data).encode()
            sig=hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
            response=self.client.post(self.base+"/outcomes",content=raw,headers={"X-RIQ-Signature":sig})
            self.assertEqual(response.status_code,status,response.text[:250])
            return response.json()
        access=dict(version=c["version"],token="one-use")
        with patch.dict(os.environ,RIQ_OUTCOME_SECRET=secret),patch("backend.worker.httpx.Client") as http:
            remote=http.return_value.__enter__.return_value
            row=dict(Id=321,Reference=c["reference"],Status="Successful")
            def reply(data):
                return httpx.Response(200,json=data,request=httpx.Request("GET","https://example.invalid"))
            remote.post.return_value=reply(row)
            submitted=self.post(self.url+"/execute",access)
            self.assertEqual(submitted["phase"],"Executing")
            self.post(self.url+"/execute",access,409)
            self.assertEqual(remote.post.call_count,1)
            payload=remote.post.call_args.kwargs["json"]["itemData"]
            self.assertEqual(json.loads(payload["SpecificContent"]["Instruction"])["maxCostPaise"],8000)
            query=dict(access,version=submitted["version"])
            remote.get.return_value=reply({"value":[dict(row,SpecificContent={"Instruction":"{}"})]})
            self.post(self.url+"/check",query,502)
            remote.get.return_value=reply({"value":[dict(row,SpecificContent=payload["SpecificContent"])]})
            checking=self.post(self.url+"/check",query)
            self.assertEqual(checking["phase"],"Verifying")
            data=dict(reference=c["reference"],caseId=c["id"],receipt="received-1",paidPaise=8000,
                      observedAt=datetime.now(timezone.utc).isoformat(),minutes={"A":10,"B":0,"C":0,"D":0})
            self.post("/outcomes",data,403)
            signed(dict(data,minutes={"A":10}),409)
            self.assertEqual(signed(data,200)["phase"],"Resolved")
            signed(data,409)
            self.assertEqual(self.post("/investigate",dict(self.inquiry,reference="work-2"))["history"][0]["choice"],"Z")
            self.assertNotIn("one-use",str(self.state()))

    def test_uncertain_submit_is_not_repeated(self):
        c=self.approve()
        with patch.dict(os.environ,RIQ_OUTCOME_SECRET=secrets.token_hex(32)),patch("backend.worker.httpx.Client") as http:
            remote=http.return_value.__enter__.return_value
            remote.post.side_effect=httpx.TimeoutException("test")
            self.post(self.url+"/execute",dict(version=c["version"],token="temp"),502)
            saved=self.state()["cases"][0]
            self.assertEqual(saved["phase"],"Executing")
            self.post(self.url+"/execute",dict(version=saved["version"],token="temp"),409)
            self.assertEqual(remote.post.call_count,1)

    def test_email_csv_preview_and_cycle(self):
        self.connect()
        text="key: A\nprocess: Load\nfolder: 5\ndelay: 5\nbuffer: 0\nrate: 2\ncap: 3"
        email=base64.b64encode(("Subject: business update\r\n\r\n"+text).encode()).decode()
        body=dict(kind="eml",revision="",data=email)
        self.assertEqual(self.post("/import",body)["impact"][0]["loss"],17)
        self.assertEqual(self.state()["nodes"],[])
        rev=self.post("/import",body|dict(confirm=True))["revision"]
        csv=b"key,folder,process,dependsOn,delay,buffer,rate,cap\nB,5,Save,A,0,2,20,9"
        r=self.post("/import",dict(kind="csv",revision=rev,data=base64.b64encode(csv).decode()))
        self.assertEqual(r["impact"][1]["minutes"],3)
        self.post("/import",dict(kind="email",revision=rev,data=text+"\ndependsOn: A"),422)

    def test_native_profiles(self):
        self.connect()
        spec=dict(process="Test",objective="Posted",target=2,seconds=30,loss=200,threshold=75)
        path="/api/v1/profiles"
        row=self.client.post(path,headers=self.user,json=spec).json()[0]
        url=path+"/"+str(row["id"])+"/documents/working"
        doc=dict(name="notes.txt",content=base64.b64encode(b"Target: 3").decode())
        self.assertEqual(self.client.post(url,json=doc,headers=self.user).json()[0]["documents"][0]["analysis"]["fields"]["target"],3)
        self.assertEqual(self.client.get(url,headers=self.user).json(),doc)
        self.connect(tenant="other")
        self.assertEqual(self.client.get(path,headers=self.user).json(),[])

    def test_investigation_tools_only_use_scoped_measures(self):
        c=self.prepare()
        self.connect(geminiKey="private-gemini")
        def reply(parts):
            return httpx.Response(200,json={"candidates":[{"finishReason":"STOP","content":{
                "role":"model","parts":parts}}]},request=httpx.Request("POST","https://example.invalid"))
        with patch("backend.investigator.httpx.Client") as remote:
            post=remote.return_value.__enter__.return_value.post
            post.side_effect=[reply([{"functionCall":{"name":k,"args":{}}} for k in ("inspect_impact","verified_history")]),
                              reply([{"text":"Check the downstream delay."}])]
            data=self.post(self.url+"/investigation",dict(version=c["version"]))
            self.assertEqual(data["checks"],["inspect_impact","verified_history"])
            sent=json.dumps(post.call_args.kwargs["json"])
            self.assertIn("lossPaise",sent)
            for key in (self.target["process"],self.conn["organization"],c["reference"],c["id"],"private-gemini"):
                self.assertNotIn(key,sent)
            post.side_effect=[reply([{"functionCall":{"name":"execute","args":{}}}])]
            self.post(self.url+"/investigation",dict(version=c["version"]),502)
            self.assertEqual(self.state()["cases"][0]["phase"],"Investigated")

    def test_mongo_account_approval_restart_and_revocation(self):
        username="client-"+secrets.token_hex(4)
        body=dict(clientId=username,password=secrets.token_hex(16))
        response=self.client.post("/api/v1/accounts/register",json=body).json()
        self.assertTrue(response["pending"])
        principal=response["clientId"]
        route="/api/v1/admin/clients/"+principal
        self.client.post(route+"/approve",headers=self.admin,json={}).raise_for_status()
        from backend.api import create_app
        from fastapi.testclient import TestClient
        with patch.dict(os.environ,RIQ_MONGO_DB=self.db.data.name):
            service=create_app({"admin":secrets.token_hex(20)})
        with TestClient(service) as client:
            logged=client.post("/api/v1/accounts/login",json=body)
            logged.raise_for_status()
            auth={"Authorization":"Bearer "+logged.json()["token"]}
            profile=client.get("/api/v1/orchestrator/settings",headers=auth)
            self.assertFalse(profile.json()["connected"])
            self.assertNotIn("password",self.db.data.clients.find_one({"_id":principal}))
        self.client.post(route+"/remove",headers=self.admin,json={}).raise_for_status()
        self.assertEqual(self.client.post("/api/v1/accounts/login",json=body).status_code,401)

    def test_over_budget_business_result_escalates(self):
        case=self.approve()
        secret=secrets.token_hex(32)
        token="temporary"
        with patch.dict(os.environ,RIQ_OUTCOME_SECRET=secret),patch("backend.worker.call",side_effect=[
                (123,"Submitted"),(123,"Successful")]):
            sent=self.post(self.url+"/execute",dict(version=case["version"],token=token))
            self.post(self.url+"/check",dict(version=sent["version"],token=token))
            data=dict(caseId=case["id"],reference=case["reference"],receipt="outside-limit",paidPaise=8001,
                      observedAt=datetime.now(timezone.utc).isoformat(),minutes={"A":0,"B":0,"C":0,"D":0})
            raw=json.dumps(data).encode()
            sig=hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
            resp=self.client.post(self.base+"/outcomes",content=raw,headers={"X-RIQ-Signature":sig})
            self.assertEqual(resp.json()["phase"],"Escalated")
            self.assertEqual(self.post("/investigate",dict(self.inquiry,reference="work-3"))["history"],[])
