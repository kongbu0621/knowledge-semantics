from dataclasses import FrozenInstanceError, replace
from itertools import combinations
from unittest import TestCase

from knowledge_semantics import Claim, Definition, Evidence, Ref, Relation, check_sources, impact


A = Ref("note", "blue", "1")
B = Ref("note", "blue", "2")
C = Ref("catalog", "blue", "1")
D = Ref("label", "blue", "1")
DATA = "a中\r\n🌿a".encode()
E = Evidence.extract(A, DATA, 1, len(DATA) - 1)


class TestRecords(TestCase):
    def test_all_utf8_intervals(self):
        for i, j in combinations(range(len(DATA) + 1), 2):
            try:
                expected = DATA[i:j].decode().strip()
            except UnicodeError:
                expected = None
            if expected:
                e = Evidence.extract(A, DATA, i, j)
                self.assertEqual(e.quote.encode(), DATA[i:j])
                e.verify(A, DATA)
            else:
                with self.assertRaises(ValueError):
                    Evidence.extract(A, DATA, i, j)

    def test_identity_and_exact_bytes(self):
        self.assertEqual(E.quote, "中\r\n🌿")
        for ref, data in ((B, DATA), (C, DATA), (A, b"x" + DATA[1:]),
                          (A, b"\xff" + DATA[1:]), (A, DATA.replace(b"\r", b""))):
            with self.assertRaises(ValueError):
                E.verify(ref, data)
        with self.assertRaises(ValueError):
            replace(E, quote="字\r\n🌿").verify(A, DATA)
        with self.assertRaises(FrozenInstanceError):
            E.quote = "new"  # type: ignore[misc]

    def test_invalid_fields(self):
        for value in (None, [], "", "  ", "\ud800", 1):
            with self.assertRaises(ValueError):
                Ref("scope", value, "v")
        for kwargs in (dict(start=True), dict(end=10.0), dict(source="A"),
                       dict(digest="X" * 64), dict(quote=" "), dict(start=-1)):
            with self.assertRaises(ValueError):
                replace(E, **kwargs)
        for i, j in ((0, True), (1, 1), (0, len(DATA) + 1), (-2, 1)):
            with self.assertRaises(ValueError):
                Evidence.extract(A, DATA, i, j)

    def test_snapshot_overlap(self):
        parts = tuple(Evidence.extract(A, DATA, i, j) for i, j in
                      ((0, 10), (1, 4), (1, 11), (6, 11)))
        check_sources(parts)
        for bad in (replace(parts[-1], quote="🌸a"), replace(parts[-1], digest="0" * 64)):
            with self.assertRaises(ValueError):
                check_sources(parts[:-1] + (bad,))

    def test_claim_version_and_conditions(self):
        old = Definition(C, "colour", ("daylight",))
        new = replace(old, ref=replace(C, version="2"), meaning="code")
        claim = Claim(B, "blue", (old,), (E, Evidence.extract(A, DATA, 0, 1)))
        self.assertEqual(claim.links(), (Relation(C, "depends", B), Relation(A, "cites", B)))
        self.assertEqual(impact((new.ref,), claim.links()).unobserved, (new.ref,))
        for defs, quotes in (((old, replace(old, meaning="code")), (E,)), ((), ()),
                             ([old], (E,)), ((), (E, E))):
            with self.assertRaises(ValueError):
                Claim(B, "candidate", defs, quotes)
        with self.assertRaises(ValueError):
            replace(old, conditions=("",))

    def test_impact_is_directional_and_scoped(self):
        edges = (Relation(A, "supports", B), Relation(A, "related", D),
                 Relation(B, "depends", C), Relation(C, "cites", B))
        self.assertEqual(impact((A,), edges).affected, tuple(sorted((B, C))))
        self.assertEqual(impact((C,), edges).affected, (B,))
        self.assertEqual(impact((A, C), edges).affected, (B,))
        self.assertEqual(impact((D,), edges).affected, ())
        self.assertEqual(impact((A,), ()).unobserved, (A,))
        self.assertEqual(impact((A,), edges).edge_count, 4)
        with self.assertRaises(ValueError):
            Relation(A, "typo", C)
