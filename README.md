# Context War

A placement eligibility API for [Klymb Problem 1](https://www.klymb.ai/hackathons/klymb-vibe-code#problems). A local parser extracts facts, an optional model supplies missing typed observations, and a pure engine resolves the policy and builds a minimal proof. All examples use fictional people and records.

## Run locally

Use Python 3.12 in a virtual environment. From the directory containing this file, run the following commands.

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Visit [the demo](http://127.0.0.1:8000/) to switch between a superseded draft, an official correction and contradictory transcripts. Edit the student's original CGPA and press **Check again**. The highlighted evidence comes from the running API.

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Interactive demo with no external assets |
| GET | `/health` | Liveness, no model call |
| POST | `/api/context-war` | Evaluate one case |

## Example request

This is a supported local spelling of the problem's input. Check the participant sample before submitting the endpoint. The public problem description gives the input concepts but no complete request object.

```bash
curl -fsS http://127.0.0.1:8000/api/context-war -H 'Content-Type: application/json' -d '{
  "case_id":"nexa-demo",
  "question":"Does Asha qualify for the Nexa drive?",
  "documents":[
    {"id":"D1","text":"Nexa final policy. Minimum CGPA 7.0 and zero active backlogs required."},
    {"id":"D2","text":"Nexa draft policy. Minimum CGPA 7.5."},
    {"id":"D3","text":"Registrar official record. Asha has a CGPA of 7.2."},
    {"id":"D4","text":"Student chat. Asha cannot apply this year."},
    {"id":"D5","text":"Official record. Asha has no active backlogs."}
  ]
}'
```

Expected response

```json
{"decision":"eligible","evidence":["D1","D3","D5"]}
```

The two other labels are `ineligible` and `insufficient_info`. Every successful response has exactly those two keys, with one to five distinct document IDs.

### Adapter behavior

- Case identifier accepts `case_id` or `id`. It is optional and never a cache key.
- Question accepts `question`, `prompt` or `query`.
- Record array accepts `documents`, `docs`, `records` or `context`.
- Object IDs accept `id`, `doc_id` or `document_id`. Text accepts `text`, `content` or `body`.
- Optional metadata includes subject/student, drive/company, cohort/batch, authority/type, scope/round and explicit corrects/supersedes/replaces references.
- Strings such as `D7: Asha CGPA 7.2` retain D7. A string without a recognized ID receives D plus its one-based position. For identity-preserving reordering, send explicit IDs. Numeric and string IDs retain their types. Ambiguous collisions invoke the guard.
- A missing media type is tolerated. JSON and +json media types are supported. Invalid JSON, non-finite numbers, repeated JSON keys or malformed UTF-8 give 400. Explicit unsupported media types give 415, oversize requests give 413 and no recoverable document IDs gives 422. Errors are JSON.
- With recoverable IDs, invalid structure, duplicate document IDs, solver exceptions or output invariant failures fall back to HTTP 200, `insufficient_info` and one real ID from the adapted input. That fallback establishes response validity only. It cannot certify that the chosen record supports a claim.

## Architecture

1. **Wire and model.** The adapter preserves raw IDs and turns input into immutable domain objects. The question identifies a student and drive. The scoring path never branches on case IDs.
2. **Local extraction.** Normalize a matching copy of the text. Keep category, units, comparator and provenance together. The grammar handles AND, OR, parentheses, decimals, verbal bounds, common education and hiring fields, generic scalar key/value attributes and negation. Unknown required clauses become unresolved. Extend the predicate aliases and value parsing in `app/extract.py`.
3. **Optional extraction.** Only eligible pending fragments enter a single batched call. The schema contains a facts array inside a strict root object. Pydantic checks each proposed fact individually. Authority, scope and confidence come from local code. A model cannot supply a decision, citations, replacement edges or control the policy tree. Wrong source IDs, mismatched subject or field, invalid values and unexpected keys are rejected. A semantically inaccurate but well-typed extraction remains possible.
4. **Resolution.** Follow explicit replacements within the same subject, predicate and scope. An amended CGPA leaves a sibling backlog observation intact. Competing current corrections are disputed. Final clauses replace matching draft clauses. Equivalent official sources share witness alternatives. Informal content cannot strengthen a claim. A conflicting inferred fact creates a dispute instead of overruling an active official value.
5. **Decision.** `app.engine.solve(packet)` is pure and runs the local extractor. The HTTP hybrid path invokes `evaluate(packet, enriched_extraction)` after the optional call. Both paths use the same deterministic engine. A false child decides an AND, a true child decides an OR. Unresolved children propagate only when no absorbing outcome exists.
6. **Proof.** A true conjunction needs every child, a false conjunction needs one failed child. A true OR needs one successful child and a false OR needs all failures. The proof tree retains alternative sets of exact IDs. The dynamic program unions sibling sets, eliminates duplicates and strict supersets within the same obligation and retains incomparable alternatives. It picks the smallest distinct set, breaking ties by string ID and then type. Production never replays the solver on document subsets. Only the small test oracle enumerates combinations.
7. **Guard.** Check label, ID type, membership, count and uniqueness before serializing. No trace or additional metadata enters the graded response. Every computation is request-local.

## Model configuration

Configuration comes from process environment variables. Local Uvicorn does not automatically read a file. Copy `.env.example` to `.env` for Docker's `--env-file` option or export values in the launching shell. Keep the secret out of Git.

| Variable | Default | Behavior |
|---|---|---|
| LLM_ENABLED | auto | Without a key, use local extraction only. With a key, enable pending-fragment extraction. Set false to force offline operation, true still requires a key. |
| LLM_API_KEY | empty | Bearer credential for the chosen provider |
| LLM_BASE_URL | https://api.openai.com/v1 | Provider base including API version. The client appends /chat/completions. |
| LLM_MODEL | gpt-4o-mini | Replace with a provider model supporting strict JSON Schema output |
| LLM_TIMEOUT_MS | 1000 | Hard deadline for the single model request, also used for HTTP timeouts |
| LLM_BUDGET_MS | 1400 | Total model-stage budget. The smaller of the two limits applies. |

The client requests temperature zero. Provider outputs and network timing can still vary. For a reproducible grader run, set `LLM_ENABLED=false` until measured held-out gains justify the latency risk. The client uses no retries. Timeout, provider failure, refusal, malformed JSON, missing key or unusable data leaves the local path available. Up to 30 pending fragments of at most 1,500 characters each are eligible for one call. Only string and integer IDs enter that call. Do not enable an external provider for sensitive records. Use fictional or permitted data.

Offline tests use HTTPX MockTransport. No external model or credential is necessary to run the suite.

## Known unknowns

These are local decisions for behavior the public card does not fully specify. They are configurable or isolated in one module.

| Option or location | Default and tradeoff |
|---|---|
| `DRAFT_MODE` | `unknown` keeps uncovered draft fields unresolved. `ignore` drops them. `inherit` applies their thresholds. A final explicitly stating “no other conditions” closes its own scope. |
| `GAP_MODE` | `policy` cites the requirement for a missing conjunct. `include_known` also includes known conjuncts. Conflicts cite the relevant policy and incompatible active witnesses. See `proof.gap_proof` and `engine.combine`. |
| `IMPLICIT_AUTHORITY` | `true` treats unmarked factual student statements as records. Set false to require an explicit record marker. Informal markers are excluded in both modes. |
| `MAX_BODY_BYTES` | 2097152 bytes, counted while streaming. Tune the proxy to agree. |
| `PORT` | 8000 in the container. Local Uvicorn uses its command-line port. |
| `wire.py` | The exact participant input spelling, omitted-ID convention and malformed-request expectations need verification. Variable nonempty counts are accepted. |
| `extract.py` | Designed for short English placement records with one student and drive per question. Unicode names, common aliases, scoped metadata and several expression styles are supported. Free-form prose, multilingual grammar, implicit exceptions, dates, elliptical or multi-person records and ambiguous references can still be misread. |
| `resolve.py` | No ID-based chronology. A named correction addressing a field takes priority over an ordinary record. Unresolved same-authority conflicts remain disputed. Explicit metadata is the safest way to specify scope. |
| `proof.py` | The cap is five. If no complete proof fits, retain the decision and select up to five frequent supporting sources. This last-resort subset is heuristic. Without a governing policy, cite scoped facts if possible, otherwise one known ID. |
| `llm_extract.py` | The strict output wrapper contains only `facts`. The provider's schema support and response time require a live provider check before enabling it. |

## Deployment

On an always-on Docker host, run the following commands from the extracted directory. Port 8080 avoids a collision with local development on port 8000.

```bash
docker build -t context-war:1.0 .
docker run -d --restart unless-stopped --name context-war -p 8080:8000 context-war:1.0
```

For provider settings, add `--env-file .env` before the image name. For managed hosting, use the supplied Dockerfile and the platform's assigned PORT. Route public HTTPS to the service and test the exact POST path without redirects, sign-in pages, browser challenges or a sleeping instance. The Docker health check uses the local health endpoint.

Before submission, verify the public deployment with the example and all three demo buttons. Record the exact deployed Git commit in the entry, link the public cloneable repository and AI-use log, and disclose any reused material. No external deployment or official hidden-test score is claimed by this project.
