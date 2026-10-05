"""GitHub Releases upload (the "Releases" section on the repository page)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import requests

from .naming import format_size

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
        if not repo or repo.count("/") != 1 or repo.endswith("/OYUN-REPON"):
            raise GitHubError(
                "config.json → github.repo alanına release'lerin gideceği repoyu "
                "'kullanici/repo' şeklinde yazın (örnek: Kevemito0/OyunAdi)."
            )
        if not token:
            raise GitHubError(
                "GitHub token bulunamadı. config.json → github.token alanına token'ı yapıştırın "
                "(README → 'GitHub token')."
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
        resp = self.session.get(f"{API}/repos/{self.repo}/releases/tags/{quote(tag, safe='')}", timeout=60)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code != 404:
            raise GitHubError(self._explain(resp))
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
                f"{path.name} {format_size(size)}; GitHub release dosyaları 2 GB'tan küçük olmalı. "
                "Bu dosya sadece Google Drive'a yüklenebilir."
            )
        for asset in release.get("assets", []):
            if asset.get("name") == path.name:
                self.log(f"  Release'te aynı isimli dosya var, değiştiriliyor: {path.name}")
                self._request("DELETE", f"{API}/repos/{self.repo}/releases/assets/{asset['id']}", ok=(204,))

        upload_url = release["upload_url"].split("{", 1)[0]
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
        return resp.json()

    # ---- helpers ----

    def _request(self, method: str, url: str, *, ok=(200, 201), timeout=60, **kwargs) -> requests.Response:
        try:
            resp = self.session.request(method, url, timeout=timeout, **kwargs)
        except requests.RequestException as e:
            raise GitHubError(f"GitHub'a bağlanılamadı: {e}") from None
        if resp.status_code not in ok:
            raise GitHubError(self._explain(resp))
        return resp

    def _explain(self, resp: requests.Response) -> str:
        try:
            message = resp.json().get("message", "")
        except ValueError:
            message = resp.text[:200]
        if resp.status_code == 401:
            return "GitHub token geçersiz ya da süresi dolmuş. Yeni token oluşturup config.json'a yazın."
        if resp.status_code in (403, 404):
            return (
                f"GitHub '{self.repo}' reposuna erişilemedi ({resp.status_code}: {message}).\n"
                "      Repo adını ve token'ın bu repo için 'Contents: Read and write' iznini kontrol edin."
            )
        if resp.status_code == 422:
            return f"GitHub isteği reddetti (422): {message}. {resp.text[:300]}"
        return f"GitHub API hatası ({resp.status_code}): {message}"
