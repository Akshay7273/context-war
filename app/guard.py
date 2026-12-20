"""Last boundary before a graded response is sent."""

import json
from decimal import Decimal

from .model import Decision, Result, id_key
from .wire import valid_id


def guarded(result: Result | None, known):
    keys = {(type(i), i) for i in known if valid_id(i)}
    if not keys:
        raise ValueError("no usable source ID")
    try:
        ids = result.evidence
        actual = {(type(i), i) for i in ids}
        if (
            isinstance(result.decision, Decision)
            and type(ids) in (tuple, list)
            and 1 <= len(ids) <= 5
            and len(actual) == len(ids)
            and actual <= keys
        ):
            return {"decision": result.decision.value, "evidence": list(ids)}
    except Exception:
        pass
    # A known ID is mandatory even when the solver is unable to produce a proof.
    return {"decision": Decision.UNKNOWN.value, "evidence": [min((i for _, i in keys), key=id_key)]}


def encode(body):
    # IDs that are JSON numbers need lossless emission (including decimal IDs).
    def scalar(i):
        return str(i) if type(i) is Decimal else json.dumps(i, ensure_ascii=True, allow_nan=False)

    return (
        '{"decision":'
        + scalar(body["decision"])
        + ',"evidence":['
        + ",".join(map(scalar, body["evidence"]))
        + "]}"
    )
