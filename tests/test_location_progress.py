import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import location_progress as lp  # noqa: E402


class ProgressTests(unittest.TestCase):
    def test_unverified_ceiling_is_67(self):
        self.assertEqual(lp.progress_pct({"code_exists": 1.0, "tests_exist": 0.5, "deployed": 0.5}), 67)

    def test_not_attributable_stage_left_out(self):
        self.assertEqual(lp.progress_pct({"code_exists": 1.0, "tests_exist": 0.5, "deployed": None}), 75)

    def test_no_applicable_stage(self):
        self.assertIsNone(lp.progress_pct({}))
        self.assertEqual(lp.bar(None), "[" + "?" * 20 + "]")

    def test_bar_bounds(self):
        self.assertEqual(lp.bar(0), "[" + "-" * 20 + "]")
        self.assertEqual(lp.bar(100), "[" + "#" * 20 + "]")

    def test_cli_errors(self):
        self.assertEqual(lp.main(["--evidence", "/nonexistent/x.json"]), 2)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "e.json")
            with open(p, "w") as fh:
                json.dump({"not": "a list"}, fh)
            self.assertEqual(lp.main(["--evidence", p]), 2)
            with open(p, "w") as fh:
                json.dump([{"number": 1, "name": "A", "pid": "PID-A", "suggest": {"code_exists": 1.0}}], fh)
            out = os.path.join(d, "o.md")
            self.assertEqual(lp.main(["--evidence", p, "--md", out]), 0)
            self.assertIn("100%", open(out).read())
            self.assertEqual(lp.main(["--evidence", p, "--md", "/nonexistent/dir/o.md"]), 2)


if __name__ == "__main__":
    unittest.main()
