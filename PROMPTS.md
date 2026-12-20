# Context War | AI-use log

## 19 December 2026 · Design and implementation

The participant supplied the problem context, requested a hidden-test review, and then supplied a merged architecture from a cross-audit. ChatGPT/Codex generated the Python package, tests, demo and deployment files in response. The earlier review kit supplied synthetic validation cases. The actual participant request sample and hidden grader were unavailable during this build.

### Steering that changed the implementation

- The initial review favored a local-only parser. The participant instructed “an LLM extracts TYPED FACTS only; a deterministic engine decides.” The implementation isolates HTTP model access in an optional stage. Proposed facts undergo local type, provenance and scope checks. The decision engine cannot call the provider.
- The participant required field-level supersession and scoped policy replacement. Tests modify CGPA while preserving the original record's independent backlog fact. Separate tests cover linked corrections, conflicting branches, unrelated drives and uncovered draft clauses.
- The participant required proof-tree optimization and prohibited subset replay. Each obligation retains alternative witness sets. A test proves that a locally larger option can yield a smaller combined proof. A small independent test oracle compares the dynamic program against combinations of synthetic witnesses.
- The participant required resilient JSON responses. The HTTP tests inject a failing solver, malformed structure, duplicate IDs, invalid citations and a failed enrichment evaluation. Valid identifiers allow a guarded response even when ordinary evaluation fails.

### Test-driven revisions observed during development

1. The first run over 30 fictional packets matched 28 local targets. Two cases explicitly excluded all other conditions. The resolver now recognizes that closure while preserving unknown status for an ordinary uncovered draft clause.
2. One early engine test admitted an unrelated company's policy when a comma separated the requested drive and cohort. The question parser was corrected and the regression kept.
3. The verbal decimal “seven point eight” was initially read as eight. Tests caught the failed fallback and spurious contradiction. The local parser now leaves that phrasing pending for optional extraction.
4. A verbal bound ending in “or higher” was treated as a logical alternative. A counterexample with an active backlog exposed a false positive. The comparator is now normalized before parsing the Boolean expression.
5. Follow-up tests cover correction chains without repeated names, formal policy variants, exact numeric boundaries, normalization, mixed identifier types and concurrency.

### Verification scope

The package includes offline pytest tests and a browser demo that calls the real API. The development session also exercised the running Uvicorn service against 30 synthetic packets and repeated those packets concurrently with a shared case identifier. Model interactions used a mock transport. Synthetic results do not establish official grader performance. No provider credentials, private records or hidden test data were used.
