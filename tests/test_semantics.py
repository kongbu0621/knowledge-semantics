from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
from itertools import combinations, permutations
from unittest import TestCase

from knowledge_semantics import Claim, Definition, Evidence, Impact, Ref, Relation, check_sources, impact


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

    def test_repeated_text_keeps_selected_byte_range(self):
        phrase = "五月开花。"
        prefix = (phrase + "\r\n间隔🌿\n").encode()
        data = prefix + phrase.encode()
        # Derive the two positions from the input, without searching by text
        # or relying on verify(), which calls extract() again.
        ranges = ((len(prefix), len(data)), (0, len(phrase.encode())))
        excerpts = tuple(Evidence.extract(A, data, i, j) for i, j in ranges)
        self.assertEqual(tuple((e.start, e.end) for e in excerpts), ranges)
        for i, j in ranges:
            Evidence(A, sha256(data).hexdigest(), i, j, phrase).verify(A, data)
        claim = Claim(D, "note", (), excerpts)
        self.assertEqual(claim.evidence, excerpts)
        self.assertEqual(claim.links(), (Relation(A, "cites", D),))

    def test_extract_validates_the_whole_original(self):
        # verify() also calls extract(), so compare with an independent digest.
        self.assertEqual(E.digest, sha256(DATA).hexdigest())
        for data in (b"\xff" + DATA[1:], DATA[:-1] + b"\xc2"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                Evidence.extract(A, data, E.start, E.end)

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

    def test_impact_tracks_each_definition_and_its_version(self):
        old = Definition(C, "colour", ("daylight",))
        new = replace(old, ref=replace(C, version="2"), conditions=("any light",))
        shared = Definition(D, "label")
        first = Claim(Ref("claim", "flower", "1"), "blue", (shared, old), (E,))
        second = replace(first, ref=replace(first.ref, version="2"), definitions=(new, shared))
        links = first.links() + second.links()
        for term, expected in ((old, (first.ref,)), (new, (second.ref,)),
                               (shared, (first.ref, second.ref))):
            with self.subTest(term=term.ref):
                self.assertEqual(impact((term.ref,), links), Impact(expected, (), 6))
                for target in expected:
                    self.assertIn(Relation(term.ref, "depends", target), links)

    def test_claim_cannot_be_its_own_input(self):
        definitions = (Definition(C, "colour"), Definition(D, "daylight"))
        evidence = (E, replace(E, source=B))
        for ref in (A, B, C, D):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                Claim(replace(ref), "note", definitions, evidence)

    def test_claim_impact_preserves_distinct_references(self):
        # Change just the version, namespace or key, respectively.
        refs = (A, B, C, replace(A, key="green"))
        for target, source, term in permutations(refs, 3):
            claim = Claim(target, "note", (Definition(term, "colour"),),
                          (replace(E, source=source),))
            for root in (source, term):
                self.assertEqual(impact((root,), claim.links()), Impact((target,), (), 2))
        # A plain relation may still have a self-loop.
        self.assertEqual(impact((A,), (Relation(A, "cites", A),)), Impact((), (), 1))

    def test_shared_excerpt_reaches_each_claim_and_page_once(self):
        first = Claim(Ref("claim", "1", "1"), "note", (), (E,))
        second = Claim(Ref("claim", "2", "1"), "note", (), (E, replace(E, source=B)))
        page = Ref("page", "p", "1")
        links = first.links() + second.links() + (
            Relation(first.ref, "depends", page), Relation(second.ref, "depends", page))
        self.assertEqual(impact((A,), links), Impact((first.ref, second.ref, page), (), 5))
        self.assertEqual(impact((B,), links), Impact((second.ref, page), (), 5))
        self.assertEqual(impact((B, A), links[::-1]), impact((A,), links))
        with self.assertRaises(ValueError):
            check_sources(first.evidence + second.evidence)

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

    def test_same_bytes_across_distinct_versions(self):
        # A second identity is still a distinct source for lineage. Its
        # overlapping bytes must agree if it names the same complete content.
        left = Evidence.extract(A, DATA, 0, 10)
        right = Evidence.extract(B, DATA, 6, 11)
        other = Evidence.extract(C, DATA, 1, 4)
        claim = Claim(D, "note", (), (right, other, left))
        self.assertEqual(tuple(edge.source for edge in claim.links()), (B, C, A))
        for source in (A, B, C):
            self.assertEqual(impact((source,), claim.links()).affected, (D,))
        wrong = replace(right, quote="🌸a")
        with self.assertRaises(ValueError):
            check_sources((wrong, other, left))
        with self.assertRaises(ValueError):
            replace(claim, evidence=(left, other, wrong))
        # A different content digest may legitimately have different text.
        revised = Evidence.extract(B, DATA.replace("🌿".encode(), "🌸".encode()), 6, 11)
        check_sources((revised, left))

    def test_stable_source_digest_and_nested_ranges(self):
        # Nested excerpts must not move the comparison frontier backwards.
        data = b"abcdefghi"
        excerpts = tuple(Evidence.extract(A, data, i, j) for i, j in
                         ((0, 7), (1, 3), (2, 6), (6, 8), (8, 9)))
        for parts in permutations(excerpts):
            check_sources(parts)
            with self.assertRaises(ValueError):
                check_sources(tuple(replace(e, quote="xh") if e.start == 6 else e for e in parts))
        with self.assertRaises(ValueError):
            check_sources((excerpts[0], replace(excerpts[-1], digest="0" * 64)))

    def test_impact_result_is_an_immutable_snapshot(self):
        observed = impact((A, C), (Relation(A, "depends", B),))
        self.assertEqual(observed, Impact((B,), (C,), 1))
        for changes in (dict(affected=[B]), dict(unobserved=[C]), dict(affected=("b",)),
                        dict(affected=(B, B)), dict(unobserved=(B,)), dict(edge_count=True),
                        dict(edge_count=0), dict(edge_count=-1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(observed, **changes)
        self.assertEqual(impact((), ()), Impact((), (), 0))
