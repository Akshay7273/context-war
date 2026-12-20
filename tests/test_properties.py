import itertools
import random
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from conftest import BACK, DRAFT, GPA, POLICY, packet

from app.engine import solve
from app.model import Decision, Result
from app.proof import all_of, any_of, choose, source


def test_shuffle_and_repeat():
    p = packet(POLICY, DRAFT, GPA, BACK, "Official correction replaces D3. Asha CGPA 6.1.")
    for permutation in itertools.permutations(p.documents):
        assert solve(replace(p, documents=permutation)) == Result(Decision.NO, ("D1", "D5"))


def test_bijective_rename():
    rng = random.Random(2026)
    p = packet(POLICY, DRAFT, GPA, BACK)
    for _ in range(60):
        names = rng.sample(range(1000), 4)
        changed = replace(p, documents=tuple(replace(d, id=i) for d, i in zip(p.documents, names)))
        result = solve(changed)
        assert result.decision == Decision.YES
        assert result.evidence == tuple(sorted((names[0], names[2], names[3]), key=str))


def test_parallel_isolation():
    a = packet(POLICY, GPA, BACK)
    b = packet(POLICY, GPA, "Asha has 1 active backlog.")
    cases = [a, b] * 60
    with ThreadPoolExecutor(8) as pool:
        out = list(pool.map(solve, cases))
    assert [r.decision for r in out] == [Decision.YES, Decision.NO] * 60


def test_frontier_keeps_incomparable_sets():
    # A local one-ID choice loses to the two-ID option shared by both siblings.
    tree = all_of(any_of(source("a"), source("b", "c")), source("b", "c"))
    assert choose(tree) == ("b", "c")


def test_small_independent_oracle():
    rng = random.Random(4)
    for _ in range(100):
        choices = [rng.sample("abcdef", 3) for _ in range(5)]
        tree = all_of(*(any_of(*(source(i) for i in ids)) for ids in choices))
        # Only the test oracle enumerates witness combinations.
        options = [tuple(sorted(set(p))) for p in itertools.product(*choices)]
        assert choose(tree) == min(options, key=lambda s: (len(s), s))


def test_over_cap_does_not_change_truth():
    case = packet(
        POLICY + " Attendance >= 60 and aptitude >= 80 and GPA >= 6.",
        GPA,
        BACK,
        "Asha attendance 80",
        "Asha aptitude 85",
        "Asha GPA 8",
    )
    result = solve(case)
    assert result.decision == Decision.YES and len(set(result.evidence)) == 5
