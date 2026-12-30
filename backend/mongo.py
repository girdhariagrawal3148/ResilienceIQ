"""Native local MongoDB persistence. Credentials live outside the database."""
import base64
import os
import re
import secrets
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError

from .accounts import Credentials, Password, password_hash
from .processes import Document, Profile, validated
from .process_context import suggestions
from .store import now


class MongoStore:
    def __init__(self, *, schema_only=False):
        uri=os.getenv("RIQ_MONGO_URI","mongodb://127.0.0.1:27017")
        name=os.getenv("RIQ_MONGO_DB","resilienceiq")
        self.client = None
        try:
            host=urlsplit(uri)
            if (host.scheme!="mongodb" or host.hostname not in ("127.0.0.1","localhost","::1")
                    or "," in host.netloc or not re.fullmatch("[a-zA-Z0-9_-]{1,60}",name)
                    or name.lower() in ("admin","local","config")):
                raise ValueError()
            self.client=MongoClient(uri,connect=False,directConnection=True,serverSelectionTimeoutMS=3500,
                                    socketTimeoutMS=15000,appname="ResilienceIQ",w="majority")
            self.data=self.client[name]
            if schema_only:
                return
            self.data.command("ping")
            if self.data.migration.find_one({"complete":False}):
                self.close()
                raise RuntimeError("Incomplete MongoDB import. Restore a verified backup before starting the service.")
            for table,keys,unique in [
                ("profiles",["owner","process"],True),("profiles",["id"],True),
                ("targets",["client","folder","process"],True),("events",["scope","stamp"],False),
                ("outcomes",["scope","job"],True),("outcomes",["scope","checked"],False),
                ("reviews",["scope","stamp"],False),("feeds",["client"],False),
                ("cases",["client","updated"],False),("cases",["client","reference"],True),
                ("policies",["client","process","folder"],True)]:
                self.data[table].create_index([(k,1) for k in keys],unique=unique)
        except (PyMongoError,ValueError,TypeError):
            if self.client is not None:
                self.close()
            raise RuntimeError("Cannot initialize local MongoDB. Check RIQ_MONGO_URI, RIQ_MONGO_DB and database permissions.") from None

    def close(self):
        self.client.close()


def accounts(app,store,issue,identity,revoke):
    from collections import deque
    from time import monotonic
    from threading import Lock
    users=store.data.clients
    attempts=deque()
    lock=Lock()

    def limit():
        with lock:
            while attempts and attempts[0]<monotonic()-60:
                attempts.popleft()
            if len(attempts)>=20:
                raise HTTPException(429,"Try again in a minute.")
            attempts.append(monotonic())

    def admin(actor=Depends(identity)):
        if actor!="admin":
            raise HTTPException(403,"Admin access required.")

    @app.get("/api/v1/admin/clients",dependencies=[Depends(admin)])
    def directory():
        return [dict(id=u["_id"],status=u["status"]) for u in
                users.find({"_id":{"$regex":"^local:"},"status":{"$ne":"Removed"}},{"status":1}).sort([("status",-1),("_id",1)])]

    @app.post("/api/v1/admin/clients/{principal}/password",dependencies=[Depends(admin)])
    def reset(principal:str,form:Password):
        limit()
        salt=secrets.token_bytes(16)
        if not principal.startswith("local:") or not users.update_one(
                {"_id":principal,"status":{"$ne":"Removed"}},
                {"$set":dict(salt=salt,digest=password_hash(form.password,salt))}).matched_count:
            raise HTTPException(404,"Local client unavailable.")
        revoke(principal)
        return directory()

    @app.post("/api/v1/admin/clients/{principal}/{operation}",dependencies=[Depends(admin)])
    def manage(principal:str,operation:Literal["approve","remove"]):
        if not principal.startswith("local:"):
            raise HTTPException(404,"Local client unavailable.")
        change={"$set":{"status":"Approved" if operation=="approve" else "Removed"}}
        if operation=="remove":
            change["$unset"]={"salt":"","digest":""}
        if not users.update_one({"_id":principal,"status":{"$ne":"Removed"}},change).modified_count:
            raise HTTPException(409,"Client unavailable or already updated.")
        if operation=="remove":
            revoke(principal)
        return directory()

    def access(principal,digest):
        user=users.find_one({"_id":principal,"digest":digest},{"status":1})
        if not user or user["status"]=="Removed":
            raise HTTPException(403,"Account unavailable.")
        if user["status"]!="Approved":
            return dict(pending=True,clientId=principal)
        return dict(**issue(principal),clientId=principal)

    @app.post("/api/v1/admin/clients",dependencies=[Depends(admin)])
    @app.post("/api/v1/accounts/register")
    @app.post("/api/v1/accounts/login")
    def local(form:Credentials,request:Request):
        limit()
        name=form.clientId.lower()
        adding=request.url.path.endswith("/clients")
        register=adding or request.url.path.endswith("/register")
        if name in ("user","admin") or (register and name=="client"):
            raise HTTPException(409,"Reserved account ID.")
        principal="local:"+name
        old=users.find_one({"_id":principal}) if not register else None
        salt=(old or {}).get("salt",secrets.token_bytes(16))
        digest=password_hash(form.password,salt)
        if register:
            try:
                users.insert_one(dict(_id=principal,status="Pending",salt=salt,digest=digest))
            except DuplicateKeyError:
                raise HTTPException(409,"Choose another client ID.") from None
            if adding:
                return directory()
        elif not old or not secrets.compare_digest(old.get("digest",b""),digest):
            raise HTTPException(401,"Incorrect client ID or password.")
        return access(principal,digest)


