"""MongoDB startup, outage and durable storage contracts."""
from datetime import datetime, timezone
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pymongo.errors import ConnectionFailure, DuplicateKeyError

from backend.api import create_app
from backend import mongo_history as history
from backend.mongo import MongoStore
from backend.tests.mongo_case import MongoCase


class Configuration(unittest.TestCase):
    def test_invalid_configuration_fails_before_connecting(self):
        for changes in (dict(RIQ_MONGO_DB="admin"), dict(RIQ_MONGO_DB=""),
                        dict(RIQ_MONGO_URI="file:///workspace.db"),
                        dict(RIQ_MONGO_URI="mongodb://remote.invalid:27017")):
            with self.subTest(changes=changes), patch.dict(os.environ, **changes), patch("backend.mongo.MongoClient") as client:
                with self.assertRaisesRegex(RuntimeError, "local MongoDB"):
                    create_app({})
                client.assert_not_called()

    def test_failed_startup_closes_client_and_redacts_driver_error(self):
        with patch("backend.mongo.MongoClient") as factory:
            client = factory.return_value
            client.__getitem__.return_value.command.side_effect = ConnectionFailure("private connection details")
            with self.assertRaises(RuntimeError) as error:
                create_app({})
            self.assertNotIn("private", str(error.exception))
            client.close.assert_called_once()


class Storage(MongoCase):
    def test_health_requires_a_live_server(self):
        url = "/api/v1/health"
        self.assertEqual(self.client.get(url).json()["storage"], "mongodb")
        with patch.object(self.db.data, "command", side_effect=ConnectionFailure("private host")):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private", response.text)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_incomplete_import_blocks_startup(self):
        self.db.data.migration.insert_one({"complete": False})
        with patch.dict(os.environ, RIQ_MONGO_DB=self.db.data.name):
            with self.assertRaisesRegex(RuntimeError, "Incomplete MongoDB"):
                MongoStore()

    def test_unique_targets_are_scoped_to_client_and_folder(self):
        targets = self.db.data.targets
        target = dict(client="first", process="booking", folder=2)
        targets.insert_one(target.copy())
        with self.assertRaises(DuplicateKeyError):
            targets.insert_one(target.copy())
        targets.insert_one(dict(target, client="second"))
        targets.insert_one(dict(target, folder=3))
        self.assertEqual(targets.count_documents({}), 3)

    def test_restart_preserves_masked_history_cursor_and_verified_outcomes(self):
        stamp = datetime.now(timezone.utc)
        event = dict(id="one", time=stamp.isoformat(), job="private job", level="Info", message="private log")
        history.archive(self.db, "scope", [event], stamp)
        history.observed(self.db, "scope", ("job", "cohort", True), dict(State="Running"), 75)
        history.observed(self.db, "scope", ("job", "cohort", False), dict(State="Successful"))
        name = self.db.data.name
        self.db.close()
        with patch.dict(os.environ, RIQ_MONGO_DB=name):
            app = create_app(self.passwords)
        with TestClient(app):
            store = app.state.store
            history.archive(store, "scope", [event], None)
            self.assertEqual(history.load_cursor(store, "scope"), stamp)
            self.assertEqual(history.api_results(store, "scope")["verified"], 1)
            data = history.archive_view(store, "scope")
            self.assertEqual(data["total"], 1)
            self.assertNotIn("private", str(data))
            self.assertEqual(history.archive_view(store, "another")["total"], 0)
