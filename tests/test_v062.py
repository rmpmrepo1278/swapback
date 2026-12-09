"""0.6.2: four added secret rules (AWS boundary, password lines, generic key assignments, dashed sk- keys)."""
import pathlib

from swapback import core as s


def _scrub(tmp_path, text):
    sc = s.Scrubber(dict(s.DEFAULTS, mode="on", state_dir=str(tmp_path / "st")), known=[])
    return sc.scrub_text(text)


def test_aws_access_token_masked(tmp_path):
    v = "AKIA" + "IOSFODNN7" + "EXAMPLE"
    o = _scrub(tmp_path, "aws key: " + v)
    assert v not in o and "SECRET_" in o


def test_password_assignment_masked(tmp_path):
    o = _scrub(tmp_path, 'db_password = "Tr0ub4' + 'dor&3xample"')
    assert "Tr0ub4" not in o and "SECRET_" in o


def test_generic_key_assignment_masked(tmp_path):
    v = "FAKE" + "KEY123456"
    o = _scrub(tmp_path, "https://api.internal.example/v1?api_key=" + v)
    assert v not in o and "SECRET_" in o


def test_dashed_sk_key_masked(tmp_path):
    v = "sk-" + "FAKE-live-9f8e7d6c5b4a3f2e1d0c"
    o = _scrub(tmp_path, "API key: " + v)
    assert v not in o and "SECRET_" in o
