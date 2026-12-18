"""Run from the checkout and again from an unpacked source distribution."""

import re
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from runpy import run_path
from unittest import TestCase

from knowledge_semantics import Claim, Evidence, Impact, Ref, Relation, check_sources, impact


def excerpt(ref, text, start, end):
    """Compute the fixed expectations independently of Evidence.extract."""
    data = text.encode()
    return Evidence(ref, sha256(data).hexdigest(), start, end, data[start:end].decode())


def expected_examples():
    survey, note = Ref("survey", "A", "1"), Ref("note", "A", "1")
    a, b = Ref("record", "A", "1"), Ref("record", "B", "1")
    v1, v2, v3 = (Ref("report", "spring", str(i)) for i in (1, 2, 3))
    plot_text = "样地甲五月开花。"
    plot = Claim(Ref("claim", "plot", "1"), plot_text, (), (excerpt(survey, plot_text, 0, 24),))
    citation = Relation(survey, "cites", plot.ref)
    dependency = Relation(plot.ref, "depends", v1)
    association = Relation(Ref("record", "C", "1"), "related", v1)
    d = Ref("record", "D", "1")
    line = "五月开花。"
    rows = "五月开花。\n五月开花。\n"
    first, second, other = excerpt(a, rows, 0, 16), excerpt(a, rows, 16, 32), excerpt(b, rows, 0, 16)
    month = Claim(Ref("claim", "month", "1"), line, (), (excerpt(note, line, 0, 15),))
    review = ((v2, 0, 15), (v3, 0, 15), (v3, 17, 32))
    body = "五月开花。\n\n五月开花。"
    may = Ref("record", "May", "1")
    south = Ref("record", "south", "1")
    observation = "南坡五月开花。\n\n北坡六月开花。"
    return {
        "survey": {
            "claim": plot,
            "pair": Claim(Ref("claim", "pair", "1"), plot_text, (),
                          (excerpt(d, plot_text * 2, 0, 24), excerpt(d, plot_text * 2, 24, 48))),
            "batch": Impact((v1,), (), 3),
            "new": Ref("survey", "A", "2"),
            "edges": (citation, dependency),
            "partial": (citation, association),
            "linked": (citation, dependency, association),
        },
        "blank": {
            "prefix": excerpt(may, "\ufeff\r\n五月开花。", 0, 5),
            "line": excerpt(may, "\ufeff\r\n五月开花。", 5, 20),
        },
        "reuse": {
            "distinct": (second, first, other),
            "claims": [
                Claim(Ref("claim", "flower", "1"), line, (), (second, first, other)),
                Claim(Ref("claim", "flower", "2"), line, (), (first,)),
            ],
        },
        "overlap": {
            "subject": excerpt(south, observation, 0, 12),
            "sentence": excerpt(south, observation, 0, 21),
        },
        "placements": {
            "review": review,
            "recorded": (month, tuple(excerpt(r, body, i, j) for r, i, j in review)),
            "snapshot": (Relation(note, "cites", month.ref), Relation(month.ref, "depends", v2),
                         Relation(month.ref, "depends", v3)),
        },
    }


class TestDistribution(TestCase):
    def test_quickstart(self):
        root = Path(__file__).resolve().parents[1]
        required = ("examples/trace.py", "docs/SEMANTICS_V1.md")
        self.assertEqual([name for name in required if not (root / name).is_file()], [])
        output = StringIO()
        with redirect_stdout(output):
            run_path(str(root / "examples/trace.py"), run_name="__main__")
        self.assertIn("五月开花", output.getvalue())

    def test_evidence_scope_examples(self):
        document = Path(__file__).resolve().parents[1] / "docs" / "EVIDENCE_SCOPE.md"
        text = document.read_text(encoding="utf-8")
        examples = list(re.finditer(r"^```python\n(.*?)^```$", text, re.MULTILINE | re.DOTALL))
        expected = expected_examples()
        self.assertEqual(len(examples), len(expected))
        seen = {}
        for example in examples:
            offset = text.count("\n", 0, example.start(1))
            with self.subTest(line=offset + 1):
                # Keep Markdown line numbers in tracebacks and assertions under -O.
                source = "\n" * offset + example.group(1)
                scope = {}
                exec(compile(source, str(document), "exec", optimize=0), scope)
                matches = [k for k, fields in expected.items() if fields.keys() <= scope.keys()]
                self.assertEqual(len(matches), 1, matches)
                name, = matches
                self.assertNotIn(name, seen)
                for key, value in expected[name].items():
                    # Only graph inputs are unordered. Preserve multiplicity and
                    # keep evidence and adoption positions in their original order.
                    if key in ("edges", "partial", "linked", "snapshot"):
                        self.assertCountEqual(scope[key], value, key)
                    else:
                        self.assertEqual(scope[key], value, key)
                seen[name] = scope

        self.assertEqual(seen.keys(), expected.keys())
        self.check_report_readback(seen["placements"])
        self.check_combined_examples(seen)

    def check_report_readback(self, example):
        # With identical bodies a swapped lookup can still give the right quote and digest.
        read = example["check_positions"]
        claim, saved = example["recorded"]
        rows = example["review"][::-1]
        v2, v3 = Ref("report", "spring", "2"), Ref("report", "spring", "3")
        texts = {v2: "五月开花。\r\n五月开花。", v3: "五月开花。\n\n五月开花。\n"}
        reports = {r: text.encode() for r, text in texts.items()}
        expected = tuple(excerpt(r, texts[r], i, j) for r, i, j in rows)
        self.assertEqual(read(claim, rows, reports), (claim, expected))

        # A byte-identical sibling cannot stand in for a missing version.
        for available, missing in ((v2, v3), (v3, v2)):
            with self.subTest(available=available):
                only = {available: example["texts"][available]}
                subset = tuple(row for row in rows if row[0] == available)
                positions = tuple(e for e in reversed(saved) if e.source == available)
                self.assertEqual(read(claim, subset, only), (claim, positions))
                with self.assertRaises(KeyError) as error:
                    read(claim, rows, only)
                self.assertEqual(error.exception.args, (missing,))

    def check_combined_examples(self, seen):
        # A shared display name must not connect otherwise independent reports.
        survey, reports = seen["survey"], seen["placements"]
        reused = seen["reuse"]["claims"]
        claims = (survey["claim"], survey["pair"], *reused, reports["recorded"][0])
        self.assertEqual(len({c.ref for c in claims}), len(claims))
        check_sources(tuple(dict.fromkeys(e for c in claims for e in c.evidence)))

        pages = survey["first"] + survey["second"]
        edges = (pages + reports["snapshot"] + survey["pair"].links()
                 + tuple(edge for c in reused for edge in c.links()))
        for source, expected in (
            (Ref("record", "B", "1"), {reused[0].ref}),
            (Ref("record", "A", "1"), {c.ref for c in reused}),
            (Ref("record", "C", "1"), set()),  # Seen only via the non-propagating edge.
            (Ref("record", "D", "1"), {Ref("claim", "pair", "1")}),
            (Ref("survey", "A", "1"), {Ref("claim", "plot", "1"), Ref("report", "spring", "1")}),
            (Ref("note", "A", "1"), {Ref("claim", "month", "1"), Ref("report", "spring", "2"),
                                     Ref("report", "spring", "3")}),
        ):
            with self.subTest(source=source):
                self.assertEqual(impact((source,), edges), Impact(tuple(sorted(expected)), (), 10))
