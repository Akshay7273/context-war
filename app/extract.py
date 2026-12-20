"""Local grammar. Normalize only text used for matching, never a document ID."""

import re
import unicodedata
from dataclasses import replace
from decimal import Decimal

from .model import (
    Authority,
    Document,
    Extraction,
    Fragment,
    Packet,
    PolicyClause,
    Scope,
    Target,
    TypedFact,
    id_key,
)

# Register the most specific phrase first. Each alias consumes its own numbers
# (for example the 12 in "12th marks" is never the percentage).
REGISTRY = {
    "percentage_10": r"class\s+10(?!\w)(?:\s+(?:percentage|marks?|score))?|(?:class\s*)?(?:10th|10|x|tenth|ssc)(?:\s*(?:standard|grade|class))?\s*(?:marks?|percent(?:age)?|score|%)?|(?:marks?|percentage)\s+in\s+(?:class\s*)?10(?:th)?",
    "percentage_12": r"class\s+12(?!\w)(?:\s+(?:percentage|marks?|score))?|(?:class\s*)?(?:12th|12|xii|twelfth|hsc)(?:\s*(?:standard|grade|class))?\s*(?:marks?|percent(?:age)?|score|%)?|(?:marks?|percentage)\s+in\s+(?:class\s*)?12(?:th)?",
    "cgpa": r"cgpa|cumulative grade point average|cumulative gpa",
    "gpa": r"gpa|grade point average",
    "cleared_backlogs": r"cleared(?:\s+(?:\d+|all|two|one|three))?\s+(?:past\s+)?backlogs?|(?:past|historical|cleared)\s+(?:active\s+)?backlogs?",
    "total_backlogs": r"(?:total|lifetime|overall)\s+backlogs?",
    "active_backlogs": r"(?:(?:active|current|outstanding|pending|live|uncleared)\s+)?(?:backlogs?|arrears?|back\s*papers?|kts?)",
    "attendance": r"attendance(?:\s+(?:rate|percentage))?",
    "gap_years": r"(?:academic |education |study )?gap(?:\s+years?)?|years? (?:of )?(?:education )?gap",
    "branch": r"branch(?:es)?|streams?|departments?|speciali[sz]ation|majors?",
    "degree": r"degrees?|qualifications?|programmes?|programs?",
    "year": r"(?:(?:graduation|passing|pass[- ]?out|graduating|academic)\s+)?year(?: of (?:graduation|passing|study))?",
    "skills": r"(?:technical\s+)?skills?|proficien(?:t in|cy)|knows|knowledge of",
    "disciplinary_status": r"disciplinary (?:status|issues?|actions?|cases?|record|violations?|proceedings?)|misconduct",
    "existing_offer": r"(?:(?:existing |prior |current |active |job |placement |other |a ){0,4})offers?|already placed",
    "aptitude": r"aptitude(?:\s+(?:test|exam))?(?:\s+(?:score|marks?))?",
    "percentage": r"(?:aggregate |overall )?(?:percentage|percent|marks?|aggregate)",
    "age": r"age",
    "credits": r"credits?",
    "experience": r"(?:work )?experience",
    "internships": r"internships?",
}
# Bare ten/twelve match only in educational contexts, never a GPA denominator.
for _n in ("10", "12"):
    key = "percentage_" + _n
    REGISTRY[key] = REGISTRY[key].replace(
        "|" + _n + "|", "|" + _n + r"(?=\s+(?:marks|score|percent|standard|grade))|"
    )
