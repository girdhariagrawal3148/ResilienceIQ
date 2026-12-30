import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from scripts import windows


class DesktopLauncher(unittest.TestCase):
    def test_fresh_setup_uses_project_environment_with_spaces(self):
        with tempfile.TemporaryDirectory(prefix="Test folder ") as tmp:
            venv = Path(tmp) / ".venv"
            python = venv / "Scripts" / "python.exe"
            with patch.object(windows, "VENV", venv), patch.object(windows, "PYTHON", python), \
                 patch.object(windows.subprocess, "run") as create, \
                 patch.object(windows.subprocess, "call", return_value=0) as launch:
                self.assertEqual(windows.main("start"), 0)
                create.assert_called_once_with([windows.sys.executable, "-m", "venv", str(venv)], check=True)
                launch.assert_called_once_with([str(python), "-X", "utf8", "-m", "scripts.windows", "start"])

    def test_dependency_check_detects_changed_or_missing_package(self):
        with patch.object(windows, "version", return_value="0"):
            self.assertFalse(windows.dependencies_ready())
        with patch.object(windows, "version", side_effect=windows.PackageNotFoundError):
            self.assertFalse(windows.dependencies_ready())

    def test_workspace_detection_needs_only_health(self):
        with patch("httpx.Client") as client:
            get=client.return_value.__enter__.return_value.get
            health=get.return_value.raise_for_status.return_value.json
            health.return_value=dict(service="ResilienceIQ",mode="orchestrator",storage="mongodb")
            self.assertTrue(windows.workspace_running("http://127.0.0.1:8766/"))
            get.assert_called_once_with("api/v1/health")
            health.return_value={}
            self.assertFalse(windows.workspace_running("http://127.0.0.1:8766/"))

    def test_reopen_existing_login_without_starting_another_service(self):
        with patch.object(windows, "workspace_running", return_value=True), \
             patch("scripts.windows.webbrowser.open") as browser, patch("backend.api.factory") as factory:
            windows.serve()
            browser.assert_called_once_with("http://127.0.0.1:8766/")
            factory.assert_not_called()

    @patch.object(windows, "workspace_running", return_value=False)
    @unittest.skipUnless(os.getenv('RIQ_MONGO_DB')=='riq_test','Requires scripts.verify')
    def test_local_start_uses_fresh_roles_and_keeps_guide_separate(self, _running):
        def run(server):
            self.assertEqual(server.config.host, "127.0.0.1")
            self.assertEqual(server.config.port, 8766)
            with TestClient(server.config.app) as client:
                self.assertEqual(client.get("/api/v1/workspace").status_code, 401)
                self.assertNotIn('name="riq-practice"', client.get("/").text)
                for role in ("user", "admin"):
                    pwd = (Path(folder) / (role + ".txt")).read_text().strip()
                    response = client.post("/api/v1/session", json=dict(role=role, username=role, password=pwd))
                    self.assertEqual(response.status_code, 200)
                server.started = True
                window.assert_called_once_with(target=windows.open_login,
                                               args=(server, "http://127.0.0.1:8766/"), daemon=True)
                windows.open_login(*window.call_args.kwargs["args"])

        with tempfile.TemporaryDirectory(prefix="Local workspace ") as folder, \
             patch.dict(os.environ, {"RIQ_HOME":folder,"RIQ_MONGO_URI":os.environ["RIQ_MONGO_URI"],"RIQ_MONGO_DB":"riq_test_launcher"}, clear=True), \
             patch("uvicorn.Server.run", run), patch("scripts.windows.Thread") as window, \
             patch("scripts.windows.webbrowser.open") as browser, patch("builtins.print"):
            # Only suppress the launcher's background thread. TestClient needs its own threads.
            windows.serve()
            browser.assert_called_once_with("http://127.0.0.1:8766/")
