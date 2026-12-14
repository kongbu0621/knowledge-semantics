"""Cross-check excerpts by byte position and impact by repeated full scans."""

from dataclasses import replace
from itertools import product
from random import Random
from unittest import TestCase

from knowledge_semantics import Evidence, Ref, Relation, check_sources, impact


NODES = tuple(Ref("ns", str(n % 2), str(n // 2)) for n in range(4))


def consistent(excerpts):
    if len(excerpts) != len(set(excerpts)):
        return False
    versions = {}
    positions = {}
    for e in excerpts:
        if e.source in versions and versions[e.source] != e.digest:
            return False
        versions[e.source] = e.digest
        for i, byte in enumerate(e.quote.encode(), e.start):
            key = e.digest, i
            if key in positions and positions[key] != byte:
                return False
            positions[key] = byte
    return True


def sample(rng):
    documents = (b"abcdefghijklmnopqrstuvwxy", b"ABCDEFGHIJKLMNOPQRSTUVWXY")
    versions = [rng.choice(documents) for _ in NODES]
    cases = []
    for _ in range(rng.randrange(13)):
        start, end = sorted(rng.sample(range(26), 2))
        index = rng.randrange(len(NODES))
        e = Evidence.extract(NODES[index], versions[index], start, end)
        edit = rng.randrange(15)
        if edit == 0:
            e = replace(e, digest="e" * 64)
        elif edit in (1, 2):
            pos = rng.randrange(end - start)
            e = replace(e, quote=e.quote[:pos] + "#" + e.quote[pos + 1:])
        elif edit == 3 and cases:
            e = rng.choice(cases)
        cases.append(e)
    return tuple(cases)


class TestConsistency(TestCase):
    def test_grouped_excerpts_match_byte_map(self):
        rng = Random(20261215)
        for _ in range(10000):
            excerpts = sample(rng)
            if consistent(excerpts):
                check_sources(excerpts)
            else:
                with self.assertRaises(ValueError, msg=excerpts):
                    check_sources(excerpts)

    def test_impact_matches_full_scans(self):
        # Three graph vertices and a fourth that can only be an unseen root.
        pairs = tuple(product(NODES[:3], repeat=2))
        for mask in range(1 << len(pairs)):
            for kinds in (("depends",), ("related", "supports", "cites", "depends")):
                edges = tuple(Relation(a, kinds[i % len(kinds)], b)
                              for i, (a, b) in enumerate(pairs) if mask & (1 << i))
                visible = {p for e in edges for p in (e.source, e.target)}
                for bits in range(1 << len(NODES)):
                    roots = tuple(r for i, r in enumerate(NODES) if bits & (1 << i))
                    reached = set(roots)
                    for _ in range(3):
                        reached |= {e.target for e in edges
                                    if e.source in reached and e.kind != "related"}
                    result = impact(roots, edges)
                    self.assertEqual(result.affected, tuple(sorted(reached.difference(roots))))
                    self.assertEqual(result.unobserved, tuple(sorted(set(roots) - visible)))
                    self.assertEqual(result.edge_count, len(edges))
