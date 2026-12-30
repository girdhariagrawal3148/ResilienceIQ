"""Use a fresh database per case on the disposable server managed by scripts.verify."""
import os
import secrets
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.api import create_app


class MongoCase(unittest.TestCase):
    def setUp(self):
        if os.getenv("RIQ_MONGO_DB") != "riq_test":
            self.skipTest("Run scripts.check.sh or python -m scripts.verify for an isolated MongoDB.")
        self.password = secrets.token_hex(12)
        self.passwords = {"user": self.password, "admin": self.password + "!"}
        with patch.dict(os.environ, RIQ_MONGO_DB="riq_test_" + secrets.token_hex(8)):
            self.app = create_app(self.passwords)
        self.db = self.app.state.store
        self.addCleanup(self.db.close)
        self.client = TestClient(self.app, base_url="http://127.0.0.1:8766")
        self.addCleanup(self.client.close)
        self.headers = {role: self.login("session", dict(role=role, clientId=role, password=pwd))
                        for role, pwd in self.passwords.items()}
        self.user = self.auth = self.headers["user"]
        self.admin = self.headers["admin"]

    def login(self, route, fields):
        result = self.client.post("/api/v1/" + route, json=fields)
        self.assertEqual(result.status_code, 200, result.text)
        return {"Authorization": "Bearer " + result.json()["token"]}
