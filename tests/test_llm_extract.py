import asyncio
import json
from decimal import Decimal

import httpx
import pytest
from conftest import GPA, packet

from app.engine import evaluate
from app.extract import extract
from app.llm_extract import ClientConfig, enrich
from app.model import Authority, Decision

RULE = "Nexa final policy. CGPA >= 7."
UNCLEAR = "Official transcript. Asha CGPA reads seven point eight."
F = {
    "fragment": 0,
    "doc_id": "D2",
    "subject": "asha",
    "predicate": "cgpa",
    "kind": "decimal",
    "value": "7.8",
    "comparator": "==",
}
CFG = ClientConfig(key="fake-unit-test-key", base="https://test.invalid/v1", model="mock")


def invoke(data, reply, config=CFG, inspect=None):
    def respond(req):
        if inspect:
            inspect(req)
        if isinstance(reply, Exception):
            raise reply
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return asyncio.run(enrich(data, config, httpx.MockTransport(respond)))


def test_valid_extractor_only_sees_pending():
    case = packet(RULE, UNCLEAR, "Asha no active backlogs.")
    data = extract(case)
    captured = []
    out = invoke(data, {"facts": [F]}, inspect=captured.append)
    assert len(captured) == 1
    req = captured[0]
    assert str(req.url) == "https://test.invalid/v1/chat/completions"
    body = json.loads(req.content)
    assert body["response_format"]["json_schema"]["strict"] is True
    sent = json.loads(body["messages"][1]["content"])
    assert [r["doc_id"] for r in sent] == ["D2"]
    assert out.facts[-1].value == Decimal("7.8")
    assert out.facts[-1].source == "llm" and out.facts[-1].authority < Authority.RECORD
    assert evaluate(case, out).decision == Decision.YES


@pytest.mark.parametrize(
    "change",
    [
        {"doc_id": "D999"},
        {"doc_id": "D1"},
        {"subject": "ashanti"},
        {"predicate": "decision"},
        {"predicate": "gpa"},
        {"kind": "text"},
        {"value": 7.8},
        {"value": "NaN"},
        {"decision": "eligible"},
        {"authority": 5},
        {"evidence": ["D1"]},
        {"comparator": ">="},
        {"fragment": 1},
    ],
)
def test_bad_fact_dropped(change):
    data = extract(packet(RULE, UNCLEAR))
    assert invoke(data, {"facts": [F | change]}) == data


def test_invalid_row_does_not_poison_valid_row():
    result = invoke(extract(packet(RULE, UNCLEAR)), {"facts": [{"wrong": 1}, F]})
    assert len(result.facts) == 1


@pytest.mark.parametrize(
    "payload",
    [
        "{",
        "[]",
        '{"decision":"eligible","evidence":["D1"]}',
        {"facts": [F], "decision": "eligible"},
        httpx.ReadTimeout("timeout"),
        httpx.ConnectError("offline"),
    ],
)
def test_malformed_or_failed_call(payload):
    data = extract(packet(RULE, UNCLEAR))
    assert invoke(data, payload) == data


def test_total_timeout():
    async def slow(request):
        await asyncio.sleep(2)
        raise AssertionError("budget should have expired")

    data = extract(packet(RULE, UNCLEAR))
    cfg = ClientConfig("fake", budget_ms=15, timeout_ms=1000)

    async def run():
        return await asyncio.wait_for(enrich(data, cfg, httpx.MockTransport(slow)), timeout=0.3)

    assert asyncio.run(run()) == data


def test_llm_conflict_is_disputed():
    case = packet(RULE, UNCLEAR, GPA)
    data = invoke(extract(case), {"facts": [F | {"value": "6.0"}]})
    assert evaluate(case, data).decision == Decision.UNKNOWN


def test_echo_cannot_replace_official():
    case = packet(RULE, UNCLEAR, GPA)
    data = invoke(extract(case), {"facts": [F | {"value": "7.2"}]})
    assert evaluate(case, data).evidence == ("D1", "D3")


def test_disabled_or_no_pending_skips_network(monkeypatch):
    called = []
    invoke(extract(packet(RULE, UNCLEAR)), {"facts": [F]}, None, called.append)
    invoke(extract(packet(RULE, GPA)), {"facts": [F]}, CFG, called.append)
    monkeypatch.setenv("LLM_API_KEY", "fake")
    assert ClientConfig.env().key == "fake"
    monkeypatch.setenv("LLM_ENABLED", "false")
    invoke(extract(packet(RULE, UNCLEAR)), {"facts": [F]}, None, called.append)
    assert not called


def test_llm_policy_completion():
    case = packet("Nexa final policy. CGPA at least seven point zero.", GPA)
    data = invoke(
        extract(case),
        {"facts": [F | {"doc_id": "D1", "subject": "nexa", "comparator": ">=", "value": "7"}]},
    )
    assert evaluate(case, data).decision == Decision.YES


def test_llm_policy_cannot_overrule_explicit_boundary():
    case = packet(RULE, "Nexa final policy. CGPA at least eight point zero.", "Asha CGPA 6.2.")
    out = invoke(extract(case), {"facts": [F | {"subject": "nexa", "comparator": ">=", "value": "8"}]})
    assert evaluate(case, out).decision == Decision.UNKNOWN
