"""Small safety helpers: keeping secrets private and builds clean.

- redact():            masks access tokens before anything is printed.
- protect_file/dir():  makes secret files readable only by the current user (macOS / Linux).
- find_sensitive_files(): warns when a build folder contains files that look like secrets.
- sha256_file():       checksum shown next to each download so players can verify the file.
"""

from __future__ import annotations

import fnmatch
import hashlib
import os
import re
from pathlib import Path

# GitHub tokens (classic, fine-grained, OAuth, app) and Google OAuth tokens.
_TOKEN_RE = re.compile(
    r"(github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|ya29\.[A-Za-z0-9_\-]{20,}|1//[A-Za-z0-9_\-]{20,})"
)

# File names that should almost never be shipped inside a game build.
SENSITIVE_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.keystore",
    "*.jks",
    "id_rsa*",
    "id_ed25519*",
    "credentials.json",
    "client_secret*.json",
    "token.json",
    "github_token*",
    ".git-credentials",
    ".npmrc",
    ".pypirc",
)


def redact(text: str) -> str:
    """Replaces anything that looks like an access token with a masked version."""
    return _TOKEN_RE.sub(lambda m: m.group(0)[:8] + "…[hidden]", str(text))


def protect_dir(path: Path) -> None:
    """Creates `path` (if needed) and limits it to the current user on macOS / Linux."""
    path.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def protect_file(path: Path) -> None:
    """Limits a secret file to the current user on macOS / Linux (Windows user folders are already private)."""
    if os.name != "nt" and path.exists():
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def write_secret(path: Path, text: str) -> None:
    """Writes a secret file that only the current user can read."""
    protect_dir(path.parent)
    if os.name != "nt":
        # Create the file with private permissions from the start, not after writing.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        protect_file(path)
    else:
        path.write_text(text, encoding="utf-8")


def is_sensitive(name: str) -> bool:
    lower = name.lower()
    return any(fnmatch.fnmatchcase(lower, pattern) for pattern in SENSITIVE_PATTERNS)


def find_sensitive_files(root: Path, limit: int = 20) -> list[Path]:
    """Returns files under `root` whose names look like keys, tokens or credentials."""
    root = Path(root)
    if root.is_file():
        return [root] if is_sensitive(root.name) else []
    found: list[Path] = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            if is_sensitive(name):
                found.append(Path(dirpath) / name)
                if len(found) >= limit:
                    return found
    return found


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()