TOKEN = re.compile(r"(?<!\w)(?:" + "|".join(f"(?P<{k}>{v})" for k, v in REGISTRY.items()) + r")(?!\w)")
NUMERIC = set(REGISTRY) - {"branch", "degree", "skills", "disciplinary_status", "existing_offer"}
BOOL = {"existing_offer", "disciplinary_status"}
SETS = {"branch", "degree", "skills"}
NUM = re.compile(r"(?<![\w.])[-+]?(?:\d+(?:\.\d+)?|\.\d+)(?!\w)")
WORDS = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
}
OPS = (
    ("!=", r"!=|not equal(?: to)?|must not be"),
    (
        ">=",
        r">=|at least|minimum|min\b|not (?:less than|below)|no (?:less|fewer) than|greater than or equal(?: to)?|or (?:more|higher|above)|and above",
    ),
    (
        "<=",
        r"<=|at most|maximum|max\b|not (?:more than|above)|no more than|up to|cannot exceed|less than or equal(?: to)?|or (?:less|lower|below)",
    ),
    (">", r">|above|more than|exceed(?:s)?|greater than|over|higher than"),
    ("<", r"<|below|fewer than|under|less than|lower than"),
    ("==", r"==|(?<![<>!])=|exactly|equal to"),
)
COHORT = r"\b(?:batch|cohort|class)\s*(?:of\s*)?[:#-]?\s*(20\d\d(?:-\d\d)?)\b"
FINAL = r"\b(?:final(?:ized)?|approved|ratified|binding|published)\b"
CORRECT = r"\b(?:correct(?:ion|s|ed|ing)|supersed(?:es|ed|ing)|revis(?:es|ed|ion)|rectification|amendment|replaces?)\b"
INFORMAL = r"\b(?:informal|group message|peer chat|student forum|rumou?r|unofficial|whatsapp|telegram|gossip|hearsay|unverified|chat|forwarded|social media|student message|friend says|peer message)\b"
POLICY = r"\b(?:polic(?:y|ies)|eligibility (?:criteria|rules)|requirements?|criteria|rules?|requires?|must (?:have|be)|mandatory|guidelines?)\b"


def norm(text: str) -> str:
    text = unicodedata.normalize("NFC", text).casefold().replace("’", "'")
    return " ".join(text.replace("≥", ">=").replace("≤", "<=").replace("≠", "!=").split())


def entity(name: str) -> str:
    return re.sub(
        r"^(?:the |student |candidate )|(?:'s)?\s*(?:campus )?(?:placement )?(?:drive|recruitment|placements?|internship)(?:\s+drive)?$",
        "",
        name.strip(" .:?!"),
    ).strip(" '?")


def first(text, *patterns):
    for p in patterns:
        m = re.search(p, text)
        if m:
            return m[1].strip(" .:?")
    return ""


def target_of(question: str) -> Target:
    q = norm(question).strip(" ?.")
    student = first(
        q,
        r"\b(?:does|can|will|would|should|did)\s+(.{1,75}?)\s+(?:qualify|apply|participate|sit|attend|join|be|register|meet|take|appear|get)\b",
        r"\bis\s+(.{1,75}?)\s+(?:eligible|qualified|allowed|shortlisted|disqualified|ineligible)\b",
        r"\b(?:student|candidate)\s*[:=]\s*([^,;?]+)",
        r"^(.{1,60}?)(?:'s)?\s+(?:eligibility|eligible|qualifies|qualified)\b",
        r"eligibility (?:of|for)\s+(.{1,60}?)\s+(?:for|at|in)\b",
    )
    drive = first(
        q,
        r"\b(?:drive|company)\s*[:=]\s*([^,;?]+)",
        r"\b(?:for|at|in|with|to|join)\s+(?:the\s+)?(?:company\s+)?([^,;?]+)(?:[,;?]|$)",
        r"\b([\w-]+)\s+(?:placement\s+)?drive\b",
    )
    if student and drive.startswith(student + " for "):
        drive = drive[len(student) + 5 :]
    cohort = first(q, COHORT, r"\b(20\d\d)\s+(?:batch|cohort|drive)\b")
    drive = re.split(
        r"\s+(?:round\s*\d+|for |in |of |[-–(]|batch|cohort|class of|20\d\d|based on|given )", drive
    )[0]
    drive = re.sub(r"^(?:the )?(?:drive (?:of|at|for) )?", "", drive)
    return Target(
        entity(student), Scope(entity(drive).removesuffix("'s"), cohort, first(q, r"\b(round\s*\d+)\b"))
    )


def mentioned(text, name):
    return bool(name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text))


def classify(doc: Document, text: str, target: Target, implicit: bool):
    info = norm(doc.authority.replace("_", " ") + " " + text)
    if re.search(INFORMAL, info):
        return Authority.INFORMAL
    if re.search(r"\bdraft\b", info) and not re.search(
        r"\bfinal (?:policy|rules?|guidelines?)\b|\bfinal\b.{0,35}replaces? (?:the )?draft", info
    ):
        return Authority.DRAFT
    if re.search(r"\b(?:official correction|corrects|supersedes)\b", info) and not re.search(
        r"\b(?:policy|draft|rules?)\b", info
    ):
        return Authority.CORRECTION
    if re.search(POLICY, info) or (re.search(FINAL, info) and not mentioned(text, target.student)):
        return Authority.FINAL
    if (
        not doc.subject
        and not mentioned(text, target.student)
        and re.match(r"^(?:minimum|maximum|min\b|max\b)", text)
    ):
        return Authority.FINAL
    if re.search(CORRECT, info) or doc.references:
        return Authority.CORRECTION
    if implicit or re.search(
        r"\bofficial\b|registrar|transcript|department|verified|academic record", info
    ):
        return Authority.RECORD
    return Authority.INFORMAL


