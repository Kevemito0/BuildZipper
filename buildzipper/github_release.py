"""GitHub Releases upload (the "Releases" section on the repository page)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import requests

from .config import is_valid_repo
from .naming import format_size
from .security import redact

API = "https://api.github.com"
MAX_ASSET_SIZE = 2 * 1024**3  # GitHub limit: each release file must be smaller than 2 GiB


class GitHubError(Exception):
    """Raised for GitHub API errors, with a hint on how to fix them."""


class _ProgressFile:
    """File wrapper that reports upload progress while requests streams it."""

    def __init__(self, path: Path, log: Callable[[str], None]):
        self._file = open(path, "rb")
        self._size = os.path.getsize(path)
        self._sent = 0
        self._next = 10
        self._log = log

    def __len__(self) -> int:
        return self._size

    def read(self, size: int = -1) -> bytes:
        chunk = self._file.read(size)
        self._sent += len(chunk)
        percent = self._sent * 100 // max(self._size, 1)
        if percent >= self._next:
            self._log(f"  %{percent}")
            self._next = (percent // 10 + 1) * 10
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._file.close()


class GitHubReleases:
    def __init__(self, repo: str, token: str, *, log: Callable[[str], None] = print, session=None):
        if not is_valid_repo(repo):
            raise GitHubError(
                "Set github.repo in config.json to the repository that should get the releases, "
                "as 'owner/repo' (example: your-name/your-game)."
            )
        if not token:
            raise GitHubError(
                "No GitHub token found. Run 'buildzipper init', or save the token in "
                "secrets/github_token.txt (see docs/github.md)."
            )
        self.repo = repo
        self.log = log
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "buildzipper",
            }
        )

    # ---- API calls ----

    def check_access(self) -> dict:
        return self._request("GET", f"{API}/repos/{self.repo}").json()

    def find_release(self, tag: str) -> dict | None:
        resp = self._request("GET", f"{API}/repos/{self.repo}/releases/tags/{quote(tag, safe='')}", ok=(200, 404))
        if resp.status_code == 200:
            return resp.json()
        # Draft releases have no tag yet, so the endpoint above can't find them.
        for page in range(1, 6):
            releases = self._request(
                "GET", f"{API}/repos/{self.repo}/releases", params={"per_page": 100, "page": page}
            ).json()
            for release in releases:
                if release.get("tag_name") == tag:
                    return release
            if len(releases) < 100:
                break
        return None

    def create_release(
        self, tag: str, name: str, body: str, *, draft: bool = False, prerelease: bool = False, target: str = ""
    ) -> dict:
        payload = {"tag_name": tag, "name": name, "body": body, "draft": draft, "prerelease": prerelease}
        if target:
            payload["target_commitish"] = target
        return self._request("POST", f"{API}/repos/{self.repo}/releases", json=payload).json()

    def update_release(self, release: dict, **fields) -> dict:
        return self._request("PATCH", f"{API}/repos/{self.repo}/releases/{release['id']}", json=fields).json()

    def upload_asset(self, release: dict, path: Path) -> dict:
        """Uploads a file to the release; an existing file with the same name is replaced."""
        size = path.stat().st_size
        if size >= MAX_ASSET_SIZE:
            raise GitHubError(
                f"{path.name} is {format_size(size)}; GitHub release files must be smaller than 2 GB. "
                "This file can only be uploaded to Google Drive."
            )
        for asset in release.get("assets", []):
            if asset.get("name") == path.name:
                self.log(f"  The release already has a file with this name, replacing it: {path.name}")
                self._request("DELETE", f"{API}/repos/{self.repo}/releases/assets/{asset['id']}", ok=(204,))

        upload_url = release["upload_url"].split("{", 1)[0]
        if not upload_url.startswith("https://uploads.github.com/"):
            # Never send the token anywhere but GitHub.
            raise GitHubError(f"Unexpected upload address from GitHub: {upload_url}")
        with _ProgressFile(path, self.log) as body:
            resp = self._request(
                "POST",
                upload_url,
                params={"name": path.name},
                data=body,
                headers={"Content-Type": "application/zip"},
                timeout=(30, 600),
                ok=(201,),
            )
        asset = resp.json()
        if asset.get("size") not in (None, size):
            raise GitHubError(f"{path.name} was not uploaded completely ({asset.get('size')} of {size} bytes). Try again.")
        return asset

    # ---- helpers ----

    def _request(self, method: str, url: str, *, ok=(200, 201), timeout=60, **kwargs) -> requests.Response:
        try:
            resp = self.session.request(method, url, timeout=timeout, **kwargs)
        except requests.RequestException as e:
            raise GitHubError(redact(f"Could not connect to GitHub: {e}")) from None
        if resp.status_code not in ok:
            raise GitHubError(self._explain(resp))
        return resp

    def _explain(self, resp: requests.Response) -> str:
        try:
            message = resp.json().get("message", "")
        except ValueError:
            message = resp.text[:200]
        message = redact(message)
        if resp.status_code == 401:
            return "The GitHub token is invalid or has expired. Create a new one (see docs/github.md)."
        if resp.status_code in (403, 404):
            return (
                f"Could not access the GitHub repository '{self.repo}' ({resp.status_code}: {message}).\n"
                "      Check the repository name and that the token has 'Contents: Read and write' for it."
            )
        if resp.status_code == 422:
            return f"GitHub rejected the request (422): {message}. {redact(resp.text[:300])}"
        return f"GitHub API error ({resp.status_code}): {message}"
