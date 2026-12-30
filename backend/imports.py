"""Bounded imports of flat, preallocated synthetic batches."""
import csv
import io
import json
import zipfile
import re
from xml.etree import ElementTree
from pydantic import ValidationError
from .domain import ALL_DAYS, Order


def worksheet(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        if len(book.infolist()) > 100 or sum(e.file_size for e in book.infolist()) > 4_000_000:
            raise ValueError("Workbook too large.")
        def xml(path):
            data = book.read(path)
            if b"<!" in data or b"\x00" in data:
                raise ValueError("Only simple UTF-8 worksheets are accepted.")
            return ElementTree.fromstring(data)
        sheets = [s for s in book.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", s)]
        if len(sheets) != 1:
            raise ValueError("Upload one sheet with one header row.")
        strings = []
        if "xl/sharedStrings.xml" in book.namelist():
            strings = ["".join(x.itertext()) for x in xml("xl/sharedStrings.xml")]
        for row in xml(sheets[0]).findall(".//{*}sheetData/{*}row"):
            values = []
            for cell in row.findall("{*}c"):
                ref = cell.get("r", "")
                if not ref or ref[0] != chr(65 + len(values)) or not ref[1:].isdigit() or len(values) >= 24:
                    raise ValueError("Missing cells or unexpected columns.")
                if cell.find("{*}f") is not None:
                    raise ValueError("Formulas are unsupported. Paste values first.")
                val = cell.findtext("{*}v", "")
                if cell.get("t") == "s":
                    if not val.isdigit():
                        raise ValueError("Invalid workbook string.")
                    val = strings[int(val)]
                elif cell.get("t") == "inlineStr":
                    val = "".join(cell.itertext())
                values.append(val)
            yield values


def read_rows(raw, kind):
    if len(raw) > 500000:
        raise ValueError("Maximum file size is 500 KB.")
    if kind == "json":
        rows = json.loads(raw.decode("utf-8-sig"))
    else:
        if kind not in ("csv", "xlsx"):
            raise ValueError("Use CSV, JSON or XLSX.")
        grid = worksheet(raw) if kind == "xlsx" else csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        header = [s.strip() for s in next(grid, [])]
        if not header or len(set(header)) != len(header):
            raise ValueError("Missing or duplicate column headers.")
        rows = [dict(zip(header, row, strict=True)) for row in grid if row]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100 or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Expected 1–100 record objects.")
    return rows


def validate(rows, existing):
    result = []
    for index, raw in enumerate(rows, 1):
        row = {}
        for name, value in raw.items():
            if name == "client":
                if "customer" in raw:
                    raise ValueError(f"Row {index} · duplicate client field.")
                name = "customer"
            if isinstance(value, str):
                value = value.strip()
                if name in ("po", "order", "batch", "component"):
                    value = value.upper()
                if name in Order.model_fields and Order.model_fields[name].annotation is int and value.isdecimal():
                    value = int(value)
            row[name] = value
        try:
            row = Order.model_validate(row).model_dump()
        except ValidationError as e:
            err = e.errors()[0]
            raise ValueError(f"Row {index} · {'.'.join(map(str, err['loc'])).replace('customer','client')} {err['msg']}") from None
        for other in existing + result:
            if other["resource"].casefold() == row["resource"].casefold():
                if set(other.get("productionDays", ALL_DAYS).split()).intersection(row["productionDays"].split()):
                    raise ValueError(f"Row {index} · resource already allocated on overlapping production days.")
        for key in ("po", "order", "batch", "component"):
            if any(other[key].casefold() == row[key].casefold() for other in existing + result):
                raise ValueError(f"Row {index} · {key} already allocated. Shared lots or resources require review.")
        if not re.fullmatch(r"CMP-[A-Z0-9-]+", row["component"]) or not re.fullmatch(r"WO-[A-Z0-9-]+",row["batch"]):
            raise ValueError(f"Row {index} · expected CMP- and WO- identifiers.")
        result.append(row)
    return result
