import os
import json
from pathlib import Path
import tempfile
import unittest
from fastapi.testclient import TestClient

from backend.tests.mongo_case import MongoCase
from backend.store import DATA
from backend.domain import simulate, parse_notice, dependency_graph, traverse

API = "/api/v1/"
FIXTURE = json.loads((DATA/"synthetic/orders.json").read_text())


class Service(MongoCase):
    def api(self, path, body=None, role="user", status=200):
        r=self.client.request("POST" if body is not None else "GET", API+path, json=body, headers=self.headers[role])
        self.assertEqual(r.status_code,status,r.text[:300])
        return r.json()

    def test_connected_build(self):
        html=self.client.get("/").text
        self.assertIn('<meta name="riq-service"',html)
        self.assertNotIn('<meta name="riq-service"',(DATA.parent/"ResilienceIQ.html").read_text().split("</head>")[0])

    def test_auth_required(self):
        self.assertEqual(self.client.get(API+"workspace").status_code,401)

    def test_invalid_login(self):
        self.api("session",{"role":"admin","username":"admin","password":"incorrect"},status=401)

    def test_admin_requires_matching_username(self):
        credentials = dict(role="admin", password=self.passwords["admin"])
        for fields in ({}, {"username":""}, {"username":"workspace"}):
            response = self.client.post(API+"session", json=credentials | fields)
            self.assertEqual(response.status_code, 401)
            self.assertNotIn("token", response.json())
        login = self.client.post(API+"session", json=dict(credentials, username="admin"))
        self.assertEqual(login.status_code, 200)
        auth = {"Authorization":"Bearer "+login.json()["token"]}
        self.assertEqual(self.client.get(API+"admin/summary", headers=auth).status_code, 200)

    def test_logout(self):
        self.client.delete(API+"session",headers=self.headers["user"])
        self.api("workspace",status=401)

    def test_default_launcher_stays_local(self):
        from unittest.mock import patch
        from backend.api import factory
        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ", {"RIQ_HOME":folder,"RIQ_MONGO_URI":os.environ["RIQ_MONGO_URI"],"RIQ_MONGO_DB":"riq_test_launcher"}, clear=True):
            # An old configuration must not silently enable an external worker.
            (Path(folder)/"uipath.json").write_text(json.dumps({
                "organization":"Demo", "tenant":"Test", "folder":10, "sandbox":True}))
            service = factory()
            with TestClient(service) as client:
                login = dict(role="user", username="user", password=(Path(folder)/"user.txt").read_text().strip())
                token = client.post(API+"session",json=login).json()["token"]
                headers = {"Authorization":"Bearer "+token}
                self.assertEqual(client.get(API+"worker",headers=headers).status_code,404)
                r = client.post(API+"incidents/0/uipath/submit",headers=headers,json={"version":"a"*24})
                self.assertEqual(r.status_code,404)

    @unittest.skipUnless(os.getenv('RIQ_MONGO_DB')=='riq_test','Requires scripts.verify')
    def test_launcher_initialization(self):
        from unittest.mock import patch
        from backend.api import factory
        with tempfile.TemporaryDirectory() as folder, patch.dict('os.environ',{"RIQ_HOME":folder,"RIQ_MONGO_URI":os.environ["RIQ_MONGO_URI"],"RIQ_MONGO_DB":"riq_test_launcher"},clear=True):
            service=factory()
            with TestClient(service) as client:
                self.assertEqual(client.get(API+'health').status_code,200)
                self.assertEqual({p.name for p in Path(folder).glob("*.txt")}, {"admin.txt","user.txt"})
                for role in self.passwords:
                    f=Path(folder)/(role+'.txt')
                    self.assertTrue(f.is_file())
                    if os.name == "posix":
                        self.assertEqual(f.stat().st_mode&0o077,0)
                    pwd=f.read_text().strip()
                    self.assertEqual(client.post(API+'session',json={'role':role,'username':role,'password':pwd}).status_code,200)

class Engine(unittest.TestCase):
    def test_graph(self):
        edges=dependency_graph(FIXTURE)
        self.assertTrue(all(e["po"]=="PO-4821" and e["field"] for e in traverse(edges,"PO-4821")))
        self.assertIn("Supplier · Aster Circuits",[e["source"] for e in traverse(edges,"SO-7816",True)])

    def test_financial_fixture(self):
        m=simulate(FIXTURE[0],dict(delay=7,failed=[]))
        self.assertEqual([m["short"],m["base"]["late"],m["base"]["loss"],m["best"]["total"]],[60,6,1000,250])

    def test_labels(self):
        for example in json.loads((DATA/'ground_truth/notices.json').read_text()):
            with self.subTest(body=example['body']):
                try:
                    idx,delay=parse_notice(example['body'],FIXTURE)
                    self.assertEqual(idx,4)
                except ValueError:
                    delay=None
                self.assertEqual(example['delay'],delay)

    def test_bounds(self):
        for p in FIXTURE:
            for d in range(22):
                for stock in (0,p["qty"]-1,p["qty"]):
                    m=simulate(p,dict(delay=d,failed=[]),stock=stock)
                    self.assertLessEqual(m["best"]["total"],m["base"]["loss"])
                    self.assertTrue(0<=m["base"]["loss"]<=p["cap"])
