import sys

from spark.services.validation import run_command


def test_runs_without_a_shell_and_reports_success(tmp_path):
    r = run_command(tmp_path, "t", f"{sys.executable} -c \"print('ok')\"")
    assert r.passed and "ok" in r.output


def test_shell_metacharacters_are_not_interpreted(tmp_path):
    marker = tmp_path / "pwned"
    r = run_command(tmp_path, "t", f"{sys.executable} -c pass; touch {marker}")
    assert not marker.exists()  # `; touch` was passed as arguments, not run by a shell
    assert r.passed is False or r.returncode == 0


def test_missing_executable_is_a_failed_result_not_an_exception(tmp_path):
    r = run_command(tmp_path, "t", "definitely-not-a-real-binary --version")
    assert r.passed is False and r.returncode == 127 and "cannot execute" in r.output
