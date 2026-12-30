from collections import defaultdict, deque
from contextlib import asynccontextmanager, suppress
import asyncio
from pathlib import Path
from typing import Literal
import os
import secrets
import time
from fastapi import FastAPI, Depends, HTTPException, Header, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import AliasChoices, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import mongo
from .cloud_logs import register_logs
from .domain import Strict
from .store import ROOT


class Login(Strict):
    role: Literal["client", "user", "admin"]
    clientId: str = Field(validation_alias=AliasChoices("clientId","username"), default="", max_length=40, description="Enter the selected role name.")
    password: str = Field(min_length=1,max_length=150)


def create_app(passwords, *, schema_only=False):
    sessions = {}

    def drop_session(key):
        old=sessions.pop(key,None)
        if old and (feed:=old[2].pop("collector",None)) and feed.task:
            loop=feed.task.get_loop()
            if not loop.is_closed():
                loop.call_soon_threadsafe(feed.task.cancel)

    async def expire_sessions():
        while True:
            await asyncio.sleep(30)
            for key, (_, expiry, _) in sessions.copy().items():
                if expiry <= time.time():
                    drop_session(key)

    @asynccontextmanager
    async def lifespan(_):
        cleanup = asyncio.create_task(expire_sessions())
        try:
            yield
        finally:
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup
            active=list(app.state.collectors)
            for task in active:
                task.cancel()
            await asyncio.gather(*active,return_exceptions=True)
            sessions.clear()
            db.close()

    app = FastAPI(title="ResilienceIQ",version="1.1",docs_url=None,redoc_url=None,lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost","127.0.0.1","testserver"])
    db = mongo.MongoStore(schema_only=schema_only)
    app.state.store = db
    attempts = defaultdict(deque)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_, exc):
        err = exc.errors()[0]
        return JSONResponse({"detail":"Invalid "+ ".".join(map(str,err["loc"][1:]))+" · "+err["msg"]},422)

    @app.exception_handler(ValueError)
    async def domain_error(_, exc):
        return JSONResponse({"detail":str(exc)},422)

    @app.middleware("http")
    async def headers(request, call_next):
        if request.method == "POST" and request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail":"Cross-site request blocked."},403)
        if int(request.headers.get("content-length",0)) > 800000:
            return JSONResponse({"detail":"File too large."},413)
        response = await call_next(request)
        response.headers.update({"Referrer-Policy":"no-referrer","Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
                                 "Content-Security-Policy":"default-src 'self'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    def issue(principal):
        token = secrets.token_urlsafe(32)
        sessions["Bearer "+token] = (principal,time.time()+8*3600,{})
        return {"token":token}

    def identity(authorization: str = Header(default="")):
        role, expiry, _ = sessions.get(authorization, (None,0,None))
        if expiry <= time.time():
            drop_session(authorization)
            raise HTTPException(401,"Please sign in again.")
        return role

    def revoke(principal):
        for key, (owner, _, _) in sessions.copy().items():
            if owner == principal:
                drop_session(key)

    mongo.accounts(app,db,issue,identity,revoke)

    @app.exception_handler(mongo.PyMongoError)
    async def unavailable(_,exc):
        return JSONResponse({"detail":"MongoDB unavailable. Check service and permissions."},503)

    def cloud_session(authorization: str = Header(default="")):
        principal = identity(authorization)
        if principal == "admin":
            raise HTTPException(403, "Sign in as a client.")
        session = sessions.get(authorization)
        if not session:
            raise HTTPException(401, "Please sign in again.")
        return principal, session[2]

    register_logs(app, db, cloud_session)

    @app.get("/")
    def home():
        return HTMLResponse((ROOT / "ResilienceIQ.html").read_text(encoding="utf-8").replace("<head>", '<head><meta name="riq-service" content="connected">', 1))

    @app.get("/api/v1/health")
    def health():
        db.data.command("ping")
        return {"service":"ResilienceIQ","storage":"mongodb","mode":"orchestrator","practice":False}

    @app.get("/api/v1/admin/summary")
    def summary(actor=Depends(identity)):
        if actor != "admin":
            raise HTTPException(403, "Admin access required.")
        from .mongo_history import system_summary
        return system_summary(db)

    @app.post("/api/v1/session")
    def login(form: Login):
        role = "user" if form.role == "client" else form.role
        failures = attempts[role]
        while failures and failures[0] < time.time()-60:
            failures.popleft()
        if len(failures)>=8:
            raise HTTPException(429, "Try again in a minute.")
        valid_password = role in passwords and secrets.compare_digest(
            form.password.encode(), passwords[role].encode())
        if not valid_password or form.clientId.lower() not in (("client", "user") if role == "user" else ("admin",)):
            failures.append(time.time())
            raise HTTPException(401, "Incorrect ID or password.")
        return issue(role)

    @app.delete("/api/v1/session")
    def logout(authorization: str=Header(default=""),actor=Depends(identity)):
        drop_session(authorization)
        return Response(status_code=204)

    @app.get("/api/v1/workspace")
    def workspace(actor=Depends(identity)):
        return dict(actor=actor, catalog=[], items=[])

    return app


def factory():
    directory=Path(os.environ.get("RIQ_HOME",ROOT / ".runtime"))
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    passwords={}
    for role in ("user","admin"):
        pwd=os.environ.get("RIQ_"+role.upper()+"_PASSWORD")
        if not pwd:
            file=directory/(role+".txt")
            if not file.exists():
                with open(file,"x",opener=lambda path,flags:os.open(path,flags,0o600)) as f:
                    f.write(secrets.token_urlsafe(16)+"\n")
            pwd=file.read_text().strip()
        passwords[role]=pwd
    if len(set(passwords.values()))!=2 or any(len(p)<12 for p in passwords.values()):
        raise RuntimeError("Use two different passwords of at least 12 characters.")
    return create_app(passwords)
