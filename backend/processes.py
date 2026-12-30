"""Client process definitions and private reference documents."""
import base64
import binascii
import io
import zipfile

from fastapi import HTTPException
from pydantic import Field

from .domain import Strict, Text
from .process_context import Rules


class Definition(Strict):
    process: Text
    objective: Text
    target: int = Field(ge=1, le=10**8)
    seconds: int = Field(ge=10, le=604800)
    loss: int = Field(ge=0, le=10**9)
    threshold: int = Field(ge=1, le=100)


class Profile(Definition):
    rules: Rules = Field(default_factory=Rules)


class Document(Strict):
    name: str = Field(pattern=r"^[\w][\w .()-]{0,110}\.(pdf|docx|txt|md)$")
    content: str = Field(min_length=1, max_length=666668)


def validated(doc):
    try:
        raw = base64.b64decode(doc.content, validate=True)
        if not 0 < len(raw) <= 500000:
            raise ValueError
        if doc.name.endswith(".pdf"):
            if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-1024:]:
                raise ValueError
        elif doc.name.endswith(".docx"):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if not {"[Content_Types].xml", "word/document.xml"} <= set(z.namelist()):
                    raise ValueError
        elif b"\x00" in raw or not raw.decode("utf-8-sig").strip():
            raise ValueError
        return raw
    except (ValueError, binascii.Error, zipfile.BadZipFile, OSError):
        raise HTTPException(422, "Choose a valid PDF, DOCX or UTF-8 text file up to 500 KB.") from None
