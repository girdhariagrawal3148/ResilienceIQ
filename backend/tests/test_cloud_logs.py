from datetime import datetime, timedelta, timezone
from starlette.websockets import WebSocketDisconnect
from unittest.mock import patch

import httpx
from backend.tests.mongo_case import MongoCase

BASE = "/api/v1/"


class CloudLogs(MongoCase):
    config = dict(organization="org", tenant="test", sandbox=False, token="fake-key")

    path = BASE+"orchestrator/"
    target = dict(folder=42,process="A's")
    job = "abcdef00-0000-1111-2222-000000000000"

    def configure(self):
        r=self.client.post(self.path+"settings",headers=self.auth,json=self.config)
        self.assertEqual(r.status_code,200,r.text)
        self.assertNotIn("fake-key",r.text)

    @patch("backend.cloud_logs.httpx.Client.get")
    def test_read(self, get):
        def reply(rows):
            return httpx.Response(200, json={"value": rows}, request=httpx.Request("GET","https://cloud.uipath.com"))
        get.return_value = reply([{"ProcessKey":"A","Name":"Orders"},{"ProcessKey":"B"}])
        self.configure()
        path = self.path
        r = self.client.post(path+"processes",headers=self.auth,json={"folder":42})
        self.assertEqual([(p["key"],p["logName"]) for p in r.json()["processes"]],[("A","A"),("B","B")])
        headers = get.call_args.kwargs["headers"]
        self.assertEqual(headers["Authorization"],"Bearer fake-key")
        self.assertEqual(headers["X-UIPATH-OrganizationUnitId"],"42")
        get.return_value = reply([{"ProcessName":"A's","Level":"Error","Message":"Retry","RawMessage":"private"}])
        r = self.client.post(path+"logs",headers=self.auth,json=self.target)
        self.assertEqual(r.json()["events"][0]["message"],"Retry")
        self.assertNotIn("private",r.text)
        self.assertIn("ProcessName eq 'A''s'",get.call_args.kwargs["params"]["$filter"])

    @patch("backend.cloud_logs.httpx.Client.get")
    def test_guard(self,get):
        path=self.path+"settings"
        self.assertEqual(self.client.post(path,json=self.config).status_code,401)
        for changes in [dict(sandbox=True),dict(organization="../bad")]:
            self.assertEqual(self.client.post(path,headers=self.auth,json=self.config|changes).status_code,422)
        self.configure()
        get.assert_not_called()
        get.return_value=httpx.Response(401,text="fake-key",request=httpx.Request("GET","https://cloud.uipath.com"))
        r=self.client.post(self.path+"processes",headers=self.auth,json={"folder":42})
        self.assertEqual(r.status_code,502)
        self.assertNotIn("fake-key",r.text)

    def test_settings_isolation_and_persistence(self):
        self.configure()
        url=self.path+"settings"
        other=self.login("session",dict(role="user",username="user",password=self.password))
        admin=self.login("session",dict(role="admin",username="admin",password=self.password+"!"))
        self.assertEqual(self.client.get(url,headers=admin).status_code,403)
        self.assertFalse(self.client.get(url,headers=other).json()["connected"])
        self.assertEqual(self.client.post(self.path+"logs",headers=other,json=self.target).status_code,409)
        self.assertEqual(self.client.post(self.path+"logs",headers=self.auth,json=self.target|self.config).status_code,422)
        for folder in (42,43,42):
            self.client.post(self.path+"targets/add",headers=self.auth,json=self.target|{"folder":folder})
        self.assertEqual(len(self.client.get(url,headers=self.auth).json()["targets"]),2)
        self.client.delete(url,headers=self.auth)
        self.assertFalse(self.client.get(url,headers=self.auth).json()["connected"])
        new=self.client.post(url,headers=self.auth,json=self.config|{"tenant":"another"}).json()
        self.assertEqual(new["targets"],[])
        self.configure()
        r=self.client.post(self.path+"targets/remove",headers=self.auth,json=self.target)
        self.assertEqual(r.json()["targets"],[self.target|{"folder":43}])

    def socket(self, origin="http://127.0.0.1:8766"):
        return self.client.websocket_connect("ws://127.0.0.1:8766"+self.path+"live",headers={"origin":origin})

    def subscribe(self, ws, auto=False):
        ws.send_json(dict(self.target,authorization=self.auth["Authorization"],autoStop=auto,threshold=75))

    @patch("backend.cloud_logs.INTERVAL", 60)
    @patch("backend.cloud_logs.request")
    def test_continuous_has_no_pacing_sleep(self, call):
        self.configure()
        call.side_effect = lambda *args: (self.rows(),False)
        with self.socket() as ws:
            ws.send_json(dict(self.target,authorization=self.auth["Authorization"],continuous=True))
            first = ws.receive_json()
            self.assertEqual(first["scores"][0]["retries"],4)
            self.assertEqual(first["scores"][0]["warnings"],0)
            self.assertEqual(ws.receive_json()["events"],[])

    def test_live_auth(self):
        with self.assertRaises(WebSocketDisconnect), self.socket("https://example.org"):
            pass
        with self.socket() as ws:
            ws.send_json(dict(self.target,authorization="Bearer wrong"))
            self.assertIn("error",ws.receive_json())
        with self.socket() as ws:
            self.subscribe(ws)
            self.assertIn("Client settings",ws.receive_json()["error"])

    def rows(self, seconds=0):
        stamp = datetime.now(timezone.utc) - timedelta(seconds=seconds)
        return [dict(ProcessName="A's",JobKey=self.job,Id=i,TimeStamp=stamp.isoformat(),
                     Level="Error",Message="Timeout retry") for i in (4,3,2,1)]

    def running(self):
        return dict(Id=123,Key=self.job,State="Running",Release={"ProcessKey":"A's"},OrganizationUnitId=42)

    @patch("backend.cloud_logs.request")
    def test_discovered_agent_history_and_saved_shortcut(self, call):
        self.configure()
        key, name = "Demo.agent.Review.Items", "Review team's items"
        call.return_value = [{"ProcessKey":key, "Name":name}], False
        directory = self.client.post(self.path+"processes", headers=self.auth, json={"folder":42}).json()
        self.assertEqual(directory["processes"][0]["logName"], name)
        target = dict(folder=42, process=directory["processes"][0]["key"])
        rows = [dict(row, ProcessName=name, Id=0, Level="Info", Message="Review",
                     RawMessage='{"fingerprint":"event-%d","processVersion":"1.2"}' % i)
                for i, row in enumerate(self.rows(14*86400)[:2])]
        def read(config, folder, endpoint, params):
            self.assertEqual(endpoint, "RobotLogs")
            if folder == 42:
                self.assertIn("ProcessName eq 'Review team''s items'", params["$filter"])
                self.assertNotIn(key, params["$filter"])
                return rows + [rows[0]], False
            self.assertIn(f"ProcessName eq '{key}'", params["$filter"])
            return [], False
        call.side_effect = read
        for reconnect in (False, True):
            if reconnect:
                self.client.post(self.path+"targets/add", headers=self.auth, json=target).raise_for_status()
                self.configure()
            result = self.client.post(self.path+"logs", headers=self.auth, json=dict(target, hours=720))
            result.raise_for_status()
            self.assertEqual(len(result.json()["events"]), 2)
            self.assertEqual(result.json()["scores"][0]["version"], "1.2")
        archive = self.client.post(self.path+"archive", headers=self.auth, json=target)
        self.assertEqual(archive.json()["total"], 2)
        self.client.post(self.path+"logs", headers=self.auth, json=dict(target, folder=43)).raise_for_status()
        self.configure_client_api(tenant="elsewhere")
        call.side_effect = None
        call.return_value = [], False
        self.client.post(self.path+"logs", headers=self.auth, json=target).raise_for_status()
        self.assertIn(f"ProcessName eq '{key}'", call.call_args.args[3]["$filter"])

    @patch("backend.cloud_logs.INTERVAL", 0.02)
    @patch("backend.cloud_logs.request")
    def test_agent_live_folder_filter_and_job_identity(self, call):
        self.configure_client_api(folderRead=True)
        key, name = "Demo.agent.Item.Check", "Item Check"
        call.return_value = [{"ProcessKey":key, "Name":name}], False
        self.client.post(self.path+"processes", headers=self.auth, json={"folder":42}).raise_for_status()
        rows = self.rows()
        stamp = datetime.fromisoformat(rows[0]["TimeStamp"])
        def read(config, folder, endpoint, params):
            if endpoint == "Jobs":
                return [dict(self.running(), Release={"ProcessKey":key})], False
            self.assertNotIn("ProcessName", params["$filter"])
            return [dict(row, ProcessName=name) for row in rows] + [dict(rows[0], ProcessName=key)], False
        call.side_effect = read
        with patch("backend.cloud_logs.datetime", wraps=datetime) as clock, self.socket() as ws:
            clock.now.return_value = stamp
            ws.send_json(dict(folder=42, process=key, authorization=self.auth["Authorization"]))
            self.assertEqual(len(ws.receive_json()["events"]), 4)
            self.assertEqual(ws.receive_json()["validation"]["pending"], 1)

    @patch("backend.cloud_logs.request")
    def test_rediscover_saved_agent_and_reject_wrong_process(self, call):
        self.configure()
        key = "Demo.agent.Check"
        target = dict(folder=42, process=key)
        self.client.post(self.path+"targets/add", headers=self.auth, json=target).raise_for_status()
        for name in ("Check", "Review"):
            call.return_value = [{"ProcessKey":key, "Name":name},
                                 {"ProcessKey":key, "Name":"Other", "OrganizationUnitId":43}], False
            self.client.post(self.path+"processes", headers=self.auth, json={"folder":42}).raise_for_status()
            self.assertEqual(self.configure_client_api()["targets"], [dict(target, logName=name)])
            call.return_value = [dict(self.rows()[0], ProcessName=key)], False
            result = self.client.post(self.path+"logs", headers=self.auth, json=target)
            self.assertEqual(result.status_code, 502)
            self.assertIn(f"ProcessName eq '{name}'", call.call_args.args[3]["$filter"])

    @patch("backend.cloud_logs.INTERVAL",0.02)
    @patch("backend.cloud_logs.request")
    def test_live_per_job_and_dedup(self, call):
        self.configure()
        def mixed(*args):
            rows=self.rows()
            rows[0]["JobKey"]="other"
            return rows,False
        call.side_effect=mixed
        with self.socket() as ws:
            self.subscribe(ws,False)
            first=ws.receive_json()
            self.assertEqual(len(first["events"]),4)
            self.assertEqual(first["scores"][0]["samples"],3)
            self.assertEqual(ws.receive_json()["events"],[])
            self.client.delete(self.path+"settings",headers=self.auth)
            for _ in range(10):
                if "error" in ws.receive_json():
                    break
            else:
                self.fail("Active stream was not revoked")
        self.assertTrue(all(c.args[2] in ("RobotLogs","Jobs") for c in call.call_args_list))

    @patch("backend.cloud_logs.request")
    def test_reject_wrong_folder_and_avoid_raw_messages(self,call):
        self.configure()
        rows=self.rows()
        for i,row in enumerate(rows):
            row.update(Id=0,RawMessage='{"fingerprint":"test%d","private":"secret"}'%i)
        call.return_value=rows+[rows[0]],False
        r=self.client.post(self.path+"logs",headers=self.auth,json=self.target)
        self.assertEqual(len(r.json()["events"]),4)
        self.assertNotIn("secret",r.text)
        for changed in ({"OrganizationUnitId":3},{"ProcessName":"wrong"}):
            call.return_value=[rows[0]|changed],False
            self.assertEqual(self.client.post(self.path+"logs",headers=self.auth,json=self.target).status_code,502)


    @patch("backend.cloud_logs.INTERVAL",0.05)
    @patch("backend.cloud_logs.request")
    def test_collector_survives_viewer_and_stops(self,call):
        from threading import Event
        detached,continued=Event(),Event()
        def receive(*args):
            if detached.is_set():
                continued.set()
            return self.rows(),False
        call.side_effect=receive
        self.configure()
        command=dict(self.target,authorization=self.auth["Authorization"],background=True)
        with self.client:
            with self.socket() as ws:
                ws.send_json(dict(command,autoStop=True))
                self.assertIn("read only",ws.receive_json()["error"])
            with self.socket() as ws:
                ws.send_json(command)
                self.assertEqual(len(ws.receive_json()["events"]),4)
            detached.set()
            self.assertTrue(continued.wait(3))
            settings=self.client.get(self.path+"settings",headers=self.auth).json()
            self.assertTrue(settings["collector"]["background"])
            self.assertNotIn("authorization",settings["collector"])
            with self.socket() as ws:
                ws.send_json(command)
                self.assertEqual(len(ws.receive_json()["events"]),4)
            result=self.client.delete(self.path+"collector",headers=self.auth)
            self.assertIsNone(result.json()["collector"])
            stored=self.client.post(self.path+"archive",headers=self.auth,json=self.target)
            self.assertEqual(stored.json()["total"],4)
            self.assertNotIn(self.job,stored.text)
            self.assertNotIn("Timeout retry",stored.text)
            other=self.client.post(self.path+"archive",headers=self.auth,json=dict(self.target,folder=43))
            self.assertEqual(other.json()["total"],0)
        self.assertTrue(all(c.args[2] in ("RobotLogs","Jobs") for c in call.call_args_list))

    @patch("backend.cloud_logs.request")
    def test_page_and_deduplicate(self,call):
        def reply(config,folder,endpoint,params):
            if endpoint=="Jobs":
                return [self.running()],False
            offset=params["$skip"]
            self.assertIn("TimeStamp le",params["$filter"])
            base=self.rows()[0]
            return [dict(base,Id=i) for i in range(offset+1,min(641,offset+501))],False
        self.configure()
        call.side_effect=reply
        with self.socket() as ws:
            self.subscribe(ws,False)
            packet=ws.receive_json()
            self.assertFalse(packet["more"])
            self.assertEqual(len(packet["events"]),640)
            self.assertEqual(packet["scores"][0]["context"]["contextSize"],12)
        self.assertEqual(self.client.post(self.path+"archive",headers=self.auth,json=self.target).json()["total"],640)

    @patch("backend.cloud_logs.request")
    def test_recovery_exhaustion_and_allowlist(self,call):
        self.configure()
        def analyze(message):
            rows=self.rows(2)
            for i,r in enumerate(rows):
                r.update(TimeStamp=(datetime.now(timezone.utc)-timedelta(seconds=10-i)).isoformat(),
                    RawMessage='{"activityName":"Post","retryNumber":3,"transactionId":"tx","ignored":"secret"}')
            rows[-1]["Message"]=message
            call.return_value=(rows,False)
            r=self.client.post(self.path+"logs",headers=self.auth,json=self.target)
            self.assertNotIn("secret",r.text)
            self.assertEqual(r.json()["events"][0]["retry"],3)
            return r.json()["scores"][0]
        recovered=analyze("Reservation timeout. Retry successful.")
        exhausted=analyze("Reservation timeout. All retries exhausted.")
        self.assertEqual(recovered["errors"],0)
        self.assertEqual(exhausted["context"]["status"],"Exhausted")
        self.assertTrue(exhausted["context"]["review"])
        self.assertIsNone(recovered["probability"])
        self.assertIsNone(exhausted["probability"])

    @patch("backend.cloud_logs.request")
    def test_optional_business_counters(self,call):
        self.configure()
        profile=dict(process="Invoice posting",objective="Invoices",seconds=120,target=100,loss=2500,threshold=70)
        self.client.post(BASE+"profiles",json=profile,headers=self.auth).raise_for_status()
        selected=dict(self.target,process="Invoice posting")
        rows=self.rows(4)
        for n,r in enumerate(rows,1):
            r.update(ProcessName=profile["process"],TimeStamp=(datetime.now(timezone.utc)-timedelta(seconds=10-n)).isoformat(),
                     riqSeq=n,riqElapsed=10*n,riqOutput=2*n,riqRejected=0)
        def impact():
            call.return_value=rows,False
            result=self.client.post(self.path+"logs",json=selected,headers=self.auth).json()
            return result["scores"][0]["impact"]
        self.assertEqual(impact()["expected"],2500)
        rows[-1]["riqSeq"]=6
        self.assertIsNone(impact())
        del rows[-1]["riqElapsed"]
        self.assertIsNone(impact())

    @patch("backend.cloud_logs.request")
    def test_throttling_preserves_cursor_and_disables_action(self,call):
        from fastapi import HTTPException
        self.configure()
        call.side_effect=HTTPException(502,"UiPath returned 429.",headers={"Retry-After":"50"})
        with self.socket() as ws:
            self.subscribe(ws)
            packet=ws.receive_json()
            self.assertTrue(packet["more"])
            self.assertIn("50s",packet["warning"])
        self.assertEqual(call.call_count,1)
        self.assertEqual(self.db.data.cursors.count_documents({}),0)

    @patch("backend.cloud_logs.request")
    def test_reconnect_uses_checkpoint_and_excludes_prior_jobs(self,call):
        from backend import mongo_history as cloud_history
        from backend.cloud_logs import ClientConnection,Target
        self.configure()
        scope=cloud_history.partition("user",ClientConnection(**self.config),Target(**self.target))
        cursor=datetime.now(timezone.utc)-timedelta(minutes=15)
        cloud_history.archive(self.app.state.store,scope,[],cursor)
        call.return_value=self.rows(600),False
        with self.socket() as ws:
            self.subscribe(ws)
            packet=ws.receive_json()
            self.assertEqual(len(packet["events"]),4)
            self.assertFalse(packet["scores"])
        stamp=(cursor-timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertIn(stamp,call.call_args.args[3]["$filter"])
        self.assertGreater(cloud_history.load_cursor(self.app.state.store,scope),cursor)

    @patch("backend.cloud_logs.request")
    def test_background_revoked_on_logout(self,call):
        import time
        call.return_value=self.rows(),False
        self.configure()
        with self.client:
            with self.socket() as ws:
                ws.send_json(dict(self.target,authorization=self.auth["Authorization"],background=True))
                ws.receive_json()
            self.assertTrue(self.app.state.collectors)
            self.client.delete(BASE+"session",headers=self.auth).raise_for_status()
            for _ in range(40):
                if not self.app.state.collectors:
                    break
                time.sleep(0.01)
            self.assertFalse(self.app.state.collectors)

    def configure_client_api(self,**kwargs):
        config=dict(self.config,sandbox=False,clientReadOnly=True,**kwargs)
        result=self.client.post(self.path+"settings",headers=self.auth,json=config)
        result.raise_for_status()
        self.assertTrue(result.json()["clientReadOnly"])
        self.assertNotIn("fake-key",result.text)
        return result.json()

    @patch("backend.cloud_logs.httpx.Client")
    def test_actual_api_is_get_only_and_isolated(self,outbound):
        from fastapi import HTTPException
        from backend.cloud_logs import request,ClientConnection
        self.configure()
        self.client.post(self.path+"targets/add",headers=self.auth,json=self.target).raise_for_status()
        self.assertEqual(self.configure_client_api(tenant="other")["targets"],[])
        with self.socket() as ws:
            self.subscribe(ws,True)
            self.assertIn("read only",ws.receive_json()["error"])
        with self.assertRaises(HTTPException):
            request(ClientConnection(**dict(self.config,sandbox=False,clientReadOnly=True)),42,"StopJobs",payload={})
        outbound.assert_not_called()
        for data in [dict(clientReadOnly=False),dict(sandbox=True)]:
            self.assertEqual(self.client.post(self.path+"settings",headers=self.auth,json=self.config|data).status_code,422)

    @patch("backend.cloud_logs.httpx.Client.get")
    def test_client_snapshot_and_folder_filter(self,get):
        self.configure_client_api(folderRead=True)
        rows=self.rows(2)
        rows[0]["RawMessage"]='{"processVersion":"2.1","windowsIdentity":"sensitive"}'
        rows.append(dict(rows[0],ProcessName="Other",Message="unrelated"))
        get.return_value=httpx.Response(200,json={"value":rows},request=httpx.Request("GET","https://cloud.uipath.com"))
        result=self.client.post(self.path+"logs",headers=self.auth,json=self.target)
        result.raise_for_status()
        self.assertNotIn("sensitive",result.text)
        self.assertNotIn("unrelated",result.text)
        self.assertTrue(result.json()["clientReadOnly"])
        self.assertIn("RobotLogs",get.call_args.args[0])
        self.assertTrue(get.call_args.kwargs["params"]["$filter"].startswith("TimeStamp gt "))
        self.assertEqual(result.json()["scores"][0]["version"],"2.1")
        self.assertIsNone(result.json()["scores"][0]["probability"])

    @patch("backend.cloud_logs.INTERVAL",0.02)
    @patch("backend.cloud_logs.request")
    def test_client_running_job_cold_start_and_masked_history(self,call):
        self.configure_client_api()
        def read(config,folder,endpoint,params):
            if endpoint=="Jobs":
                return [self.running()],False
            self.assertEqual(endpoint,"RobotLogs")
            return [dict(r,Message="sensitive timeout",TransactionId="private transaction") for r in self.rows()],False
        call.side_effect=read
        with self.socket() as ws:
            self.subscribe(ws,False)
            first=ws.receive_json()
            self.assertTrue(first["clientReadOnly"])
            self.assertEqual(first["events"][0]["message"],"sensitive timeout")
            result=ws.receive_json()
            self.assertEqual(result["validation"]["pending"],1)
            self.assertEqual(result["scores"][0]["matches"],0)
            self.assertIsNone(result["scores"][0]["probability"])
        archive=self.client.post(self.path+"archive",headers=self.auth,json=self.target)
        self.assertEqual(archive.json()["total"],4)
        self.assertNotIn("sensitive",archive.text)
        self.assertNotIn("private transaction",archive.text)
        self.assertNotIn(self.job,archive.text)
        for collection in ("events","outcomes","reviews"):
            rows=list(self.db.data[collection].find())
            self.assertNotIn("sensitive",str(rows))
            self.assertNotIn("private transaction",str(rows))
        self.configure_client_api(tenant="other")
        self.assertEqual(self.client.post(self.path+"archive",headers=self.auth,json=self.target).json()["total"],0)

    def test_frozen_api_predictions_use_prior_outcomes_and_measure_errors(self):
        from backend import mongo_history as h
        db=self.app.state.store
        def save(key,group,state="Running",first=True):
            h.observed(db,"client",(key,group,first),dict(State=state),75)
        def complete(key,group,state):
            save(key,group,state,False)
        for group in ("high","low"):
            for i in range(20):
                key=group+str(i)
                save(key,group)
                complete(key,group,"Faulted" if i<(16 if group=="high" else 4) else "Successful")
        for k,g in (("a","high"),("b","high"),("c","low"),("d","low"),("e","new")):
            save(k,g)
        save("late","high","Faulted")
        save("cancel","high")
        complete("cancel","high","Stopped")
        scores=[dict(job=k) for k in "abcde"]
        stats=h.api_results(db,"client",scores)
        self.assertEqual([s["probability"] for s in scores],[80,80,20,20,None])
        self.assertEqual(scores[0]["interval"],[58.4,91.9])
        self.assertEqual((stats["excluded"],stats["pending"],stats["tested"]),(2,5,0))
        self.assertIsNone(stats["brier"])
        for k,g,state in (("a","high","Faulted"),("b","high","Successful"),
                          ("c","low","Faulted"),("d","low","Successful")):
            complete(k,g,state)
            complete(k,g,"Successful")
            save(k,g)
        stats=h.api_results(db,"client",scores)
        self.assertEqual((stats["verified"],stats["tested"],stats["hits"],stats["falseAlarms"],stats["missed"]),
                         (44,4,1,1,1))
        self.assertEqual((stats["brier"],stats["baseline"]),(.34,.25))
        checks=h.recent_checks(db,"client")
        self.assertEqual(sorted(r["estimate"] for r in checks),[20,20,80,80])
        self.assertTrue(all(len(r["job"])==12 for r in checks))
        self.assertIsNone(scores[0]["probability"])
        self.assertEqual(h.api_results(db,"other")["verified"],0)
        save("later","high")
        later=[dict(job="later")]
        h.api_results(db,"client",later,False)
        self.assertIsNone(later[0]["probability"])
        h.api_results(db,"client",later)
        self.assertEqual((later[0]["observedFaults"],later[0]["matches"],later[0]["probability"]),(17,22,77.3))
