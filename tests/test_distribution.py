"""Run from the checkout and again from an unpacked source distribution."""

import re
from collections import UserDict
from contextlib import redirect_stdout
from dataclasses import replace
from hashlib import sha256
from io import StringIO
from pathlib import Path
from runpy import run_path
from unittest import TestCase

from knowledge_semantics import (
    Claim, Definition, Evidence, Impact, Ref, Relation, check_sources, impact,
)


# Fixed examples, including the reviewer's interpretation of each selected passage.
CITATIONS = (
    ("south", "南坡五月开花。", "sentence", "支持"),
    ("north", "北坡五月开花。", "sentence", "地点不符"),
    ("short", "南坡五月开花。", "subject", "缺少事件"),
)


def scope_document():
    """Separate this guide's top-level fences and block comments from prose."""
    path = Path(__file__).resolve().parents[1] / "docs" / "EVIDENCE_SCOPE.md"
    lines = path.read_text(encoding="utf-8").split("\n")
    examples = []
    i = 0
    while i < len(lines):
        start, line = i, lines[i]
        i += 1
        if line.lstrip().startswith("<!--"):
            while "-->" not in lines[i - 1] and i < len(lines):
                i += 1
        elif match := re.fullmatch(r"( {0,3})(`{3,}|~{3,})(.*)", line):
            indent, fence, info = match.groups()
            close = re.compile(r" {0,3}" + fence + fence[0] + r"*[ \t]*")
            while i < len(lines) and not close.fullmatch(lines[i]):
                i += 1
            if i == len(lines):
                raise AssertionError(f"Unclosed code fence at {path}:{start + 1}")
            if info.strip() == "python":
                code = "\n".join(lines[start + 1:i])
                if indent:
                    code = re.sub(r"^ {0,%d}" % len(indent), "", code, flags=re.MULTILINE)
                examples.append((start + 1, code))
            i += 1
        else:
            continue
        lines[start:i] = [""] * (i - start)
    return path, "\n".join(lines), examples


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
            "whole": excerpt(south, observation, 0, len(observation.encode())),
            "next_line": excerpt(south, observation, 23, len(observation.encode())),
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
        document, _, examples = scope_document()
        expected = expected_examples()
        self.assertEqual(len(examples), len(expected))
        seen = {}
        for offset, code in examples:
            with self.subTest(line=offset + 1):
                # Keep Markdown line numbers in tracebacks and assertions under -O.
                source = "\n" * offset + code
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
        self.check_citation_scope(seen["overlap"])
        self.check_report_readback(seen["placements"])
        self.check_report_snapshot(seen["placements"])
        self.check_position_snapshot(seen["placements"])
        self.check_adopted_claim(seen["placements"])
        self.check_combined_examples(seen)

    def test_citation_table(self):
        _, prose, _ = scope_document()
        anchor = '<a id="citation-support"></a>'
        self.assertEqual(prose.count(anchor), 1)
        section = prose.split(anchor)[1].split('<a id="', 1)[0]
        excerpts = expected_examples()["overlap"]
        source = excerpts["whole"].source
        first, second = excerpts["whole"].quote.split("\n\n")
        self.assertIn(f"`{source.namespace}/{source.key}/{source.version}`", section)
        self.assertIn(f"全文为“{first}”和“{second}”，中间隔两个换行", section)

        # This fixture has four plain columns and no embedded pipes.
        tables = [part for part in re.split(r"\n[ \t]*\n", section) if "|" in part]
        self.assertEqual(len(tables), 1)
        lines = tables[0].strip("\n").splitlines()
        # A four-space indent would turn the entire table into a code block.
        self.assertRegex(lines[0], r"^ {0,3}[^ \t]")
        rows = []
        for line in lines:
            cells = line.strip().removeprefix("|").removesuffix("|").split("|")
            rows.append([cell.strip() for cell in cells])
        self.assertEqual(len(rows), 2 + len(CITATIONS))
        self.assertEqual(rows[0], ["候选主张", "UTF-8 字节区间", "实际摘录", "所选片段的核对结果"])
        self.assertEqual(len(rows[1]), 4)
        for separator in rows[1]:
            self.assertRegex(separator, r"^:?-+:?$")
        for row, (key, text, piece, verdict) in zip(rows[2:], CITATIONS, strict=True):
            item = excerpts[piece]
            self.assertEqual(row, [text, f"`[{item.start}, {item.end})`", item.quote, verdict], key)

    def check_citation_scope(self, example):
        # Compare literal values. Building the expected relations with the same
        # constructor could hide a conversion from citation to support.
        source = Ref("record", "south", "1")
        links = ()
        targets = []
        for key, text, piece, _ in CITATIONS:
            target = Ref("claim", key, "1")
            claim = Claim(target, text, (), (example[piece],))
            self.assertEqual((claim.text, claim.evidence), (text, (example[piece],)))
            edge, = claim.links()
            self.assertEqual((edge.source, edge.kind, edge.target), (source, "cites", target))
            links += (edge,)
            targets.append(target)

        support = Relation(source, "supports", targets[0])
        self.assertEqual((support.source, support.kind, support.target),
                         (source, "supports", Ref("claim", "south", "1")))
        self.assertNotIn(support, links)
        for snapshot in (links, links + (support,)):
            self.assertEqual(impact((source,), snapshot), Impact(tuple(sorted(targets)), (), len(snapshot)))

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

        # An identical version label is local to a namespace and object.
        for other in (replace(v3, key="autumn"), replace(v3, namespace="summary")):
            with self.subTest(other=other):
                pair = ((v3, 0, 15), (other, 0, 15))
                copies = {v3: reports[v3], other: reports[v2]}
                wanted = (excerpt(v3, texts[v3], 0, 15), excerpt(other, texts[v2], 0, 15))
                self.assertEqual(read(claim, pair, copies), (claim, wanted))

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

    def check_report_snapshot(self, example):
        read = example["check_positions"]
        claim, saved = example["recorded"]
        rows = example["review"][1:]
        report = Ref("report", "spring", "3")

        # Neither copy contains the claim twice. Mixing the first excerpt of
        # one with the second of the other would make both positions look valid.
        class Reports(UserDict):
            def __init__(self, first, second):
                super().__init__({report: first})
                self.updates = iter((second, example["texts"][report]))
                self.reads = 0

            def __getitem__(self, ref):
                body = super().__getitem__(ref)
                self.reads += 1
                self[ref] = next(self.updates, body)
                return body

        left = "五月开花。\n\n六月开花。".encode()
        right = "六月开花。\n\n五月开花。".encode()
        for order, copies in ((rows, (left, right)), (rows[::-1], (right, left))):
            with self.subTest(order=order):
                reports = Reports(*copies)
                for attempt in (1, 2):
                    with self.assertRaisesRegex(ValueError, "^unexpected claim text$"):
                        read(claim, order, reports)
                    self.assertEqual(reports.reads, attempt)
                self.assertEqual(read(claim, rows, reports), (claim, saved[1:]))
                self.assertEqual(reports.reads, 3)

    def check_position_snapshot(self, example):
        read = example["check_positions"]
        claim, saved = example["recorded"]
        rows = example["review"]

        class Reports(UserDict):
            def __getitem__(self, ref):
                pending[:] = replacement
                return super().__getitem__(ref)

        # Later edits must neither introduce duplicate uses nor turn a partial
        # request into a match for the entire adoption record.
        duplicate = (rows[0], rows[1], rows[1])
        for count, replacement in ((3, rows[:1]), (3, duplicate), (3, rows[::-1]), (1, rows)):
            with self.subTest(count=count, replacement=replacement):
                pending = list(rows[:count])
                reports = Reports(example["texts"])
                self.assertEqual(read(claim, pending, reports), (claim, saved[:count]))
                self.assertEqual(tuple(pending), replacement)

    def check_adopted_claim(self, example):
        read = example["check_positions"]
        rows, texts = example["review"], example["texts"]
        claim, saved = example["recorded"]
        term = Definition(Ref("term", "month", "1"), "开花月份", ("按事件时间",))
        defined = replace(claim, ref=Ref("claim", "dated", "1"), definitions=(term,))
        self.assertEqual((term.meaning, term.conditions), ("开花月份", ("按事件时间",)))
        self.assertEqual([(e.source, e.kind, e.target) for e in defined.links()],
                         [(term.ref, "depends", defined.ref),
                          (claim.evidence[0].source, "cites", defined.ref)])
        original = (defined, saved)
        self.assertEqual(read(defined, rows, texts), original)

        # Identical text cannot make the claim, a definition or the cited
        # original a separate adopting report.
        for ref in (defined.ref, term.ref, defined.evidence[0].source):
            with self.subTest(report=ref):
                collision = (ref, 0, 15)
                with self.assertRaisesRegex(ValueError, "^report identity conflict$"):
                    read(defined, (collision,), {ref: defined.text.encode()})
                # The missing first report must not mask a later identity conflict.
                with self.assertRaisesRegex(ValueError, "^report identity conflict$"):
                    read(defined, (rows[0], collision), {})
        other_report = Ref("report", "A", "1")
        body = defined.text
        self.assertEqual(read(defined, ((other_report, 0, 15),), {other_report: body.encode()}),
                         (defined, (excerpt(other_report, body, 0, 15),)))

        # Corrupt a single field without changing the identifier or report.
        self.assertNotEqual(defined, replace(defined, text="六月开花。"))
        other = replace(claim.evidence[0], source=Ref("note", "A", "2"))
        for changes in (
            dict(evidence=(other,)),
            dict(definitions=()),
            dict(definitions=(replace(term, meaning="登记月份"),)),
            dict(definitions=(replace(term, conditions=("按登记时间",)),)),
        ):
            with self.subTest(changes=changes):
                self.assertNotEqual(read(replace(defined, **changes), rows, texts), original)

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
