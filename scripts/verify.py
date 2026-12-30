"""Run both test suites against a disposable loopback MongoDB instance."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pymongo import MongoClient
from pymongo.errors import PyMongoError


@contextmanager
def temporary_mongo():
    binary=os.getenv("RIQ_MONGOD") or shutil.which("mongod")
    if not binary and os.name=="nt":
        binary=next(iter(sorted(Path("C:/Program Files/MongoDB/Server").glob("*/bin/mongod.exe"),reverse=True)),None)
    if not binary:
        raise RuntimeError("Install MongoDB Server or set RIQ_MONGOD to its mongod executable to run tests.")
    with tempfile.TemporaryDirectory(prefix="riq-check-") as folder:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        uri=f"mongodb://127.0.0.1:{port}"
        proc=subprocess.Popen([str(binary),"--dbpath",folder,"--bind_ip","127.0.0.1","--port",str(port),
                               "--logpath",str(Path(folder)/"server.log"),"--wiredTigerCacheSizeGB","0.25"],
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            with MongoClient(uri,serverSelectionTimeoutMS=400) as client:
                for _ in range(50):
                    if proc.poll() is not None:
                        raise RuntimeError("Isolated MongoDB test process exited.")
                    try:
                        client.admin.command("ping")
                        if client.admin.command("serverStatus")["pid"]!=proc.pid:
                            raise RuntimeError("Unexpected MongoDB server. Tests cancelled.")
                        break
                    except PyMongoError:
                        time.sleep(.1)
                else:
                    raise RuntimeError("Isolated MongoDB did not become ready.")
            yield uri
        finally:
            proc.terminate()
            proc.wait(timeout=15)


if __name__=="__main__":
    with temporary_mongo() as uri:
        env=dict(os.environ,RIQ_MONGO_URI=uri,RIQ_MONGO_DB="riq_test",RIQ_PYTHON=sys.executable)
        subprocess.run([sys.executable,"-m","unittest","discover","-s","backend/tests"],env=env,check=True)
        subprocess.run([shutil.which("npm.cmd" if os.name=="nt" else "npm"),"test"],cwd="frontend",env=env,check=True)
