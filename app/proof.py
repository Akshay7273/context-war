"""Provenance algebra. No document removal, subset search or solver callbacks."""

from itertools import combinations

from .model import Claim, PolicyClause, Proof, Status, id_key

CAP = 5


def source(*ids):
    return Proof("source", ids=tuple(ids))


def all_of(*nodes):
    return Proof("all", tuple(nodes))


def any_of(*nodes):
    return Proof("any", tuple(nodes))


def witnesses(group):
    return any_of(*(source(f.doc_id) for f in group))


def gap_proof(node: PolicyClause, claim: Claim):
    """Central convention for absent and disputed evidence."""
    if node.unresolved:
        return source(*node.witnesses)
    policy = any_of(*(source(i) for i in node.witnesses))
    if claim.status == Status.DISPUTED:
        pairs = [all_of(witnesses(a), witnesses(b)) for a, b in combinations(claim.alternatives, 2)]
        if pairs:
            return all_of(policy, any_of(*pairs))
        return all_of(policy, source(*(f.doc_id for g in claim.alternatives for f in g)))
    return policy


def _frontier(node: Proof):
    # Do not discard a larger incomparable set. It may overlap a sibling.
    if node.op == "source":
        return {frozenset(node.ids)} if len(set(node.ids)) <= CAP else set()
    if node.op == "any":
        candidates = set().union(*(_frontier(child) for child in node.children))
    else:
        candidates = {frozenset()}
        for child in node.children:
            options = _frontier(child)
            candidates = {a | b for a in candidates for b in options if len(a | b) <= CAP}
            if not candidates:
                break
            candidates = _minimal(candidates)
    return _minimal(candidates)


def _minimal(sets):
    if not sets:
        return sets
    low = min(map(len, sets))
    if low == max(map(len, sets)):
        return sets
    # Only a strictly smaller layer can dominate an incomparable alternative.
    keep = set()
    for size in range(low, CAP + 1):
        layer = {s for s in sets if len(s) == size}
        smaller = keep.copy()
        keep.update(s for s in layer if not any(t < s for t in smaller))
    return keep


def order(ids):
    return len(ids), tuple(sorted(map(id_key, ids)))


def choose(tree: Proof):
    options = _frontier(tree)
    if options:
        return tuple(sorted(min(options, key=order), key=id_key))
    # No legal complete proof. Retain the decision and take the most
    # frequently shared real witnesses. The limit never alters truth.
    from collections import Counter

    def walk(n):
        yield from n.ids
        for c in n.children:
            yield from walk(c)

    counts = Counter(walk(tree))
    best = sorted(counts, key=lambda i: (-counts[i], id_key(i)))[:CAP]
    return tuple(sorted(best, key=id_key))
