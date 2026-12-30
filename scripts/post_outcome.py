"""Run only in the independent business reconciliation process on the app host."""
import argparse
import hashlib
import hmac
import os
from pathlib import Path
import httpx


def submit(file,port):
    secret=os.environ.get("RIQ_OUTCOME_SECRET","")
    if len(secret)<32:
        raise SystemExit("Configure the independent verification secret first.")
    raw=file.read_bytes()
    if len(raw)>100000:
        raise SystemExit("Receipt exceeds 100 KB.")
    signature=hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
    try:
        response=httpx.post(f"http://127.0.0.1:{port}/api/v1/resilience/outcomes",content=raw,
            headers={"Content-Type":"application/json","X-RIQ-Signature":signature},
            follow_redirects=False,trust_env=False,timeout=15)
        if response.status_code!=200:
            raise SystemExit(f"Receipt rejected (HTTP {response.status_code}). Check the case and evidence.")
        print("Business verification",response.json()["phase"])
    except (httpx.HTTPError,ValueError,KeyError):
        raise SystemExit("Unable to confirm receipt. Check case state before retrying.") from None


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("--port",type=int,choices=(8765,8766),default=8766)
    options=parser.parse_args()
    submit(options.file,options.port)
