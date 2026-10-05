"""Loads config.json and fills in defaults."""

from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "product_name": "",
    "output_dir": "dist",
    "google_drive": {
        "enabled": True,
        "root_folder": "Unity Builds",
        "share_with_link": True,
        "credentials_file": "secrets/credentials.json",
        "token_file": "secrets/token.json",
    },
    "github": {
        "enabled": True,
        "repo": "",
        "token": "",
        "tag_prefix": "v",
        "target": "",
        "draft": False,
        "prerelease": False,
    },
}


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


def load_config(path: str | Path | None = None) -> dict:
    if path is None:
        path = TOOL_DIR / "config.json"
    else:
        path = Path(path).expanduser()
        if not path.is_absolute() and not path.exists() and (TOOL_DIR / path).exists():
            path = TOOL_DIR / path
    path = path.resolve()

    if not path.exists():
        raise ConfigError(
            f"Ayar dosyası bulunamadı: {path}\n"
            "      'config.example.json' dosyasını 'config.json' adıyla kopyalayıp düzenleyin "
            "(setup.bat / setup.sh bunu otomatik yapar)."
        )
    try:
        # utf-8-sig: Notepad may save the file with a BOM.
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ConfigError(
            f"{path.name} okunamadı (satır {e.lineno}, sütun {e.colno}): {e.msg}.\n"
            "      Virgülleri ve tırnakları kontrol edin."
        ) from None
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} bir JSON nesnesi ({{ ... }}) olmalı.")

    cfg = _merge(copy.deepcopy(DEFAULTS), data)
    base = path.parent
    cfg["config_path"] = path
    cfg["output_dir"] = _resolve(base, cfg["output_dir"])

    drive = cfg["google_drive"]
    drive["credentials_file"] = _resolve(base, drive["credentials_file"])
    drive["token_file"] = _resolve(base, drive["token_file"])

    github = cfg["github"]
    github["repo"] = normalize_repo(github["repo"])
    github["token"] = (github.get("token") or os.environ.get("GITHUB_TOKEN") or "").strip()
    github["tag_prefix"] = github.get("tag_prefix") or ""
    return cfg