def document_scope(doc, text, target, policy):
    drive = norm(doc.drive)
    if not drive:
        drive = first(
            text,
            r"\bpolicy\s*\((?!final|draft|official)([\w -]+)\)",
            r"\b(?:company|drive)\s*[:=]\s*([\w-]+)",
            r"\b(?:policy|rules?|drive|requirements|criteria)\s+(?:for|at|of)\s+(?:the\s+)?([\w-]+)",
            r"\b([\w-]+)(?:'s)?\s+(?:placement\s+)?drive\b",
        )
    if not doc.drive and drive in {
        "final",
        "draft",
        "placement",
        "the",
        "campus",
        "policy",
        "cohort",
        "batch",
        "class",
        "round",
    }:
        drive = ""
    if not drive and policy:
        drive = first(
            text,
            r"^(?:the )?([\w-]+)(?:'s)?\s+(?:(?:placement office|campus|official|final|draft|approved|placement|drive|eligibility)\s+)*(?:policy|criteria|requires?|rules?|guidelines?)\b",
            r"^(?:final|draft|official)\s+([\w-]+)\s+policy",
        )
    if not doc.drive and drive in {
        "final",
        "draft",
        "official",
        "approved",
        "the",
        "placement",
        "eligibility",
        "campus",
        "all",
        "this",
        "students",
        "student",
        "candidates",
        "every",
        "you",
        "a",
        "company",
        "for",
        "generic",
    }:
        drive = ""
    if (
        target.scope.drive
        and mentioned(text, target.scope.drive)
        and not doc.drive
        and (not drive or mentioned(target.scope.drive, drive))
    ):
        drive = target.scope.drive
    cohort = norm(doc.cohort) or first(text, COHORT, r"\b(20\d\d)\s+(?:batch|cohort|drive)\b")
    scope = norm(doc.scope) or first(text, r"\b(round\s*\d+)\b")
    return Scope(drive or target.scope.drive, cohort or target.scope.cohort, scope or target.scope.scope)


def compatible(a: Scope, b: Scope):
    return all(
        not x or not y or x == y
        for x, y in ((a.drive, b.drive), (a.cohort, b.cohort), (a.scope, b.scope))
    )


def comparator(text, pred, policy):
    if not policy:
        return "=="
    for op, pattern in OPS:
        if re.search(pattern, text):
            return op
    if pred in BOOL:
        return "=="
    if pred in {"active_backlogs", "total_backlogs", "gap_years"}:
        return "<="
    if pred == "year":
        return "=="
    return ">="


def canonical_term(s):
    s = re.sub(r"^(?:the |a |an )", "", s.strip(" \t.,:()[]{}'\""))
    return {
        "computer science and engineering": "cse",
        "computer science": "cse",
        "information technology": "it",
        "electronics and communication": "ece",
        "b.tech": "btech",
        "b tech": "btech",
        "b.e": "be",
        "m.tech": "mtech",
    }.get(s, s)


def terms(before, after):
    tail = re.sub(
        r"^(?:(?:\s+)|[=:\-]|(?:is|are|allowed|accepted|eligible|only|must|be|one|of|in|include|includes|from|not|any|either|has|with)\b)+",
        "",
        after,
    )
    tail = re.split(
        r"\b(?:required|allowed|only|eligible|students|candidates|are|is|permitted|accepted|graduates)\b",
        tail,
    )[0]
    if not tail.strip(" .:"):
        tail = re.split(r"[:;.] |(?:\bhas\b|\bin\b|\bfrom\b|\brequires?\b|\ballowed\b) ", before)[-1]
    tail = tail.replace("computer science and engineering", "cse").replace(
        "electronics and communication", "ece"
    )
    return frozenset(
        v for t in re.split(r"\s*(?:,|/|\||\band\b|\bor\b)\s*", tail) if (v := canonical_term(t))
    )


