"""HTTP and optional enrichment sit outside the deterministic domain."""

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from .engine import evaluate, solve
from .extract import extract
from .guard import encode, guarded
from .llm_extract import ClientConfig, enrich
from .model import Settings
from .wire import adapt, decode, salvage

app = FastAPI(title="Context War", redirect_slashes=False, docs_url=None, redoc_url=None)
DEMO = Path(__file__).with_name("demo.html").read_text(encoding="utf-8")


def error(code, status):
    return JSONResponse({"error": {"code": code}}, status_code=status)


def env_int(name, default):
    try:
        return max(1, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def settings():
    mode = os.getenv("DRAFT_MODE", "unknown")
    return Settings(
        mode if mode in ("ignore", "inherit") else "unknown",
        "include_known" if os.getenv("GAP_MODE") == "include_known" else "policy",
        os.getenv("IMPLICIT_AUTHORITY", "true").lower() not in {"0", "off", "false"},
    )


async def run(packet):
    try:
        config = ClientConfig.env()
    except ValueError:
        config = ClientConfig()
    if not config.key:
        return await run_in_threadpool(solve, packet)
    data = await run_in_threadpool(extract, packet)
    enriched = await enrich(data, config)
    if enriched is not data:
        try:
            return await run_in_threadpool(evaluate, packet, enriched)
        except Exception:
            # Protect the baseline even from a semantically unusable model fact.
            return await run_in_threadpool(evaluate, packet, data)
    return await run_in_threadpool(evaluate, packet, data)


@app.post("/api/context-war")
async def context_war(request: Request):
    media = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media and media != "application/json" and not media.endswith("+json"):
        return error("UNSUPPORTED_MEDIA_TYPE", 415)
    limit = env_int("MAX_BODY_BYTES", 2 * 1024 * 1024)
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > limit:
                return error("BODY_TOO_LARGE", 413)
            body.extend(chunk)
        raw = decode(bytes(body))
    except Exception:
        return error("INVALID_JSON", 400)
    known = salvage(raw)
    if not known:
        return error("NO_DOCUMENT_IDS", 422)
    try:
        packet = adapt(raw, settings())
        result = await run(packet)
        output = encode(guarded(result, known))
    except Exception:
        output = encode(guarded(None, known))
    return Response(content=output, media_type="application/json")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def demo():
    return DEMO
