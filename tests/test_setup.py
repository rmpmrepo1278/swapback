"""setup: `swapback setup opencode` writes the harness provider config; verified harnesses only."""
import json, os, stat

from swapback.core import setup_harness


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def test_setup_writes_project_files(tmp_path):
    rc = setup_harness("opencode", d=str(tmp_path))
    assert rc == 0
    cfg = json.loads(_read(tmp_path / "opencode.json"))
    prov = cfg["provider"]["swapback"]
    assert prov["npm"] == "@ai-sdk/openai-compatible"
    assert prov["options"]["baseURL"] == "http://127.0.0.1:8787/v1"
    assert cfg["model"] == "swapback/your-model"
    for name in ("swapback.yaml", "known.yaml", "opencode.json"):
        assert (tmp_path / name).exists()
        assert stat.S_IMODE(os.stat(tmp_path / name).st_mode) == 0o600


def test_setup_keeps_existing_without_force(tmp_path):
    (tmp_path / "opencode.json").write_text('{"sentinel": true}\n', encoding="utf-8")
    rc = setup_harness("opencode", d=str(tmp_path))
    assert rc == 0
    assert json.loads(_read(tmp_path / "opencode.json")) == {"sentinel": True}


def test_setup_force_overwrites_with_backup(tmp_path):
    (tmp_path / "opencode.json").write_text('{"sentinel": true}\n', encoding="utf-8")
    rc = setup_harness("opencode", d=str(tmp_path), force=True)
    assert rc == 0
    assert "provider" in json.loads(_read(tmp_path / "opencode.json"))
    baks = list(tmp_path.glob("opencode.json.bak-*"))
    assert len(baks) == 1 and json.loads(_read(baks[0])) == {"sentinel": True}


def test_setup_custom_port(tmp_path):
    rc = setup_harness("opencode", d=str(tmp_path), port=8899)
    assert rc == 0
    cfg = json.loads(_read(tmp_path / "opencode.json"))
    assert cfg["provider"]["swapback"]["options"]["baseURL"] == "http://127.0.0.1:8899/v1"


def test_setup_upstream_written_into_new_config(tmp_path):
    rc = setup_harness("opencode", d=str(tmp_path), upstream="https://openrouter.ai")
    assert rc == 0
    assert "upstream: https://openrouter.ai" in _read(tmp_path / "swapback.yaml")


def test_setup_existing_swapback_yaml_untouched(tmp_path):
    (tmp_path / "swapback.yaml").write_text("upstream: https://example.com\n", encoding="utf-8")
    rc = setup_harness("opencode", d=str(tmp_path), upstream="https://openrouter.ai")
    assert rc == 0
    assert _read(tmp_path / "swapback.yaml") == "upstream: https://example.com\n"


def test_setup_global_merges_and_keeps_settings(tmp_path):
    gdir = tmp_path / "g"
    gdir.mkdir()
    (gdir / "opencode.jsonc").write_text('{"model": "other/x", "theme": "dark"}\n', encoding="utf-8")
    rc = setup_harness("opencode", global_=True, global_config_dir=str(gdir))
    assert rc == 0
    cfg = json.loads(_read(gdir / "opencode.jsonc"))
    assert cfg["theme"] == "dark" and cfg["model"] == "other/x"
    assert cfg["provider"]["swapback"]["npm"] == "@ai-sdk/openai-compatible"
    assert list(gdir.glob("opencode.jsonc.bak-*"))


def test_setup_global_refuses_jsonc_with_comments(tmp_path, capsys):
    gdir = tmp_path / "g"
    gdir.mkdir()
    (gdir / "opencode.jsonc").write_text('{\n  // a comment\n  "model": "x/y"\n}\n', encoding="utf-8")
    rc = setup_harness("opencode", global_=True, global_config_dir=str(gdir))
    assert rc == 2
    assert "not plain JSON" in capsys.readouterr().err
    assert "// a comment" in _read(gdir / "opencode.jsonc")


def test_setup_unknown_harness(capsys):
    assert setup_harness("codex", d="/nonexistent") == 2
    assert "no verified setup" in capsys.readouterr().err


def test_setup_claude_code_project(tmp_path):
    rc = setup_harness("claude-code", d=str(tmp_path))
    assert rc == 0
    cfg = json.loads(_read(tmp_path / ".claude" / "settings.json"))
    assert cfg["env"]["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:8787"
    assert "ANTHROPIC_AUTH_TOKEN" not in _read(tmp_path / ".claude" / "settings.json")
    assert (tmp_path / "swapback.yaml").exists() and (tmp_path / "known.yaml").exists()


def test_setup_claude_code_merges_existing_settings(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(
        '{"permissions": {"allow": ["Bash(ls)"]}, "env": {"KEEP_ME": "1"}}\n', encoding="utf-8")
    rc = setup_harness("claude-code", d=str(tmp_path), port=8899)
    assert rc == 0
    cfg = json.loads(_read(tmp_path / ".claude" / "settings.json"))
    assert cfg["permissions"] == {"allow": ["Bash(ls)"]}
    assert cfg["env"]["KEEP_ME"] == "1"
    assert cfg["env"]["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:8899"
    assert list((tmp_path / ".claude").glob("settings.json.bak-*"))


def test_setup_claude_code_global(tmp_path):
    gdir = tmp_path / "homeclaude"
    rc = setup_harness("claude-code", global_=True, global_config_dir=str(gdir))
    assert rc == 0
    cfg = json.loads(_read(gdir / "settings.json"))
    assert cfg["env"]["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:8787"


def test_setup_codex_still_refused(capsys):
    assert setup_harness("codex", d="/nonexistent") == 2
    assert "no verified setup" in capsys.readouterr().err