def register_profiles(app,store,operator):
    profiles=store.data.profiles

    @app.get("/api/v1/profiles")
    def listing(owner=Depends(operator)):
        result=[]
        for row in profiles.find({"owner":owner},{"docs.working.data":0,"docs.design.data":0}).sort("id",-1):
            result.append(dict(id=row["id"],**row["spec"],documents=list(row.get("docs",{}).values())))
        return result

    @app.post("/api/v1/profiles")
    def save(spec:Profile,owner=Depends(operator)):
        profiles.update_one(dict(owner=owner,process=spec.process),
            {"$set":{"spec":spec.model_dump()},"$setOnInsert":{"id":secrets.randbelow(2**52)+1}},upsert=True)
        return listing(owner)

    route="/api/v1/profiles/{pid}/documents/{kind}"

    def document(owner,pid,kind):
        row=profiles.find_one(dict(owner=owner,id=pid))
        doc=(row or {}).get("docs",{}).get(kind)
        if not doc:
            raise HTTPException(404,"Document unavailable.")
        return doc

    @app.post(route)
    def upload(pid:int,kind:Literal["working","design"],doc:Document,owner=Depends(operator)):
        raw=validated(doc)
        saved=dict(name=doc.name,kind=kind,data=raw,stamp=now(),analysis=suggestions(doc.name,raw))
        if not profiles.update_one(dict(owner=owner,id=pid),{"$set":{"docs."+kind:saved}}).matched_count:
            raise HTTPException(404,"Process unavailable.")
        return listing(owner)

    @app.post(route+"/analyze")
    def analyze(pid:int,kind:Literal["working","design"],owner=Depends(operator)):
        doc=document(owner,pid,kind)
        key="docs."+kind
        analysis=suggestions(doc["name"],doc["data"])
        if not profiles.update_one({"owner":owner,"id":pid,key+".data":doc["data"]},
                                   {"$set":{key+".analysis":analysis}}).matched_count:
            raise HTTPException(409,"Document changed.")
        return listing(owner)

    @app.get(route)
    def download(pid:int,kind:Literal["working","design"],owner=Depends(operator)):
        doc=document(owner,pid,kind)
        return dict(name=doc["name"],content=base64.b64encode(doc["data"]).decode())
