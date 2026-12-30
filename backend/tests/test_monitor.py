import secrets

from backend.tests.mongo_case import MongoCase

BASE = "/api/v1/"
SPEC = dict(process="Invoice validation", objective="Valid invoices posted",
            target=100, seconds=120, threshold=60, loss=2500, channel="Email")


class Accounts(MongoCase):
    def connect(self, headers):
        self.client.post(BASE+"orchestrator/settings", headers=headers,
                         json=dict(organization="org",tenant="tenant",token="test")).raise_for_status()

    def approve(self, route, fields):
        pending = self.client.post(BASE+route, json=fields).json()
        self.assertTrue(pending["pending"])
        self.assertNotIn("token", pending)
        admin = self.login("session", dict(role="admin",clientId="admin",password=self.password+"!"))
        path = BASE+"admin/clients/"+pending["clientId"]+"/approve"
        self.assertEqual(self.client.post(path, headers=self.auth).status_code, 403)
        self.assertEqual(self.client.post(path, headers=admin).status_code, 200)

    def test_manage_clients(self):
        admin = self.login("session",dict(role="admin",clientId="admin",password=self.password+"!"))
        path = BASE+"admin/clients"
        data = dict(clientId="Team1",password=self.password)
        self.assertEqual(self.client.post(path,json=data,headers=self.auth).status_code,403)
        response = self.client.post(path,json=data,headers=admin)
        self.assertEqual(response.json(),[{"id":"local:team1","status":"Pending"}])
        self.assertEqual(self.client.get(path,headers=self.auth).status_code,403)
        self.approve("accounts/login",data)
        auth = self.login("accounts/login",data)
        self.assertEqual(self.client.post(path+"/local:team1/remove",headers=admin).json(),[])
        self.assertEqual(self.client.get(BASE+"workspace",headers=auth).status_code,401)
        self.assertEqual(self.client.post(BASE+"accounts/register",json=data).status_code,409)
        self.assertEqual(self.client.post(BASE+"accounts/login",json=data).status_code,401)

    def test_isolation_and_persistence(self):
        user = dict(username="operator.1",password=self.password)
        self.approve("accounts/register",user)
        headers = self.login("accounts/login", user)
        self.assertEqual(self.client.get(BASE+"admin/summary",headers=headers).status_code,403)
        self.assertEqual(self.client.post(BASE+"accounts/register",json=user).status_code,409)
        self.assertEqual(self.client.post(BASE+"accounts/register",json=dict(user,role="admin")).status_code,422)
        self.assertEqual(self.client.post(BASE+"accounts/login",json=dict(user,password="x"*12)).status_code,401)
        self.connect(headers)
        target = dict(process="Process A",folder=12)
        url = BASE+"orchestrator/"
        self.client.post(url+"targets/add",headers=headers,json=target).raise_for_status()
        self.client.delete(BASE+"session",headers=headers)
        self.assertEqual(self.client.get(url+"settings",headers=headers).status_code,401)
        headers = self.login("accounts/login",user)
        self.connect(headers)
        self.assertEqual(self.client.get(url+"settings",headers=headers).json()["targets"],[target])

    def test_removed_sign_in_routes(self):
        for method, route in [("GET","status"),("POST","start"),("POST","finish")]:
            with self.subTest(route=route):
                response=self.client.request(method, BASE+"accounts/google/"+route)
                self.assertEqual(response.status_code,404)

    def test_only_local_accounts_can_be_approved(self):
        self.db.data.clients.insert_one({"_id":"external:legacy","status":"Pending"})
        path=BASE+"admin/clients"
        self.assertEqual(self.client.get(path,headers=self.admin).json(),[])
        response=self.client.post(path+"/external:legacy/approve",headers=self.admin)
        self.assertEqual(response.status_code,404)
        self.assertEqual(self.client.get(BASE+"admin/summary",headers=self.admin).json()["accounts"],0)

    def test_private_documents_and_profiles(self):
        import base64
        admin = self.login("session",dict(role="admin",username="admin",password=self.password+"!"))
        data = dict(clientId="hotel",password=self.password)
        self.approve("accounts/register",data)
        client = self.login("accounts/login",data)
        self.connect(client)
        self.connect(self.auth)
        url = BASE+"profiles"
        spec = dict(SPEC,process="Hotel booking")
        spec.pop("channel")
        result = self.client.post(url,json=spec,headers=client)
        self.assertEqual(result.status_code,200,result.text)
        path = url+"/"+str(result.json()[0]["id"])+"/documents/design"
        doc = dict(name="design.md",content=base64.b64encode(b"Confirm reservation").decode())
        self.assertEqual(self.client.post(path,json=doc,headers=client).status_code,200)
        self.assertEqual(self.client.get(path,headers=client).json(),doc)
        for invalid in ["../test.md","bad.exe","wrong.pdf","empty.docx"]:
            self.assertEqual(self.client.post(path,json=dict(doc,name=invalid),headers=client).status_code,422)
        self.assertEqual(self.client.get(url,headers=self.auth).json(),[])
        for auth,status in [(admin,403),(self.auth,404)]:
            self.assertEqual(self.client.get(path,headers=auth).status_code,status)
            self.assertEqual(self.client.post(path,json=doc,headers=auth).status_code,status)
        self.client.post(url,json=dict(spec,loss=1234),headers=client)
        self.assertEqual(self.client.get(path,headers=client).json(),doc)
        self.assertEqual(self.client.get(url,headers=client).json()[0]["loss"],1234)

    def test_password_reset_revokes_prior_session(self):
        admin = self.login("session",dict(role="admin",username="admin",password=self.password+"!"))
        data = dict(clientId="desk",password=self.password)
        self.approve("accounts/register",data)
        client = self.login("accounts/login",data)
        path = BASE+"admin/clients/local:desk/password"
        reset = dict(password=secrets.token_hex(14))
        self.assertEqual(self.client.post(path,json=reset,headers=client).status_code,403)
        self.assertEqual(self.client.post(path,json=reset,headers=admin).status_code,200)
        self.assertEqual(self.client.get(BASE+"workspace",headers=client).status_code,401)
        self.assertEqual(self.client.post(BASE+"accounts/login",json=data).status_code,401)
        self.login("accounts/login",data|reset)

    def test_docx_text_and_conflicts(self):
        from backend.process_context import suggestions
        import io,zipfile
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,"w") as z:
            z.writestr("word/document.xml",b'<doc><p><t>Step 1: Charge</t></p><p><t>SLA: 60 s</t></p><p><t>SLA: 3 minutes</t></p></doc>')
        proposal=suggestions("process.docx",stream.getvalue())
        self.assertEqual(proposal["rules"]["steps"],["Charge"])
        self.assertNotIn("seconds",proposal["fields"])
        self.assertIn("Conflicting",proposal["notice"])
