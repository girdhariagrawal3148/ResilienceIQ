"""Local monitor identities. No account can select a workspace role."""
import hashlib

from pydantic import AliasChoices, Field

from .domain import Strict


class Credentials(Strict):
    clientId: str = Field(validation_alias=AliasChoices("clientId", "username"), pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,39}$")
    password: str = Field(min_length=12, max_length=150)


class Password(Strict):
    password: str = Field(min_length=12, max_length=150)


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64*1024*1024)
