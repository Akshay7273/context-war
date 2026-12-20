"""One adapter for the varying packet spellings. Keep exact original identifiers."""

import json
import re
from decimal import Decimal

from .model import ID, Document, Packet, Settings, id_key


class BadPacket(ValueError):
    pass


def _unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise BadPacket("duplicate key")
        result[k] = v
    return result


def decode(data: bytes):
    def invalid(_):
        raise BadPacket("invalid number")

    return json.loads(
        data.decode("utf-8"), parse_float=Decimal, parse_constant=invalid, object_pairs_hook=_unique
    )


def pick(obj, *keys, default=None):
    return next((obj[k] for k in keys if k in obj), default)


def valid_id(x) -> bool:
    if type(x) is str:
        return bool(x.strip()) and not re.search(r"[\ud800-\udfff]", x)
    return type(x) is int or (type(x) is Decimal and x.is_finite())


def _doc(item, index: int) -> Document:
    if isinstance(item, str):
        match = re.match(r"^\s*\[?([\w.-]{1,80})\]?\s*:\s*(.*)$", item, re.S)
        if match and (any(c.isdigit() for c in match[1]) or item.lstrip().startswith("[")):
            return Document(match[1], match[2])
        return Document(f"D{index}", item)
    if not isinstance(item, dict):
        raise BadPacket("invalid document")
    uid = pick(item, "id", "doc_id", "document_id")
    body = pick(item, "text", "content", "body")
    if not valid_id(uid) or not isinstance(body, str):
        raise BadPacket("invalid ID or text")

    def meta(*names):
        val = pick(item, *names)
        return str(val) if type(val) in (str, int) else ""

    refs = pick(item, "corrects", "supersedes", "replaces", default=[])
    refs = refs if isinstance(refs, list) else [refs]
    return Document(
        uid,
        body,
        meta("subject", "student", "student_name"),
        meta("drive", "company"),
        meta("cohort", "batch"),
        meta("authority", "type", "source_type"),
        meta("scope", "round"),
        tuple(x for x in refs if valid_id(x)),
    )


def _items(payload):
    data = (
        pick(payload, "documents", "docs", "records", "context") if isinstance(payload, dict) else None
    )
    if not isinstance(data, list) or not data:
        raise BadPacket("no documents")
    return data


def adapt(payload, settings=Settings()) -> Packet:
    data = _items(payload)
    question = pick(payload, "question", "prompt", "query")
    if not isinstance(question, str) or not question.strip():
        raise BadPacket("missing question")
    docs = tuple(_doc(row, i) for i, row in enumerate(data, 1))
    if len({d.id for d in docs}) != len(docs):
        raise BadPacket("duplicate ID")
    key = pick(payload, "case_id", "id")
    return Packet(key if valid_id(key) else None, question, docs, settings)


def salvage(payload) -> tuple[ID, ...]:
    try:
        items = _items(payload)
    except BadPacket:
        return ()
    ids = set()
    for i, item in enumerate(items, 1):
        if isinstance(item, str):
            uid = _doc(item, i).id
        elif isinstance(item, dict):
            uid = pick(item, "id", "doc_id", "document_id")
        else:
            continue
        if valid_id(uid):
            ids.add(uid)
    return tuple(sorted(ids, key=id_key))
