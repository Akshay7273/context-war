"""Pure decision engine. The optional network stage lives outside solve()."""

import operator

from .extract import extract
from .model import Claim, Decision, Extraction, Finding, Packet, Result, Status, id_key
from .proof import all_of, any_of, choose, gap_proof, source, witnesses
from .resolve import resolve_claim, resolve_policy

OPS = {
    ">=": operator.ge,
    ">": operator.gt,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
}


def compare(actual, op, wanted):
    if op in ("in", "not_in", "contains"):
        have = actual if isinstance(actual, frozenset) else frozenset([actual])
        allowed = wanted if isinstance(wanted, frozenset) else frozenset([wanted])
        if op == "contains":
            return allowed <= have
        match = bool(have & allowed)
        return not match if op == "not_in" else match
    if type(actual) is not type(wanted):
        return None
    return OPS[op](actual, wanted)


def combine(op, findings, settings):
    absorbing = op == "or"
    decisive = [f.proof for f in findings if f.truth is absorbing]
    if decisive:
        return Finding(absorbing, any_of(*decisive))
    unknown = [f.proof for f in findings if f.truth is None]
    if unknown:
        # An unanswered AND needs the gap. An unanswered OR additionally
        # needs to show why an alternative did not establish success.
        if op == "and" and settings.gap_mode == "policy":
            return Finding(None, any_of(*unknown))
        return Finding(None, all_of(*(f.proof for f in findings)))
    return Finding(not absorbing, all_of(*(f.proof for f in findings)))


def evaluate(packet: Packet, data: Extraction) -> Result:
    tree = resolve_policy(data, packet.settings)
    cache = {}

    def visit(node):
        if node.atom is None:
            return combine(node.op, [visit(c) for c in node.children], packet.settings)
        a = node.atom
        if node.unresolved:
            return Finding(None, gap_proof(node, Claim(Status.MISSING)))
        key = (a.predicate, a.scope)
        if key not in cache:
            cache[key] = resolve_claim(data.facts, data.target.student, *key)
        claim = cache[key]
        if claim.status != Status.RESOLVED:
            return Finding(None, gap_proof(node, claim))
        group = claim.alternatives[0]
        truth = compare(group[0].value, a.comparator, a.value)
        return Finding(truth, all_of(any_of(*(source(i) for i in node.witnesses)), witnesses(group)))

    if tree is None:
        ids = {f.doc_id for f in data.facts} or {min((d.id for d in packet.documents), key=id_key)}
        return Result(Decision.UNKNOWN, tuple(sorted(ids, key=id_key)[:5]))
    finding = visit(tree)
    decision = {True: Decision.YES, False: Decision.NO, None: Decision.UNKNOWN}[finding.truth]
    return Result(decision, choose(finding.proof))


def solve(packet: Packet) -> Result:
    return evaluate(packet, extract(packet))