def parse_atom(part: str, policy: bool):
    """Return a predicate even for a recognized field with no usable value."""
    match = TOKEN.search(part)
    if match:
        pred = match.lastgroup
        before, after = part[: match.start()], part[match.end() :]
        if pred in SETS:
            values = terms(before, after)
            neg = re.search(r"\b(?:not|except|excluding|other than)\b|!=", part)
            op = ("not_in" if neg else ("contains" if pred == "skills" else "in")) if policy else "=="
            return pred, op, values or None
        if pred in BOOL:
            if re.search(r"\b(?:unknown|missing|not recorded|unavailable)\b", part):
                return pred, "==", None
            # True means an adverse condition is present.
            negative = re.search(
                r"\b(?:no|without|clean|clear|none|false|free of|not|zero|nil|never|absent)\b|[:=]\s*0\b",
                part,
            )
            return pred, "==", not bool(negative)
        tail = re.split(r"\s+(?:and|or|but)\s+|[,;]", after)[0]
        correction = first(tail, r"\bfrom\s+\d+(?:\.\d+)?\s+to\s+(\d+(?:\.\d+)?)")
        numbers = [correction] if correction else NUM.findall(tail)
        if not numbers:
            numbers = NUM.findall(before)[-1:]
            if not numbers and pred.endswith("backlogs"):
                numbers = NUM.findall(match[0])[:1]
        if not numbers and not re.search(r"\bpoint\b", part):
            words = re.findall(r"\b(?:" + "|".join(WORDS) + r")\b", part)
            numbers = [WORDS[words[-1]]] if words else []
        if pred.endswith("backlogs") or pred == "gap_years":
            if re.search(
                r"\b(?:no(?! more| less)|none|nil|without|zero|free from|does not have|do not have|has not got)\b|backlog[- ]free",
                part,
            ):
                numbers = ["0"]
        value = Decimal(numbers[0]) if numbers and len(numbers[0]) <= 60 else None
        return pred, comparator(part, pred, policy), value

    # Open vocabulary. Preserve comparable numeric fields such as "portfolio
    # score >= 70" and simple key/value attributes, even outside the registry.
    chunk = re.split(r"[:;]\s+(?=[a-z])|\b(?:has|requires?|needs?|must have)\s+|'s\s+", part)[-1]
    chunk = re.sub(r"^(?:a |an |minimum |maximum |at least |either |the )+", "", chunk)
    generic = re.search(
        r"^([\w -]{2,55}?)\s*(?:is\b|of\b|[:=<>!]+|at least|above|below|at most|minimum|maximum)\s*([-+]?\d+(?:\.\d+)?|[\w-]{1,40})\s*%?(?:\s+required)?[. ]*$",
        chunk,
    )
    if generic:
        key = re.sub(r"[\s-]+", "_", generic[1].strip())
        val = generic[2]
        if key not in {
            "decision",
            "evidence",
            "student",
            "drive",
            "company",
            "cohort",
            "batch",
            "case_id",
            "eligible",
            "ineligible",
        }:
            if NUM.fullmatch(val):
                return key, comparator(part, key, policy), Decimal(val)
            return key, "!=" if "!=" in chunk else "==", val
    return "", "==", None


def links(doc, text, documents):
    refs = set(doc.references)
    for m in re.finditer(
        r"\b(?:corrects?|correcting|replaces?|supersedes?|correction(?: (?:to|of|for)|(?=\s+\w*[\d#]))|revision of|amends?|replacing|overrides?)\s+(?:the\s+)?(?:(?:doc(?:ument)?|record|id)\s*[:#]?\s*)?[\[(#]?([\w.-]+)",
        text,
    ):
        token = m[1].rstrip(".")
        matches = [d.id for d in documents if norm(str(d.id)) == token]
        if len(matches) == 1:
            refs.add(matches[0])
    return tuple(sorted(refs, key=id_key))


SEP = re.compile(
    r"\s*(\(|\)|,\s*(?:and|or)\s+|[,;]|\.(?=\s)|\band/or\b|\band\b|\bor\b|\bbut\b|\bwith\b|&|\|)\s*"
)


