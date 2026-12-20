"""Immutable domain objects. No HTTP, storage or environment access."""

from dataclasses import dataclass
from decimal import Decimal
from enum import IntEnum, StrEnum
from typing import Literal

type ID = str | int | Decimal
type Value = Decimal | bool | str | frozenset[str]
type Comparator = Literal[">=", ">", "<=", "<", "==", "!=", "in", "not_in", "contains"]


def id_key(x: ID) -> tuple[str, str]:
    # String order is the contractual tie-break here. 1 and "1" remain distinct.
    return str(x), type(x).__name__


class Authority(IntEnum):
    INFORMAL = 0
    DRAFT = 1
    INFERRED = 2
    RECORD = 3
    CORRECTION = 4
    FINAL = 5


class Status(StrEnum):
    RESOLVED = "resolved"
    DISPUTED = "disputed"
    MISSING = "missing"


class Decision(StrEnum):
    YES = "eligible"
    NO = "ineligible"
    UNKNOWN = "insufficient_info"


@dataclass(frozen=True)
class Scope:
    drive: str = ""
    cohort: str = ""
    scope: str = ""


@dataclass(frozen=True)
class Target:
    student: str
    scope: Scope


@dataclass(frozen=True)
class Document:
    id: ID
    text: str
    subject: str = ""
    drive: str = ""
    cohort: str = ""
    authority: str = ""
    scope: str = ""
    references: tuple[ID, ...] = ()


@dataclass(frozen=True)
class Settings:
    draft_mode: Literal["unknown", "ignore", "inherit"] = "unknown"
    gap_mode: Literal["policy", "include_known"] = "policy"
    implicit_authority: bool = True


@dataclass(frozen=True)
class Packet:
    case_id: ID | None
    question: str
    documents: tuple[Document, ...]
    settings: Settings = Settings()


@dataclass(frozen=True)
class TypedFact:
    subject: str
    predicate: str
    value: Value
    scope: Scope
    authority: Authority
    doc_id: ID
    comparator: Comparator = "=="
    source: Literal["regex", "llm"] = "regex"
    confidence: Decimal = Decimal("1")
    replaces: tuple[ID, ...] = ()
    replaces_earlier: bool = False
    exhaustive: bool = False


@dataclass(frozen=True)
class PolicyClause:
    op: Literal["leaf", "and", "or"]
    atom: TypedFact | None = None
    children: tuple["PolicyClause", ...] = ()
    witnesses: tuple[ID, ...] = ()
    unresolved: bool = False


@dataclass(frozen=True)
class Claim:
    status: Status
    alternatives: tuple[tuple[TypedFact, ...], ...] = ()


@dataclass(frozen=True)
class Fragment:
    doc_id: ID
    text: str
    policy: bool
    predicate: str = ""


@dataclass(frozen=True)
class Extraction:
    target: Target
    facts: tuple[TypedFact, ...]
    policies: tuple[PolicyClause, ...]
    pending: tuple[Fragment, ...]


@dataclass(frozen=True)
class Proof:
    op: Literal["source", "all", "any"]
    children: tuple["Proof", ...] = ()
    ids: tuple[ID, ...] = ()


@dataclass(frozen=True)
class Finding:
    # None is a first-class unknown, never falsy shorthand for failure.
    truth: bool | None
    proof: Proof


@dataclass(frozen=True)
class Result:
    decision: Decision
    evidence: tuple[ID, ...]
