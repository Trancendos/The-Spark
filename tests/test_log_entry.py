import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import log_entry as le  # noqa: E402


class LogEntryTests(unittest.TestCase):
    def test_format_collapses_whitespace(self):
        self.assertEqual(le.format_entry("a  b\n c"), "\n- a b c\n")

    def test_rejects_empty_and_long(self):
        with self.assertRaises(ValueError):
            le.format_entry("   ")
        with self.assertRaises(ValueError):
            le.format_entry("x" * (le.MAX_LEN + 1))

    def test_appends_and_never_truncates(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "log.md")
            open(p, "w").write("existing\n")
            self.assertEqual(le.main(["--log", p, "--text", "new line"]), 0)
            self.assertEqual(open(p).read(), "existing\n\n- new line\n")

    def test_error_codes(self):
        self.assertEqual(le.main(["--log", "/nonexistent/dir/l.md", "--text", "x"]), 2)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(le.main(["--log", os.path.join(d, "l.md"), "--text", " "]), 2)


if __name__ == "__main__":
    unittest.main()
