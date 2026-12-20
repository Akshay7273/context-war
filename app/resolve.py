"""Scope and precedence are fixed before proof construction."""

from collections import defaultdict
from dataclasses import replace

from .extract import compatible
from .model import (
    Authority,
    Claim,
    Extraction,
    PolicyClause,
    Scope,
    Settings,
    Status,
    TypedFact,
    id_key,
)


def leaves(tree):
    if tree.atom:
        yield tree
    else:
        for child in tree.children:
            yield from leaves(child)


def _active(group: list[TypedFact]):
    # References are edges *within* one field. An edge to D4 in the GPA
    # graph says nothing about the validity of D4 in the backlog graph.
    official = [f for f in group if f.source == "regex" and f.authority >= Authority.RECORD]
    inferred = [f for f in group if f.source == "llm" and f.authority == Authority.INFERRED]
    replaced = {r for f in official if f.authority == Authority.CORRECTION for r in f.replaces}
    if any(f.replaces_earlier for f in official if f.authority == Authority.CORRECTION):
        replaced.update(f.doc_id for f in official if f.authority == Authority.RECORD)
    live = [f for f in official if f.doc_id not in replaced]
    corrections = [f for f in live if f.authority == Authority.CORRECTION]
    if corrections:
        live = corrections
    elif replaced and any(f.authority == Authority.CORRECTION for f in official):
        # Closed cycle. No original can silently become current again.
        return official, True
    # A lower-authority echo cannot serve as a cheaper official citation.
    return live + [f for f in inferred if not any(f.value == o.value for o in live)], False


def resolve_claim(facts, subject, predicate, scope: Scope) -> Claim:
    buckets = defaultdict(list)
    for fact in facts:
        if (fact.subject, fact.predicate) == (subject, predicate) and compatible(scope, fact.scope):
            buckets[fact.scope].append(fact)
    groups = defaultdict(list)
    disputed = False
    for same_scope in buckets.values():
        live, cycle = _active(same_scope)
        disputed |= cycle
        for f in live:
            groups[(type(f.value), f.value)].append(f)
    if not groups:
        return Claim(Status.MISSING)
    alternatives = tuple(tuple(sorted(g, key=lambda f: id_key(f.doc_id))) for g in groups.values())
    return Claim(Status.DISPUTED if disputed or len(groups) > 1 else Status.RESOLVED, alternatives)


def policy_key(a):
    return a.scope, a.predicate, a.comparator, type(a.value), a.value


def resolve_policy(data: Extraction, settings: Settings):
    """Link identical clauses and keep independent statements in the same scope."""
    nodes = [leaf for root in data.policies for leaf in leaves(root)]
    final = [n.atom for n in nodes if n.atom.authority == Authority.FINAL]
    inferred = [n.atom for n in nodes if n.atom.authority == Authority.INFERRED]
    replaced = {(a.scope, a.predicate, r) for a in final for r in a.replaces}
    valid = [a for a in final if (a.scope, a.predicate, a.doc_id) not in replaced]
    by_field, echoes = defaultdict(list), defaultdict(set)
    for a in valid:
        by_field[a.scope, a.predicate].append(a)
        echoes[policy_key(a)].add(a.doc_id)

    def prune(node):
        if node.atom is None:
            children = tuple(c for child in node.children if (c := prune(child)) is not None)
            if not children:
                return None
            return children[0] if len(children) == 1 else replace(node, children=children)
        a = node.atom
        field = (a.scope, a.predicate)
        peers = by_field.get(field, [])
        if a.authority == Authority.DRAFT:
            if (
                peers
                or settings.draft_mode == "ignore"
                or any(f.scope == a.scope and f.exhaustive for f in valid)
            ):
                return None
            return replace(node, unresolved=node.unresolved or settings.draft_mode != "inherit")
        if (a.scope, a.predicate, a.doc_id) in replaced:
            return None
        if a.authority == Authority.INFERRED:
            # Conflicts are represented on the authoritative policy leaf.
            # Adding a second mandatory leaf here could decide a disputed field.
            return None if peers else node
        clashes = [
            b for b in inferred if (b.scope, b.predicate) == field and policy_key(a) != policy_key(b)
        ]
        if clashes:
            return replace(
                node,
                unresolved=True,
                witnesses=(a.doc_id, min(clashes, key=lambda b: id_key(b.doc_id)).doc_id),
            )

        # Different thresholds for the same bound in different final records
        # conflict. A lower and upper bound can both apply to a single field.
        def bound(op):
            return "lower" if op in (">=", ">") else "upper" if op in ("<=", "<") else op

        rivals = [
            b
            for b in peers
            if b.doc_id != a.doc_id
            and bound(b.comparator) == bound(a.comparator)
            and policy_key(a) != policy_key(b)
        ]
        if rivals:
            other = min(rivals, key=lambda b: id_key(b.doc_id))
            return replace(node, unresolved=True, witnesses=(a.doc_id, other.doc_id))
        ids = tuple(sorted(echoes[policy_key(a)], key=id_key))
        return replace(node, witnesses=ids)

    roots = tuple(r for tree in data.policies if (r := prune(tree)) is not None)

    # Consolidate independent restatements only after collecting all possible
    # citation witnesses. A requirement inside OR keeps its logical context.
    def signature(n):
        if n.atom:
            return (policy_key(n.atom), n.atom.authority, n.unresolved, n.witnesses)
        return n.op, frozenset(signature(c) for c in n.children)

    unique = {signature(r): r for r in roots}
    return PolicyClause("and", children=tuple(unique.values())) if roots else None
