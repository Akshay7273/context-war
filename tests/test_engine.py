from decimal import Decimal

import pytest
from conftest import BACK, DRAFT, GPA, POLICY, packet

from app.engine import solve
from app.extract import extract
from app.model import Decision as D
from app.model import Document, Result, Settings
from app.wire import adapt

SINGLE = "Nexa final policy. Minimum CGPA of 7."


def test_demo(demo):
    assert solve(adapt(demo)) == Result(D.YES, ("D1", "D3", "D5"))


@pytest.mark.parametrize(
    "op,val,expected",
    [
        ("at least", "7.0", D.YES),
        (">=", "6.999", D.NO),
        ("above", "7.0", D.NO),
        (">", "7.000001", D.YES),
        ("below", "7", D.NO),
        ("at most", "7.1", D.NO),
        ("≤", "7.00", D.YES),
        ("!=", "7.0", D.NO),
        ("==", "7.0", D.YES),
        ("strictly greater than", "7.0", D.NO),
        ("≥", "7.00000000000000000001", D.YES),
    ],
)
def test_boundary(op, val, expected):
    case = packet(f"Nexa final policy. CGPA {op} 7.0.", f"Official record. Asha's CGPA is {val}.")
    assert solve(case) == Result(expected, ("D1", "D2"))
    assert type(extract(case).facts[0].value) is Decimal


def test_final_wins_in_either_direction():
    assert solve(packet(DRAFT, SINGLE, GPA)) == Result(D.YES, ("D2", "D3"))
    assert solve(packet("Nexa draft policy CGPA >= 6", "Nexa final policy CGPA >= 9", GPA)) == Result(
        D.NO, ("D2", "D3")
    )


def test_correction_both_directions_and_chain():
    fail = "Official correction corrects D2. Asha CGPA 6.5."
    passed = "Official correction supersedes D3. Asha CGPA 8.1."
    assert solve(packet(SINGLE, GPA, fail)) == Result(D.NO, ("D1", "D3"))
    assert solve(packet(SINGLE, GPA, fail, passed)) == Result(D.YES, ("D1", "D4"))


def test_correction_preserves_sibling_field():
    old = "Asha has 6.0 CGPA and zero active backlogs."
    correction = "Official correction corrects D2. Asha's CGPA is 7.2."
    assert solve(packet(POLICY, old, correction)) == Result(D.YES, ("D1", "D2", "D3"))


def test_implicit_replacement():
    correction = "Official correction supersedes the earlier CGPA record. Asha has a CGPA of 6.1."
    assert solve(packet(SINGLE, GPA, correction)) == Result(D.NO, ("D1", "D3"))


def test_branching_corrections_dispute():
    a = "Official correction corrects D2. Asha CGPA 6.0."
    b = "Official correction corrects D2. Asha CGPA 8.0."
    assert solve(packet(SINGLE, GPA, a, b)) == Result(D.UNKNOWN, ("D1", "D3", "D4"))


def test_cycle_terminates():
    a = "Official correction corrects D3. Asha CGPA 6."
    b = "Official correction corrects D2. Asha CGPA 8."
    assert solve(packet(SINGLE, a, b)).decision == D.UNKNOWN


def test_scope_and_cohort():
    p = packet(
        "Orion final policy. Minimum CGPA 9.",
        SINGLE,
        GPA,
        "Nexa final policy for cohort 2025. Minimum CGPA 9.",
        q="Does Asha qualify for Nexa, cohort 2026?",
    )
    assert solve(p) == Result(D.YES, ("D2", "D3"))


def test_other_drive_cannot_replace_draft():
    assert solve(packet("Orion final policy CGPA >= 9", DRAFT, GPA)).decision == D.UNKNOWN


def test_uncovered_clause_config():
    docs = [
        SINGLE,
        "Nexa draft policy. CGPA >= 6 and zero active backlogs.",
        GPA,
        "Asha has one active backlog.",
    ]
    assert solve(packet(*docs)).decision == D.UNKNOWN
    assert solve(packet(*docs, settings=Settings(draft_mode="ignore"))).decision == D.YES
    assert solve(packet(*docs, settings=Settings(draft_mode="inherit"))).decision == D.NO


def test_policy_and_fact_echoes():
    p = packet("Student chat. Asha CGPA 7.2.", SINGLE, GPA, SINGLE, "Asha CGPA 7.20.")
    assert solve(p) == Result(D.YES, ("D2", "D3"))


def test_informal_no_laundering():
    assert solve(packet(SINGLE, "Unofficial message. Asha CGPA 9.0.")).decision == D.UNKNOWN
    assert solve(packet(SINGLE, "Student chat Asha CGPA 6.0.", GPA)).decision == D.YES


