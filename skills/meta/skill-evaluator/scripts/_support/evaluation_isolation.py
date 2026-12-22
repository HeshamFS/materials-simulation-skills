"""Configuration isolation for local evaluation; not an OS security sandbox."""
import os
from pathlib import Path


def isolated_environment(run_dir, auth_names=()):
    root = Path(run_dir).resolve() / "isolated-profile"
    root.mkdir(parents=True, exist_ok=True)
    # Preserve runtime essentials and explicit provider credentials, never ambient
    # agent configuration, plugins, MCP endpoints or Python import overrides.
    allowed = {
        "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT",
        "LANG", "LC_ALL", "SSL_CERT_FILE", "SSL_CERT_DIR",
    } | {name.upper() for name in auth_names}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    for key, sub in {
        "HOME": "home",
        "USERPROFILE": "home",
        "CODEX_HOME": "codex",
        "XDG_CONFIG_HOME": "config",
        "XDG_DATA_HOME": "data",
        "XDG_CACHE_HOME": "cache",
        "APPDATA": "appdata",
        "LOCALAPPDATA": "localappdata",
        "TEMP": "tmp",
        "TMP": "tmp",
    }.items():
        dest = root / sub
        dest.mkdir(exist_ok=True)
        env[key] = str(dest)
    env["PYTHONUTF8"] = "1"
    return env


def require_fresh(path):
    if path.exists() and any(path.iterdir()):
        raise ValueError(f"Evaluation workdir is not empty; use a new iteration: {path}")


_USER_PROFILE_AGENT_DIRS = (".agents", ".claude", ".codex")
_AMBIENT_PROJECT_MARKERS = ("AGENTS.md", *_USER_PROFILE_AGENT_DIRS)


def reject_ambient_ancestors(workdir):
    """Reject workspaces nested inside a project containing ambient agent config.

    User-level dot-directories (.agents, .claude, .codex) directly inside the
    OS user home directory are expected on developer machines — especially on
    Windows where %TEMP% lives under %USERPROFILE% — and are already neutralized
    for child runs by isolated_environment(). Project-level markers anywhere
    else in the ancestor chain (or AGENTS.md anywhere, including home) are
    still rejected consistently across Windows, Linux, and macOS.
    """
    try:
        home = Path.home().resolve()
    except RuntimeError:
        home = None

    for parent in Path(workdir).resolve().parents:
        if home is not None and parent == home:
            if (parent / "AGENTS.md").exists():
                raise ValueError(f"Ambient agent configuration in ancestor {parent}; choose an isolated workspace")
            break
        if any((parent / name).exists() for name in _AMBIENT_PROJECT_MARKERS):
            raise ValueError(f"Ambient agent configuration in ancestor {parent}; choose an isolated workspace")
