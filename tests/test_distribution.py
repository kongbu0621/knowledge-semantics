"""Run from the checkout and again from an unpacked source distribution."""

import re
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from runpy import run_path
from unittest import TestCase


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
        self.assertEqual(len(examples), 5)
        for example in examples:
            offset = text.count("\n", 0, example.start(1))
            with self.subTest(line=offset + 1):
                # Keep Markdown line numbers in tracebacks and assertions under -O.
                source = "\n" * offset + example.group(1)
                exec(compile(source, str(document), "exec", optimize=0), {})