def fragments(text):
    text = re.sub(r"\((?:final|draft|official|out of \d+|20\d\d|d\d+)\)", " ", text)
    text = re.sub(r"\bpolicy\s*\([\w -]+\)", "policy", text)
    text = re.sub(
        r"\b(?:from|in)\s+([\w.+-]+)\s+or\s+([\w.+-]+)\s+branch(?:es)?\b", r"branch in \1 or \2", text
    )
    text = re.sub(r"\b(?:no|zero)\s+(?:ongoing|live|pending)\s+backlogs?", "no active backlogs", text)
    text = re.sub(r"\s+(?:or higher|or more|or above|and above)\b\b", " >=", text)
    text = re.sub(r"\s+(?:or lower|or less|or below)\b\b", " <=", text)
    text = text.replace("greater than or equal to", ">=").replace("less than or equal to", "<=")
    text = text.replace("computer science and engineering", "cse").replace(
        "electronics and communication", "ece"
    )
    text = re.sub(
        r"\b(?:all|any) (?:of )?(?:the )?(?:following )?(?:two|three|four|five) (?:are )?(?:mandatory|required)[: ]*",
        "",
        text,
    )
    text = re.sub(r"\b(?:no other conditions|there are no other requirements)\b", "", text)
    parts = SEP.split(text.strip(" ."))
    i = 0
    while i < len(parts):
        p = parts[i].strip()
        if i % 2:
            if p in ("(", ")"):
                yield p
            else:
                yield "or" if p in ("or", "|", ", or", "and/or") else "and"
        elif p:
            match = TOKEN.search(p)
            # Keep enumerations attached to the predicate instead of creating
            # a new eligibility requirement for each item in a list.
            if match and match.lastgroup in SETS:
                while (
                    i + 2 < len(parts)
                    and parts[i + 1].strip() in (",", "or", ", or", "and", ", and", "|")
                    and not TOKEN.search(parts[i + 2])
                    and not NUM.search(parts[i + 2])
                ):
                    p += " " + parts[i + 1] + " " + parts[i + 2]
                    i += 2
            yield p.strip(" .")
        i += 1


def parse_tree(tokens):
    """Precedence parser for AND, OR, parentheses and implicit conjunction."""
    values, ops = [], []

    def reduce_one():
        op = ops.pop()
        if len(values) >= 2 and op != "(":
            b, a = values.pop(), values.pop()
            values.append(PolicyClause(op, children=(a, b)))

    prev = False
    pending = "and"
    for token in tokens:
        if token in ("or", "and"):
            pending = token
        elif token == ")":
            while ops and ops[-1] != "(":
                reduce_one()
            if ops:
                ops.pop()
        else:
            if prev:
                while ops and ops[-1] != "(" and (ops[-1] == "and" or pending == "or"):
                    reduce_one()
                ops.append(pending)
            pending = "and"
            if token == "(":
                ops.append("(")
                prev = False
            else:
                values.append(token)
                prev = True
    while ops:
        reduce_one()
    return values[0] if values else None


