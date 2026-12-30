from datetime import datetime,timezone,timedelta
import json
from unittest.mock import patch

import httpx
from backend.tests.mongo_case import MongoCase
from backend import mongo_history as h
from backend.cloud_logs import ClientConnection,Target

BASE="/api/v1/"
ROOT=BASE+"orchestrator/"


class OperationsTest(MongoCase):
    def setUp(self):
        MongoCase.setUp(self)
        self.conn=dict(organization="restricted-org",tenant="tenant",token="private-token")
        self.target=dict(process="Confidential process",folder=23)
        self.key="00000000-0000-0000-0000-000000000001"
        self.time=datetime.now(timezone.utc)-timedelta(seconds=30)

    def connect(self,**settings):
        r=self.client.post(ROOT+"settings",headers=self.user,json=self.conn|settings)
        r.raise_for_status()
        self.assertNotIn("private-token",r.text)
        self.assertNotIn("private-gemini",r.text)
        return r.json()

    def overview(self):
        r=self.client.get(ROOT+"overview",headers=self.user)
        r.raise_for_status()
        return r.json()

    def logs(self,level="Error",offset=0):
        rows=[dict(Id=5+offset,ProcessName=self.target["process"],JobKey=self.key,Level=level,
                   TimeStamp=(self.time+timedelta(seconds=offset)).isoformat(),
                   Message="private content timeout",RawMessage='{"activityName":"private step"}')]
        with patch("backend.cloud_logs.request",return_value=(rows,False)):
            r=self.client.post(ROOT+"logs",headers=self.user,json=self.target)
            r.raise_for_status()
            return r.json()

    def test_default_service_has_no_seed_or_simulation_access(self):
        for table in ("orders","incidents","profiles","runs","events","reviews"):
            self.assertEqual(self.db.data[table].count_documents({}),0)
        self.db.data.profiles.insert_one(dict(owner="user",process="old",spec={},id=1))
        for url in ("runs","incidents","worker","practice/start","signals"):
            self.assertEqual(self.client.get(BASE+url,headers=self.user).status_code,404)
        self.assertEqual(self.client.post(ROOT+"settings",headers=self.user,json=self.conn|{"sandbox":True}).status_code,422)
        self.assertEqual(self.client.get(ROOT+"overview",headers=self.user).status_code,409)
        self.connect()
        self.assertEqual(self.client.get(BASE+"profiles",headers=self.user).json(),[])
        self.assertEqual(self.overview(),dict(feeds=[],items=[],pending=0,graphRisk=None))
        self.logs("Info")
        self.assertEqual(self.overview()["items"],[])
        self.assertEqual(self.overview()["feeds"][0]["entries"],1)

    def test_decision_is_client_scoped_versioned_and_reopens_only_on_new_evidence(self):
        self.connect()
        self.logs()
        info=self.overview()
        self.assertEqual(info["pending"],1)
        self.assertEqual(info["feeds"][0]["errors"],1)
        self.assertNotIn("private content",str(info))
        self.assertNotIn(self.key,str(info))
        item=info["items"][0]
        route=ROOT+"actions/"+item["id"]+"/decision"
        body=dict(version=item["version"],decision="Acknowledged")
        self.assertEqual(self.client.post(route,json=body,headers=self.admin).status_code,403)
        self.connect(tenant="another")
        self.assertEqual(self.overview()["items"],[])
        self.assertEqual(self.client.post(route,json=body,headers=self.user).status_code,404)
        self.connect()
        self.assertEqual(self.client.post(route,json=body|dict(decision="Resolved"),headers=self.user).status_code,422)
        self.assertEqual(self.client.post(route,json=body,headers=self.user).json()["pending"],0)
        self.assertEqual(self.client.post(route,json=body,headers=self.user).status_code,409)
        self.logs()
        reviewed=self.overview()["items"][0]
        evidence=self.client.post(ROOT+"actions/"+item["id"]+"/evidence",headers=self.user,
                                  json={"version":reviewed["version"]}).json()
        self.assertEqual(evidence["events"][0]["level"],"error")
        self.assertEqual(evidence["decisions"][0]["decision"],"Acknowledged")
        self.assertNotIn("private content",str(evidence))
        self.assertEqual(self.overview()["pending"],0)
        self.logs(offset=5)
        self.assertEqual(self.overview()["pending"],1)
        self.assertEqual(self.overview()["feeds"][0]["errors"],2)
        summary=self.client.get(BASE+"admin/summary",headers=self.admin).json()
        self.assertEqual(summary["reviews"],1)
        self.assertNotIn("model",summary)
        self.assertNotIn(self.target["process"],str(summary))
        self.assertEqual(len(self.db.data.reviews.find_one()["history"]),1)

    def test_gemini_uses_only_server_facts_and_never_mutates_reviews(self):
        self.connect()
        self.logs()
        item=self.overview()["items"][0]
        route=ROOT+"actions/"+item["id"]+"/explain"
        body=dict(version=item["version"])
        self.assertEqual(self.client.post(route,headers=self.user,json=body).status_code,409)
        with patch("backend.operations.httpx.Client") as remote:
            self.connect(geminiKey="private-gemini")
            remote.assert_not_called()
            post=remote.return_value.__enter__.return_value.post
            post.return_value=httpx.Response(200,json={"candidates":[{"finishReason":"STOP","content":{
                "parts":[{"text":"Review the log level."}]}}]},request=httpx.Request("POST","https://example.invalid"))
            self.assertEqual(self.client.post(route,headers=self.user,json=body|{"prompt":"secret"}).status_code,422)
            reply=self.client.post(route,headers=self.user,json=body)
            self.assertEqual(reply.json()["text"],"Review the log level.")
            prompt=json.dumps(post.call_args.kwargs["json"])
            self.assertIn("Job log error",prompt)
            for word in ("private","restricted-org","tenant",self.target["process"],self.key,item["job"]):
                self.assertNotIn(word,prompt)
            post.return_value=httpx.Response(429,text="private-gemini",request=httpx.Request("POST","https://example.invalid"))
            reply=self.client.post(route,headers=self.user,json=body)
            self.assertEqual(reply.status_code,502)
            self.assertNotIn("private-gemini",reply.text)
            self.assertEqual(self.overview()["items"],[item])

    @patch("backend.cloud_logs.INTERVAL",0.04)
    @patch("backend.cloud_logs.request")
    def test_observed_rate_and_verified_fault_are_distinct_actions(self,request):
        self.connect()
        scope=h.partition("user",ClientConnection(**self.conn),Target(**self.target))
        group=h.cohort(dict(version="",context=dict(activity="",cause="",review=False,status="Open"),
                            errors=0,warnings=0,retries=0),{})
        for i in range(20):
            h.observed(self.db,scope,(str(i),group,True),dict(State="Running"),75)
            h.observed(self.db,scope,(str(i),group,False),dict(State="Faulted" if i<16 else "Successful"))
        def upstream(config,folder,endpoint,params):
            if endpoint=="Jobs":
                return [dict(Key=self.key,State="Running",Id=1,Release={"ProcessKey":self.target["process"]})],False
            return [dict(ProcessName=self.target["process"],Level="Info",Message="step",JobKey=self.key,
                         TimeStamp=datetime.now(timezone.utc).isoformat(),Id=k) for k in (2,1)],False
        request.side_effect=upstream
        with self.client.websocket_connect("ws://127.0.0.1:8766"+ROOT+"live",
                headers={"origin":"http://127.0.0.1:8766"}) as ws:
            ws.send_json(dict(self.target,authorization=self.user["Authorization"]))
            self.assertIsNone(ws.receive_json()["scores"][0]["probability"])
            self.assertEqual(ws.receive_json()["scores"][0]["probability"],80)
        self.assertEqual(self.overview()["items"][0]["facts"]["matches"],20)
        h.observed(self.db,scope,(self.key,group,False),dict(State="Faulted"),75)
        self.assertEqual({i["reason"] for i in self.overview()["items"]},
                         {"Initial fault rate above threshold","Verified job fault"})
