import subprocess, sys, textwrap


def _run(tmp_path, code):
    f = tmp_path / "m.py"
    f.write_text(textwrap.dedent(code), encoding="utf-8")
    out = subprocess.run([sys.executable, "-I", "tools/io_chain_check.py", str(f)], capture_output=True, text=True)
    return out.returncode, out.stdout


def test_called_process_error_does_not_cover_file_io(tmp_path):
    rc, out = _run(tmp_path, """
        import subprocess
        def f():
            try:
                open("x")
            except subprocess.CalledProcessError:
                pass
    """)
    assert rc == 1 and "UNCOVERED" in out


def test_with_open_counted_once(tmp_path):
    rc, out = _run(tmp_path, """
        def f():
            try:
                with open("x") as h:
                    h.read()
            except OSError:
                pass
    """)
    assert rc == 0 and "1 I/O sites" in out


def test_async_def_and_nested_definition_scopes(tmp_path):
    rc, out = _run(tmp_path, """
        async def load():
            open("x")
        def outer():
            try:
                def inner():
                    open("y")
            except OSError:
                pass
            inner()
    """)
    assert rc == 1 and out.count("UNCOVERED") == 2


def test_exists_and_read_bytes_are_sites(tmp_path):
    rc, out = _run(tmp_path, """
        from pathlib import Path
        def f(p: Path):
            return p.exists(), p.read_bytes()
    """)
    assert rc == 1 and "2 I/O sites" in out


def test_str_replace_is_not_a_site_but_path_replace_is(tmp_path):
    rc, out = _run(tmp_path, """
        def f(p, tmp):
            name = "a".replace("a", "b")
            tmp.replace(p)
    """)
    assert rc == 1 and "1 I/O sites" in out


def _report(tmp_path, code):
    f = tmp_path / "m.py"
    f.write_text(textwrap.dedent(code), encoding="utf-8")
    out = subprocess.run([sys.executable, "-I", "tools/io_site_report.py", str(f)], capture_output=True, text=True)
    return out.returncode, out.stdout


def test_report_names_the_raised_error_and_flags_missing_handlers(tmp_path):
    rc, out = _report(tmp_path, """
        class MyError(Exception): ...
        def a():
            try:
                open("x")
            except OSError:
                raise MyError("x") from None
        def b():
            try:
                open("y")
            except OSError:
                return None
        def c():
            open("z")
    """)
    assert rc == 1
    assert "OSError -> raises MyError" in out
    assert "OSError -> degrades" in out
    assert "NO DIRECT HANDLER" in out


def test_report_fails_cleanly_on_an_unreadable_file(tmp_path):
    out = subprocess.run([sys.executable, "-I", "tools/io_site_report.py", str(tmp_path / "missing.py")], capture_output=True, text=True)
    assert out.returncode == 1 and "cannot analyse" in out.stdout


def test_report_marks_handlers_that_no_test_ran(tmp_path):
    import json
    src = tmp_path / "m.py"
    src.write_text("def a():\n    try:\n        open('x')\n    except OSError:\n        return None\n", encoding="utf-8")
    cov = tmp_path / "cov.json"
    cov.write_text(json.dumps({"files": {str(src): {"executed_lines": [1, 2, 3]}}}), encoding="utf-8")  # handler body (line 5) never ran
    out = subprocess.run([sys.executable, "-I", "tools/io_site_report.py", "--coverage", str(cov), str(src)], capture_output=True, text=True)
    assert "| NO |" in out.stdout
    cov.write_text(json.dumps({"files": {str(src): {"executed_lines": [1, 2, 3, 5]}}}), encoding="utf-8")
    out = subprocess.run([sys.executable, "-I", "tools/io_site_report.py", "--coverage", str(cov), str(src)], capture_output=True, text=True)
    assert "| yes |" in out.stdout


def test_subprocess_run_guarded_only_by_timeout_expired_is_not_covered(tmp_path):
    """A missing executable raises FileNotFoundError (an OSError) before any timeout applies."""
    rc, out = _run(tmp_path, """
        import subprocess
        def f():
            try:
                subprocess.run(["true"], timeout=1)
            except subprocess.TimeoutExpired:
                pass
    """)
    assert rc == 1 and "1 uncovered" in out


def test_subprocess_run_guarded_by_oserror_and_timeout_expired_is_covered(tmp_path):
    rc, out = _run(tmp_path, """
        import subprocess
        def f():
            try:
                subprocess.run(["true"], timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                pass
    """)
    assert rc == 0 and ": 1 I/O sites" in out
