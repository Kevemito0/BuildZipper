"""Loads config.json, fills in defaults and finds the GitHub token.

The GitHub token is looked up in this order (the first one found wins):
  1. BUILDZIPPER_GITHUB_TOKEN environment variable
  2. GITHUB_TOKEN environment variable
  3. the file named by github.token_file (default: secrets/github_token.txt)
  4. github.token inside config.json (works, but keeping the token out of config.json is safer)
"""

from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

from .security import protect_file

TOOL_DIR = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "product_name": "",
    "output_dir": "dist",
    "google_drive": {
        "enabled": True,
        "root_folder": "Game Builds",
        # Off unless you turn it on: link sharing makes the files downloadable by anyone with the link.
        "share_with_link": False,
        "credentials_file": "secrets/credentials.json",
        "token_file": "secrets/token.json",
    },
    "github": {
        "enabled": True,
        "repo": "",
        "token": "",
        "token_file": "secrets/github_token.txt",
        "tag_prefix": "v",
        "target": "",
        "draft": False,
        "prerelease": False,
    },
    "godot": {
        "executable": "",
    },
}

TOKEN_ENV_VARS = ("BUILDZIPPER_GITHUB_TOKEN", "GITHUB_TOKEN")
PLACEHOLDER_REPOS = {"your-name/your-game", "kevemito0/oyun-repon"}
_REPO_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$")


class ConfigError(Exception):
    """Raised when the config file is missing or invalid."""


def _merge(base: dict, override: dict) -> dict:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def _resolve(base: Path, value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def normalize_repo(repo: str) -> str:
    """Accepts 'owner/repo' or a GitHub URL and returns 'owner/repo'."""
    repo = (repo or "").strip()
    repo = re.sub(r"^(https?://)?(www\.)?github\.com/", "", repo)
    repo = re.sub(r"\.git$", "", repo).strip("/")
    return repo


def is_valid_repo(repo: str) -> bool:
    return bool(_REPO_RE.match(repo or "")) and repo.lower() not in PLACEHOLDER_REPOS and ".." not in repo


def find_github_token(github: dict) -> tuple[str, str]:
    """Returns (token, where it came from)."""
    for name in TOKEN_ENV_VARS:
        value = (os.environ.get(name) or "").strip()
        if value:
            return value, f"environment variable {name}"
    token_file = github.get("token_file")
    if token_file and Path(token_file).is_file():
        protect_file(Path(token_file))
        value = Path(token_file).read_text(encoding="utf-8-sig").strip()
        if value:
            return value, f"file {token_file}"
    value = (github.get("token") or "").strip()
    if value:
        return value, "config.json (github.token)"
    return "", ""


def default_config_path() -> Path:
    return TOOL_DIR / "config.json"


def load_config(path: str | Path | None = None) -> dict:
    if path is None:
        path = default_config_path()
    else:
        path = Path(path).expanduser()
        if not path.is_absolute() and not path.exists() and (TOOL_DIR / path).exists():
            path = TOOL_DIR / path
    path = path.resolve()

    if not path.exists():
        raise ConfigError(
            f"Config file not found: {path}\n"
            "      Run 'buildzipper init' to create one, or copy 'config.example.json' to 'config.json'."
        )
    try:
        # utf-8-sig: Notepad may save the file with a BOM.
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ConfigError(
            f"Could not read {path.name} (line {e.lineno}, column {e.colno}): {e.msg}.\n"
            "      Check for missing or extra commas and quotes."
        ) from None
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} must contain a JSON object ({{ ... }}).")

    cfg = _merge(copy.deepcopy(DEFAULTS), data)
    base = path.parent
    cfg["config_path"] = path
    cfg["output_dir"] = _resolve(base, cfg["output_dir"])

    drive = cfg["google_drive"]
    drive["credentials_file"] = _resolve(base, drive["credentials_file"])
    drive["token_file"] = _resolve(base, drive["token_file"])

    github = cfg["github"]
    github["repo"] = normalize_repo(github["repo"])
    if github.get("token_file"):
        github["token_file"] = _resolve(base, github["token_file"])
    github["token"], github["token_source"] = find_github_token(github)
    github["tag_prefix"] = github.get("tag_prefix") or ""
    if not re.fullmatch(r"[A-Za-z0-9._-]{0,20}", github["tag_prefix"]):
        raise ConfigError("github.tag_prefix may only contain letters, digits and . - _ (example: \"v\").")
    return cfg