def test_false_absorbs_missing_and_disputed():
    bad = "Official record. Asha has two active backlogs."
    assert solve(packet(POLICY, bad)) == Result(D.NO, ("D1", "D2"))
    assert solve(packet(POLICY, bad, GPA, "Asha CGPA 6.0.")) == Result(D.NO, ("D1", "D2"))


@pytest.mark.parametrize(
    "left,right,expected",
    [
        ("7.1", None, D.YES),
        ("6.0", None, D.UNKNOWN),
        (None, None, D.UNKNOWN),
        ("6.0", "90", D.YES),
        ("6.0", "70", D.NO),
        ("8.1", "91", D.YES),
    ],
)
def test_or(left, right, expected):
    docs = ["Nexa final policy. Either CGPA >= 7 or aptitude score >= 85."]
    if left:
        docs.append("Asha CGPA " + left)
    if right:
        docs.append("Asha aptitude score " + right)
    assert solve(packet(*docs)).decision == expected


def test_nested_and_or():
    policy = "Nexa final policy. (CGPA >= 7 or aptitude >= 85) and no active backlogs."
    assert solve(packet(policy, GPA, BACK)).decision == D.YES
    assert solve(packet(policy, GPA)).decision == D.UNKNOWN
    assert solve(packet(policy, GPA, "Asha has 2 active backlogs")).decision == D.NO


def test_conflict_not_majority_vote():
    assert solve(packet(SINGLE, GPA, GPA, "Official record. Asha CGPA 6.0.")) == Result(
        D.UNKNOWN, ("D1", "D2", "D4")
    )


def test_missing_fact_convention():
    assert solve(packet(POLICY, GPA)) == Result(D.UNKNOWN, ("D1",))
    assert solve(packet(POLICY, GPA, settings=Settings(gap_mode="include_known"))) == Result(
        D.UNKNOWN, ("D1", "D2")
    )


def test_similar_names():
    assert solve(packet(SINGLE, "Ashanti has a CGPA of 9.0.")).decision == D.UNKNOWN
    assert solve(packet(SINGLE, GPA, "Official record. Ashanti CGPA 6.0.")).decision == D.YES


def test_shared_witness_is_cheaper():
    assert solve(packet(POLICY, GPA, BACK, "Asha CGPA 7.2 and no active backlogs.")) == Result(
        D.YES, ("D1", "D4")
    )


def test_five_citations():
    policy = (
        "Nexa final policy. CGPA >= 7, zero active backlogs, attendance >= 80% and aptitude score >= 85."
    )
    case = packet(policy, GPA, BACK, "Asha attendance 81%", "Asha aptitude 86.")
    assert solve(case) == Result(D.YES, ("D1", "D2", "D3", "D4", "D5"))


def test_two_failures_one_proof():
    assert solve(packet(POLICY, "Asha has CGPA 6.2", "Asha has 2 active backlogs")) == Result(
        D.NO, ("D1", "D2")
    )


def test_generic_fields_retained():
    p = packet("Nexa requires a portfolio score >= 85.", "Asha has a portfolio score of 91.")
    assert extract(p).facts[0].predicate == "portfolio_score"
    assert solve(p).decision == D.YES


@pytest.mark.parametrize(
    "requirement,observation,expected",
    [
        ("GPA >= 8", "GPA is 7.99", D.NO),
        ("10th percentage >= 75", "10th percentage 77%", D.YES),
        ("12th marks at least 80%", "12th marks 70%", D.NO),
        ("total backlogs at most 2", "total backlogs 3", D.NO),
        ("cleared backlogs <= 2", "cleared backlogs 2", D.YES),
        ("attendance at least 75%", "attendance is 74.9%", D.NO),
        ("branch in CSE, IT", "branch is CSE", D.YES),
        ("branch in CSE or IT", "branch is ECE", D.NO),
        ("degree in B.Tech, BE", "degree B.Tech", D.YES),
        ("graduation year 2026", "graduation year 2026", D.YES),
        ("gap years <= 1", "gap years 2", D.NO),
        ("skills include Python and SQL", "skills Python, SQL, Java", D.YES),
        ("no disciplinary issues", "disciplinary status clean", D.YES),
        ("no existing offer", "has an existing offer", D.NO),
        ("no existing offer", "has no existing offer", D.YES),
    ],
)
def test_registry(requirement, observation, expected):
    p = packet("Nexa final policy. " + requirement, "Official record. Asha " + observation)
    assert solve(p) == Result(expected, ("D1", "D2"))


