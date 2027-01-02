"""The isolation values: only `isolated` and `in-process`, from the flag or
PEDAGOG_ISOLATION. Anything else stops before student code runs, since the
plugin would otherwise run it in-process."""

import pytest

from pedagog_pytest.launcher import main


@pytest.mark.parametrize("value", ["process", "none", ""])
def test_the_launcher_refuses_other_flag_values(tmp_path, capsys, monkeypatch, value):
    monkeypatch.delenv("PEDAGOG_ISOLATION", raising=False)
    with pytest.raises(SystemExit) as exit:
        main(["--code", str(tmp_path), "--isolation", value])
    assert exit.value.code == 2
    assert f"invalid choice: '{value}'" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["process", "Isolated", ""])
def test_the_launcher_refuses_other_values_from_the_environment(tmp_path, capsys, monkeypatch, value):
    monkeypatch.setenv("PEDAGOG_ISOLATION", value)
    with pytest.raises(SystemExit) as exit:
        main(["--code", str(tmp_path)])
    assert exit.value.code == 2
    assert f"PEDAGOG_ISOLATION is `{value}`, expected `isolated` or `in-process`" in capsys.readouterr().err


def test_the_flag_wins_over_the_environment(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PEDAGOG_ISOLATION", "process")
    # Past the isolation check, the launcher stops at the next one (not root, or no tests).
    with pytest.raises(SystemExit) as exit:
        main(["--code", str(tmp_path), "--tests", str(tmp_path / "missing"), "--isolation", "in-process"])
    assert exit.value.code == 2
    assert "PEDAGOG_ISOLATION" not in capsys.readouterr().err


@pytest.mark.parametrize("value", ["process", "in_process"])
def test_the_plugin_refuses_other_values(pytester, monkeypatch, value):
    monkeypatch.setenv("PEDAGOG_ISOLATION", value)
    pytester.makepyfile(test_x="def test_a():\n    pass\n")
    result = pytester.runpytest()
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines([f"*PEDAGOG_ISOLATION is `{value}`, expected `isolated` or `in-process`*"])


def test_the_plugin_runs_in_process_when_asked(pytester, monkeypatch):
    monkeypatch.setenv("PEDAGOG_ISOLATION", "in-process")
    pytester.makepyfile(test_x="def test_a():\n    pass\n")
    pytester.runpytest().assert_outcomes(passed=1)
