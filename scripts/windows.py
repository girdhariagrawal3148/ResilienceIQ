"""Windows entry point. Only the Python standard library is needed for setup."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import os
import shutil
import subprocess
import sys
from threading import Thread
import time
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / "backend" / "requirements.txt"
VENV = ROOT / ".venv"
PYTHON = VENV / "Scripts" / "python.exe" if os.name == "nt" else VENV / "bin" / "python"


def dependencies_ready():
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        pin = line.strip()
        if not pin or pin.startswith("#"):
            continue
        name, exact, release = pin.partition("==")
        try:
            if not exact or version(name) != release:
                return False
        except PackageNotFoundError:
            return False
    return True


def open_login(server, url):
    for _ in range(300):
        if server.started:
            webbrowser.open(url)
            return
        time.sleep(0.1)


def workspace_running(url):
    import httpx
    try:
        with httpx.Client(base_url=url, timeout=1, trust_env=False) as client:
            health = client.get("api/v1/health").raise_for_status().json()
            return (isinstance(health, dict) and health.get("service") == "ResilienceIQ"
                    and health.get("mode") == "orchestrator" and health.get("storage") == "mongodb")
    except (httpx.HTTPError, ValueError):
        return False


def serve():
    import uvicorn
    from backend.api import factory

    url = "http://127.0.0.1:8766/"
    if workspace_running(url):
        print("Opening the running ResilienceIQ workspace at", url, flush=True)
        webbrowser.open(url)
        return
    app = factory()
    print("Sign in at", url, flush=True)
    print("Local role files are in",
          os.environ.get("RIQ_HOME", ROOT / ".runtime"), flush=True)
    print("Leave this window open. Press Ctrl+C here to stop.", flush=True)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8766, access_log=False))
    Thread(target=open_login, args=(server, url), daemon=True).start()
    try:
        server.run()
    finally:
        app.state.store.close()


def check():
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        sys.exit("Install Node.js 24 with npm, open a new terminal and run Check.bat again.")
    frontend = ROOT / "frontend"
    os.environ["RIQ_PYTHON"] = sys.executable
    if not (frontend / "node_modules" / "typescript" / "package.json").is_file():
        subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=frontend, check=True)
    subprocess.run([npm, "run", "build"], cwd=frontend, check=True)
    subprocess.run([sys.executable, "-m", "scripts.verify"], check=True)
    print("Build and tests passed.")


def main(action):
    os.chdir(ROOT)
    if sys.version_info < (3, 11):
        sys.exit("Install Python 3.11 or newer. The reference build uses Python 3.15.")
    if action not in ("start", "check"):
        sys.exit("Choose start or check.")
    if Path(sys.prefix).resolve() != VENV.resolve():
        if not PYTHON.is_file():
            print("Creating this project's private Python environment...", flush=True)
            subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
        return subprocess.call([str(PYTHON), "-X", "utf8", "-m", "scripts.windows", action])
    if not dependencies_ready():
        print("Installing Python packages. This step needs internet access.", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(REQUIREMENTS)], check=True)
    if action == "check":
        check()
    else:
        serve()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1] if len(sys.argv) == 2 else "start"))
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except KeyboardInterrupt:
        sys.exit(0)