def test_explicit_metadata():
    case = packet(
        Document(1, "Minimum CGPA 7", drive="Nexa", authority="final_policy"),
        Document(2, "CGPA 8.0", subject="Asha", authority="official_record"),
    )
    assert solve(case) == Result(D.YES, (1, 2))


@pytest.mark.parametrize(
    "text",
    [
        "Final policy (Nexa): minimum CGPA 7 & no active backlogs.",
        "Nexa policy (final): minimum CGPA 7, 0 active backlogs.",
        "Nexa requires a 7.0 CGPA or higher and zero active backlogs.",
        "Nexa: final policy requires CGPA ≥ 7 and active_backlogs == 0.",
    ],
)
def test_policy_variants(text):
    assert solve(packet(text, GPA, BACK)).decision == D.YES
    assert solve(packet(text, GPA, "Asha has two active backlogs.")).decision == D.NO


def test_corrected_from_to():
    case = packet(SINGLE, GPA, "Official correction. Asha's CGPA was corrected from 7.2 to 6.8.")
    assert solve(case) == Result(D.NO, ("D1", "D3"))


def test_correction_borrows_subject():
    assert solve(packet(SINGLE, GPA, "Official correction D2: CGPA is 6.8.")).decision == D.NO


def test_ordinal_and_verbal_percent():
    assert (
        solve(
            packet(
                "Nexa requires 70% in class 10 and 75% in class 12.",
                "Asha has 78% in class 10 and 80% in class 12.",
            )
        ).decision
        == D.YES
    )
    assert (
        solve(
            packet(
                "Nexa policy. Attendance 80% or above and CGPA >= 7.",
                "Asha has attendance 85% and CGPA 6.0.",
            )
        ).decision
        == D.NO
    )


def test_explicit_closed_policy():
    case = packet(
        "Nexa final policy. Either CGPA >= 7 or aptitude >= 85. No other conditions.",
        "Nexa draft policy. Zero active backlogs required.",
        GPA,
    )
    assert solve(case) == Result(D.YES, ("D1", "D3"))


def test_named_links():
    case = packet(
        SINGLE, DRAFT, GPA, "Official correction supersedes the earlier CGPA record. Asha CGPA 6."
    )
    data = extract(case)
    assert data.facts[-1].replaces == ("D3",)
    assert data.policies[0].atom.replaces == ("D2",)


def test_unsupported_required_clause_blocks_false_positive():
    assert solve(packet("Nexa requires a valid passport and CGPA >= 7.", GPA)).decision == D.UNKNOWN


def test_branch_alternative():
    assert (
        solve(
            packet("Nexa final policy. Must be from CSE or IT branch.", "Asha is from CSE branch.")
        ).decision
        == D.YES
    )


def test_conflicting_final_policies():
    assert solve(packet(SINGLE, "Nexa final policy. CGPA >= 8.", GPA)) == Result(D.UNKNOWN, ("D1", "D2"))


def test_unicode_normalization_and_identity():
    q = "Does   A\u0301sha qualify for Nexa?"
    assert solve(packet(SINGLE, "Ásha CGPA 8", q=q)).decision == D.YES


def test_anonymous_correction_chain_inherits_subject():
    p = packet(
        SINGLE,
        GPA,
        "Official correction to D2: CGPA 6.3.",
        "Official correction supersedes D3. CGPA 7.7.",
    )
    assert solve(p) == Result(D.YES, ("D1", "D4"))


def test_disjoint_metadata_excludes_irrelevant_correction():
    p = packet(SINGLE, GPA, Document("X", "Asha CGPA 6", drive="Orion", authority="official correction"))
    assert solve(p) == Result(D.YES, ("D1", "D2"))


def test_no_citations_outside_packet_on_no_signal():
    assert solve(packet("Library closes at 4 PM.")).decision == D.UNKNOWN


def test_official_record_for_student_is_not_a_drive():
    p = packet(POLICY, "Official record for Asha. CGPA 7.4 and zero active backlogs.")
    assert solve(p) == Result(D.YES, ("D1", "D2"))


def test_other_drive_with_incidental_target_mention():
    p = packet(SINGLE, GPA, "Orion final policy. CGPA >= 9. Nexa will announce its dates later.")
    assert solve(p) == Result(D.YES, ("D1", "D2"))


def test_negative_backlog_phrase():
    assert solve(packet(POLICY, GPA, "Asha does not have any active backlogs.")).decision == D.YES


def test_generic_possessive():
    case = packet("Nexa requires a portfolio score >= 85.", "Asha's portfolio score is 92.")
    assert solve(case).decision == D.YES
