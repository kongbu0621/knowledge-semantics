"""Run from the checkout and again from an unpacked source distribution."""

import re
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from runpy import run_path
from unittest import TestCase

from knowledge_semantics import Evidence, Impact, Ref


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
        # The expected selections come from the scenarios, not the snippets' input rows.
        a, b = Ref("record", "A", "1"), Ref("record", "B", "1")
        v2, v3 = Ref("report", "spring", "2"), Ref("report", "spring", "3")
        expected = {
            "batch": Impact((Ref("report", "spring", "1"),), (), 3),
            "prefix": Evidence.extract(Ref("record", "May", "1"), "\ufeff\r\n五月开花。".encode(), 0, 5),
            "claims": [[(a, 16, 32), (a, 0, 16), (b, 0, 16)], [(a, 0, 16)]],
            "subject": Evidence.extract(
                Ref("record", "south", "1"), "南坡五月开花。\n\n北坡六月开花。".encode(), 0, 12
            ),
            "review": ((v2, 0, 15), (v3, 0, 15), (v3, 17, 32)),
        }
        self.assertEqual(len(examples), len(expected))
        seen = set()
        for example in examples:
            offset = text.count("\n", 0, example.start(1))
            with self.subTest(line=offset + 1):
                # Keep Markdown line numbers in tracebacks and assertions under -O.
                source = "\n" * offset + example.group(1)
                scope = {}
                exec(compile(source, str(document), "exec", optimize=0), scope)
                names = expected.keys() & scope.keys()
                self.assertEqual(len(names), 1, f"Expected one of {sorted(expected)}")
                name, = names
                self.assertNotIn(name, seen)
                seen.add(name)

                value = scope[name]
                if name == "claims":
                    value = [[(e.source, e.start, e.end) for e in c.evidence] for c in value]
                self.assertEqual(value, expected[name])
