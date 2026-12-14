"""Run from the checkout and again from an unpacked source distribution."""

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
