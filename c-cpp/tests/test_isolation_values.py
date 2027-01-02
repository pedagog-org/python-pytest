"""The launcher takes only `isolated` and `in-process` (1.0.0 took `process`)."""

import pytest

from pedagog_c_cpp.launcher import main


@pytest.mark.parametrize("value", ["process", "none"])
def test_other_values_are_refused(tmp_path, capsys, value):
    with pytest.raises(SystemExit) as exit:
        main(["--code", str(tmp_path), "--isolation", value])
    assert exit.value.code == 2
    assert f"invalid choice: '{value}'" in capsys.readouterr().err
