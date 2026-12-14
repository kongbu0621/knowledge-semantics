"""Immutable semantic records. All offsets are UTF-8 byte offsets, end exclusive."""

from collections import defaultdict, deque
from dataclasses import dataclass
from hashlib import sha256
from re import fullmatch
from typing import Literal


def _text(value: str) -> None:
    if type(value) is not str or not value.strip():
        raise ValueError("nonblank text required")
    value.encode("utf-8")


def _items(values: tuple, kind: type) -> None:
    if type(values) is not tuple or any(type(x) is not kind for x in values):
        raise ValueError(f"expected tuple of {kind.__name__}")
    if len(set(values)) != len(values):
        raise ValueError("duplicate item")


@dataclass(frozen=True, slots=True, order=True)
class Ref:
    namespace: str
    key: str
    version: str

    def __post_init__(self):
        for part in (self.namespace, self.key, self.version):
            _text(part)


@dataclass(frozen=True, slots=True)
class Definition:
    ref: Ref
    meaning: str
    conditions: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.ref) is not Ref:
            raise ValueError("definition reference required")
        _text(self.meaning)
        _items(self.conditions, str)
        for condition in self.conditions:
            _text(condition)


@dataclass(frozen=True, slots=True)
class Evidence:
    """A descriptor alone is unverified. Verify against independently supplied bytes."""

    source: Ref
    digest: str
    start: int
    end: int
    quote: str

    def __post_init__(self):
        if type(self.source) is not Ref:
            raise ValueError("source reference required")
        if type(self.digest) is not str or not fullmatch("[0-9a-f]{64}", self.digest):
            raise ValueError("invalid SHA-256")
        _text(self.quote)
        if (type(self.start) is not int or type(self.end) is not int
                or self.start < 0 or self.end - self.start != len(self.quote.encode())):
            raise ValueError("invalid byte range")

    @classmethod
    def extract(cls, source: Ref, data: bytes, start: int, end: int) -> "Evidence":
        if (type(data) is not bytes or type(start) is not int or type(end) is not int
                or not 0 <= start < end <= len(data)):
            raise ValueError("invalid source or byte range")
        data.decode("utf-8")
        return cls(source, sha256(data).hexdigest(), start, end, data[start:end].decode())

    def verify(self, source: Ref, data: bytes) -> None:
        if self != Evidence.extract(source, data, self.start, self.end):
            raise ValueError("source, version, digest or quote does not match")


@dataclass(frozen=True, slots=True)
class Claim:
    """A candidate assertion. Conditions belong to its exact definitions."""

    ref: Ref
    text: str
    definitions: tuple[Definition, ...]
    evidence: tuple[Evidence, ...]

    def __post_init__(self):
        if type(self.ref) is not Ref:
            raise ValueError("claim reference required")
        _text(self.text)
        _items(self.definitions, Definition)
        check_sources(self.evidence)
        if not self.evidence:
            raise ValueError("a claim requires evidence")
        definition_refs = {d.ref for d in self.definitions}
        if len(definition_refs) != len(self.definitions):
            raise ValueError("conflicting definitions")
        # A self-edge would hide the claim when impact() excludes its roots.
        if self.ref in definition_refs or any(e.source == self.ref for e in self.evidence):
            raise ValueError("claim must be distinct from its inputs")

    def links(self) -> tuple["Relation", ...]:
        edges = [Relation(d.ref, "depends", self.ref) for d in self.definitions]
        for source in dict.fromkeys(e.source for e in self.evidence):
            edges.append(Relation(source, "cites", self.ref))
        return tuple(edges)


def check_sources(evidence: tuple[Evidence, ...]) -> None:
    """Check consistency of excerpts without asserting that originals were verified."""
    _items(evidence, Evidence)
    # Identity determines provenance. The full-content digest determines
    # which excerpts must agree, even across different source identities.
    digests = {}
    for e in evidence:
        if digests.setdefault(e.source, e.digest) != e.digest:
            raise ValueError("conflicting source version")

    # Keep the furthest-reaching excerpt in each digest group. Encode each
    # quote just once, including when many short excerpts nest in a long one.
    previous, previous_raw = None, b""
    for e in sorted(evidence, key=lambda item: (item.digest, item.start)):
        raw = e.quote.encode()
        if previous is not None and previous.digest == e.digest:
            overlap = min(previous.end, e.end) - e.start
            if overlap > 0:
                offset = e.start - previous.start
                if previous_raw[offset:offset + overlap] != raw[:overlap]:
                    raise ValueError("conflicting excerpts")
            if previous.end >= e.end:
                continue
        previous, previous_raw = e, raw


@dataclass(frozen=True, slots=True)
class Relation:
    """Directed from input to consumer. 'related' never implies a dependency."""

    source: Ref
    kind: Literal["depends", "cites", "supports", "related"]
    target: Ref

    def __post_init__(self):
        if type(self.source) is not Ref or type(self.target) is not Ref:
            raise ValueError("versioned endpoints required")
        if type(self.kind) is not str or self.kind not in ("depends", "cites", "supports", "related"):
            raise ValueError("unknown relation")


@dataclass(frozen=True, slots=True)
class Impact:
    affected: tuple[Ref, ...]
    unobserved: tuple[Ref, ...]
    edge_count: int

    def __post_init__(self):
        _items(self.affected, Ref)
        _items(self.unobserved, Ref)
        if not set(self.affected).isdisjoint(self.unobserved):
            raise ValueError("unobserved roots cannot be affected")
        # Each distinct downstream node needs at least one incoming edge.
        if type(self.edge_count) is not int or self.edge_count < len(self.affected):
            raise ValueError("invalid edge count")


def impact(changed: tuple[Ref, ...], relations: tuple[Relation, ...]) -> Impact:
    """Return reachability in the supplied snapshot only, excluding the roots."""
    _items(changed, Ref)
    _items(relations, Relation)
    known = set()
    downstream = defaultdict(set)
    for edge in relations:
        known.update((edge.source, edge.target))
        if edge.kind != "related":
            downstream[edge.source].add(edge.target)
    seen = set(changed)
    queue = deque(changed)
    while queue:
        for child in downstream[queue.popleft()]:
            if child not in seen:
                seen.add(child)
                queue.append(child)
    return Impact(tuple(sorted(seen.difference(changed))),
                  tuple(sorted(set(changed) - known)), len(relations))
