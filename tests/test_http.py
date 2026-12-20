import json

import pytest
from conftest import GPA, Q, request

from app import main
from app.guard import guarded
from app.model import Decision, Result


def test_contract(demo):
    r = request(json=demo)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/json"
    assert r.json() == {"decision": "eligible", "evidence": ["D1", "D3", "D5"]}


@pytest.mark.parametrize(
    "q,d,uid,t",
    [
        ("question", "docs", "id", "body"),
        ("query", "records", "doc_id", "content"),
        ("prompt", "context", "document_id", "text"),
        ("prompt", "documents", "id", "text"),
    ],
)
def test_aliases(q, d, uid, t):
    payload = {"id": "q", q: Q, d: [{uid: 7, t: "Nexa final policy CGPA >= 7"}, {uid: "7", t: GPA}]}
    assert request(json=payload).json() == {"decision": "eligible", "evidence": [7, "7"]}


def test_prefixed_and_unprefixed_strings():
    r = request(json={"question": Q, "context": ["D50: Nexa final policy CGPA >= 7", GPA]})
    assert r.json() == {"decision": "eligible", "evidence": ["D2", "D50"]}


def test_decimal_id_lossless():
    raw = b'{"question":"Is Asha eligible for Nexa?","docs":[{"id":1.000000000000001,"text":"Nexa final policy CGPA >= 7"},{"id":0,"text":"Asha CGPA 8"}]}'
    assert request(content=raw).text == '{"decision":"eligible","evidence":[0,1.000000000000001]}'


def test_internal_failure_is_guarded(monkeypatch, demo):
    def crash(packet):
        raise RuntimeError("sensitive detail")

    monkeypatch.setattr(main, "solve", crash)
    r = request(json=demo)
    assert r.status_code == 200
    assert r.json() == {"decision": "insufficient_info", "evidence": ["D1"]}


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        Result(Decision.YES, ()),
        Result(Decision.YES, ("D2", "D2")),
        Result(Decision.YES, ("D1",)),
        Result(Decision.YES, (True,)),
        Result(Decision.YES, tuple(range(1, 7))),
        Result("typo", (1,)),
    ],
)
def test_guard_rejects_invalid(bad):
    assert guarded(bad, [1, 2, 3, 4, 5, 6]) == {"decision": "insufficient_info", "evidence": [1]}


def test_duplicate_id_safe(demo):
    demo["documents"][1]["id"] = "D1"
    r = request(json=demo)
    assert r.status_code == 200
    assert r.json() == {"decision": "insufficient_info", "evidence": ["D1"]}


@pytest.mark.parametrize("raw", [b"", b"{", b'{"x":NaN}', b'{"x":1,"x":2}', b"\xff"])
def test_invalid_json(raw):
    r = request(content=raw)
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_JSON"


@pytest.mark.parametrize("obj", [{}, None, {"docs": []}, {"docs": [{"id": None, "text": "test"}]}])
def test_no_document(obj):
    r = request(content=json.dumps(obj))
    assert r.status_code == 422 and "error" in r.json()


def test_guard_salvages_structural_issue():
    r = request(json={"prompt": Q, "records": [{"document_id": 0, "content": None}]})
    assert r.status_code == 200 and r.json() == {"decision": "insufficient_info", "evidence": [0]}


def test_content_and_size(demo, monkeypatch):
    assert request(content=json.dumps(demo)).status_code == 200
    assert (
        request(json=demo, headers={"Content-Type": "application/json; charset=utf-8"}).status_code
        == 200
    )
    assert request(content="{}", headers={"Content-Type": "text/plain"}).status_code == 415
    monkeypatch.setenv("MAX_BODY_BYTES", "16")
    assert request(json=demo).status_code == 413


def test_methods():
    assert request("GET").status_code == 405
    assert request("POST", "/no-such-path").status_code == 404
    assert request("GET", "/health").json() == {"status": "ok"}
    assert "/api/context-war" in request("GET", "/").text


def test_reused_case_id_no_state(demo):
    before = request(json=demo)
    demo["documents"][2]["text"] = "Asha CGPA 6.5."
    assert request(json=demo).json()["decision"] == "ineligible"
    demo["documents"][2]["text"] = GPA
    assert before.content == request(json=demo).content


def test_enabled_path_and_baseline_recovery(monkeypatch, demo):
    from dataclasses import replace

    calls = []
    monkeypatch.setenv("LLM_API_KEY", "fake")

    async def fake_stage(data, config):
        return replace(data, pending=())

    original = main.evaluate

    def evaluate_once(packet, data):
        calls.append(data)
        if len(calls) == 1:
            raise ValueError("simulated bad enrichment")
        return original(packet, data)

    monkeypatch.setattr(main, "enrich", fake_stage)
    monkeypatch.setattr(main, "evaluate", evaluate_once)
    assert request(json=demo).json() == {"decision": "eligible", "evidence": ["D1", "D3", "D5"]}
    assert len(calls) == 2
