import asyncio

import httpx
import pytest

from app.main import app
from app.model import Document, Packet, Settings

Q = "Does Asha qualify for the Nexa placement drive?"
POLICY = "Nexa final policy. CGPA at least 7.0 and zero active backlogs required."
DRAFT = "Nexa draft policy. CGPA at least 7.5."
GPA = "Official transcript. Asha has a CGPA of 7.2."
BACK = "Registrar official record. Asha has no active backlogs."


def packet(*docs, q=Q, settings=Settings()):
    items = tuple(
        doc if isinstance(doc, Document) else Document(f"D{i}", doc) for i, doc in enumerate(docs, 1)
    )
    return Packet("case", q, items, settings)


def request(method="POST", path="/api/context-war", **kwargs):
    async def call():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(call())


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for name in [
        "LLM_API_KEY",
        "LLM_ENABLED",
        "LLM_BASE_URL",
        "LLM_MODEL",
        "LLM_TIMEOUT_MS",
        "LLM_BUDGET_MS",
        "DRAFT_MODE",
        "GAP_MODE",
        "MAX_BODY_BYTES",
        "IMPLICIT_AUTHORITY",
    ]:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def demo():
    return {
        "case_id": "fake",
        "question": Q,
        "documents": [
            {"id": f"D{i}", "text": s}
            for i, s in enumerate(
                [POLICY, DRAFT, GPA, "Student chat. Asha has three backlogs.", BACK], 1
            )
        ],
    }