def extract(packet: Packet) -> Extraction:
    target = target_of(packet.question)
    facts, policies, pending = [], [], []
    docs = sorted(packet.documents, key=lambda d: id_key(d.id))
    index = {d.id: d for d in docs}

    def inherited_subject(refs):
        # A correction chain can omit the name after the original transcript.
        # Resolve the chain independently of the physical packet order.
        stack, seen, found = list(refs), set(), False
        while stack:
            ref = stack.pop()
            if ref in seen or ref not in index:
                continue
            seen.add(ref)
            parent = index[ref]
            body = norm(parent.text)
            if parent.subject:
                if norm(parent.subject) != target.student:
                    return False
                found = True
            elif mentioned(body, target.student):
                found = True
            elif re.search(CORRECT, body) or parent.references:
                stack.extend(links(parent, body, docs))
            else:
                return False
        return found

    for doc in docs:
        text = norm(doc.text)
        role = classify(doc, text, target, packet.settings.implicit_authority)
        if role == Authority.INFORMAL or not text:
            continue
        policy = role in (Authority.DRAFT, Authority.FINAL)
        scope = document_scope(doc, text, target, policy)
        if not compatible(target.scope, scope):
            continue
        refs = links(doc, text, docs) if role in (Authority.CORRECTION, Authority.FINAL) else ()
        subject = norm(doc.subject)
        if not policy:
            if not target.student or (subject and subject != target.student):
                continue
            if not subject and not mentioned(text, target.student):
                # A correction may borrow the subject of the referenced document.
                if not inherited_subject(refs):
                    continue
                if re.search(r"\b(?!cgpa\b|gpa\b|attendance\b|record\b)\w+'s\s+", text):
                    continue
        subject = scope.drive if policy else target.student
        tokens = []
        # Structured field spellings are accepted in addition to prose. Do
        # this after extracting references so opaque identifiers stay intact.
        surface = re.sub(
            r"\b(?:active_backlogs|cleared_backlogs|total_backlogs|gap_years|existing_offer|disciplinary_status)\b",
            lambda m: m[0].replace("_", " "),
            text,
        )
        surface = re.sub(r"\bpercentage_(10|12)\b", r"class \1 percentage", surface)
        for part in fragments(surface):
            if part in ("and", "or", "(", ")"):
                if policy:
                    tokens.append(part)
                continue
            if not part or re.fullmatch(r"(?:cohort|batch|class of)\s*[:=]?\s*20\d\d|round\s*\d+", part):
                continue
            # Keep other students' facts out of a multi-person record.
            owner = first(part, r"(?:^|[.:]\s+)([\w-]+)(?:'s|\s+has|\s+scored)\b")
            if (
                not policy
                and owner
                and not mentioned(target.student, owner)
                and owner not in {"she", "he", "student", "candidate", "her", "his"}
            ):
                continue
            pred, op, value = parse_atom(part, policy)
            if not pred:
                header = re.search(
                    r"\b(?:policy|official|registrar|transcript|correction|record|draft|office|rules?|requirements?)\b",
                    part,
                )
                req = policy and (
                    re.search(
                        r"\b(?:requires?|must|mandatory|above|minimum|at least|completed|valid)\b", part
                    )
                    or (tokens and not header)
                )
                if req:
                    pred = "unparsed_" + re.sub(r"\W+", "_", part)[:100]
                elif not policy and (not header or mentioned(part, subject)) and (subject or refs):
                    pending.append(Fragment(doc.id, part, False))
                    continue
                else:
                    continue
            if value is None:
                if role != Authority.DRAFT:
                    pending.append(Fragment(doc.id, part, policy, pred))
                if not policy:
                    continue
            atom = TypedFact(
                subject,
                pred,
                value if value is not None else "",
                scope,
                role,
                doc.id,
                op,
                confidence=Decimal("1") if value is not None else Decimal("0"),
                exhaustive=bool(
                    policy and re.search(r"\bno other (?:conditions|requirements|criteria)\b", text)
                ),
                replaces=refs,
                replaces_earlier=bool(re.search(r"(?:earlier|previous|prior|old)\b", text)),
            )
            if policy:
                tokens.append(PolicyClause("leaf", atom, witnesses=(doc.id,), unresolved=value is None))
            else:
                facts.append(atom)
        if policy:
            root = parse_tree(tokens)
            if root:
                policies.append(root)
            elif role == Authority.FINAL:
                pending.append(Fragment(doc.id, text, True))
    # Named replacements without a literal ID are linked after extraction.
    # Matching never depends on the packet's arrival order.
    facts = [
        replace(
            f,
            replaces=tuple(
                sorted(
                    set(f.replaces)
                    | {
                        older.doc_id
                        for older in facts
                        if older.authority == Authority.RECORD
                        and (older.subject, older.predicate, older.scope)
                        == (f.subject, f.predicate, f.scope)
                    },
                    key=id_key,
                )
            ),
        )
        if f.replaces_earlier and f.authority == Authority.CORRECTION
        else f
        for f in facts
    ]

    drafts = {}

    def collect(n):
        if not n.atom:
            for child in n.children:
                collect(child)
        elif n.atom.authority == Authority.DRAFT:
            drafts.setdefault((n.atom.scope, n.atom.predicate), set()).add(n.atom.doc_id)

    def link(n):
        if not n.atom:
            return replace(n, children=tuple(link(c) for c in n.children))
        a = n.atom
        ids = drafts.get((a.scope, a.predicate), set())
        if a.authority == Authority.FINAL and ids:
            return replace(n, atom=replace(a, replaces=tuple(sorted(set(a.replaces) | ids, key=id_key))))
        return n

    for tree in policies:
        collect(tree)
    return Extraction(target, tuple(facts), tuple(map(link, policies)), tuple(dict.fromkeys(pending)))
