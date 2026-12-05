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
