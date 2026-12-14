import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import location_backlog as lb  # noqa: E402


class BacklogTests(unittest.TestCase):
    def test_rules_fire(self):
        entry = {"suggest": {"code_exists": 0.5, "deployed": 0.0}, "own_tests": 0, "repo_tests": ["t.py"]}
        got = lb.gaps_for(entry, {"t.py": {"rc": 1}})
        self.assertEqual(got, ["no_code", "no_own_tests", "failing_tests", "not_in_prod_compose"])

    def test_clean_entry_fires_nothing(self):
        entry = {"suggest": {"code_exists": 1.0, "deployed": 0.5}, "own_tests": 3, "repo_tests": ["t.py"]}
        self.assertEqual(lb.gaps_for(entry, {"t.py": {"rc": 0}}), [])

    def test_shared_dir_not_flagged_for_missing_mentions(self):
        entry = {"suggest": {"code_exists": 1.0}, "own_tests": 1, "repo_tests": [], "shared": True}
        self.assertNotIn("no_test_mentions", lb.gaps_for(entry, {}))

    def test_cli_paths(self):
        with tempfile.TemporaryDirectory() as d:
            ev, rs, md = (os.path.join(d, n) for n in ("e.json", "r.json", "o.md"))
            self.assertEqual(lb.main(["--evidence", ev, "--results", rs, "--md", md]), 2)
            json.dump([{"name": "A", "pid": "PID-A", "suggest": {"code_exists": 1.0}, "own_tests": 0, "repo_tests": []},
                       {"name": "B", "pid": "PID-B", "suggest": {}}], open(ev, "w"))
            json.dump({}, open(rs, "w"))
            self.assertEqual(lb.main(["--evidence", ev, "--results", rs, "--skip", "B", "--md", md]), 0)
            text = open(md).read()
            self.assertIn("ST-A-001", text)
            self.assertNotIn("## B", text)
            self.assertEqual(lb.main(["--evidence", ev, "--results", rs, "--md", "/nonexistent/x/o.md"]), 2)


if __name__ == "__main__":
    unittest.main()
