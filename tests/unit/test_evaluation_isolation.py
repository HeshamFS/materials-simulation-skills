"""Cross-platform unit tests for skill-evaluator configuration isolation."""
from pathlib import Path

import pytest

from tests.unit._utils import load_module

ISOLATION = load_module(
    "evaluation_isolation_test",
    "skills/meta/skill-evaluator/scripts/_support/evaluation_isolation.py",
)


def test_reject_ambient_ancestors_allows_home_dot_dirs(tmp_path, monkeypatch):
    """User-level .claude/.agents/.codex directly in $HOME must not fail temp workdirs."""
    fake_home = tmp_path / "user_home"
    (fake_home / ".claude").mkdir(parents=True)
    (fake_home / ".agents").mkdir(parents=True)
    (fake_home / ".codex").mkdir(parents=True)
    workdir = fake_home / "AppData" / "Local" / "Temp" / "eval-run" / "workdir"
    workdir.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    # Must not raise — mirrors Windows %TEMP% under %USERPROFILE% and ~/workspaces.
    ISOLATION.reject_ambient_ancestors(workdir)


def test_reject_ambient_ancestors_rejects_agents_md_even_in_home(tmp_path, monkeypatch):
    """AGENTS.md in any ancestor, including home, must still be rejected."""
    fake_home = tmp_path / "user_home"
    fake_home.mkdir(parents=True)
    (fake_home / "AGENTS.md").write_text("# ambient instructions\n", encoding="utf-8")
    workdir = fake_home / "eval-run" / "workdir"
    workdir.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    with pytest.raises(ValueError, match="Ambient agent configuration"):
        ISOLATION.reject_ambient_ancestors(workdir)


@pytest.mark.parametrize("marker", ["AGENTS.md", ".agents", ".claude", ".codex"])
def test_reject_ambient_ancestors_rejects_project_markers(tmp_path, monkeypatch, marker):
    """Project-level agent config in a non-home ancestor must be rejected."""
    fake_home = tmp_path / "user_home"
    project = fake_home / "my_project"
    project.mkdir(parents=True)
    target = project / marker
    if marker == "AGENTS.md":
        target.write_text("# project instructions\n", encoding="utf-8")
    else:
        target.mkdir()
    workdir = project / "nested" / "eval-run" / "workdir"
    workdir.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    with pytest.raises(ValueError, match="Ambient agent configuration"):
        ISOLATION.reject_ambient_ancestors(workdir)


def test_isolated_environment_uppercases_auth_env_and_overrides_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CUSTOM_API_KEY", "secret-token")
    env = ISOLATION.isolated_environment(tmp_path, auth_names=["custom_api_key"])
    # On POSIX/Windows the key is preserved regardless of auth_names casing.
    assert any(k.upper() == "CUSTOM_API_KEY" and v == "secret-token" for k, v in env.items())
    assert Path(env["HOME"]).is_relative_to(tmp_path.resolve())
    assert Path(env["USERPROFILE"]).is_relative_to(tmp_path.resolve())
    assert env["PYTHONUTF8"] == "1"
