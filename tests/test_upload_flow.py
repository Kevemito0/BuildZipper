"""End-to-end `upload` runs against fake GitHub and Google Drive back ends."""

import json
import re
from pathlib import Path

import pytest

from buildzipper import cli, gdrive, github_release
from buildzipper.gdrive import DriveClient


class FakeResponse:
    def __init__(self, status, data=None):
        self.status_code = status
        self._data = data
        self.text = json.dumps(data)

    def json(self):
        return self._data


class FakeGitHub:
    """Just enough of the GitHub Releases API for the uploader."""

    def __init__(self):
        self.headers = {}
        self.releases = []
        self.deleted_assets = []
        self._ids = iter(range(1, 1000))

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def request(self, method, url, params=None, json=None, data=None, headers=None, timeout=None):
        base = "https://api.github.com/repos/me/game"
        if method == "GET" and url == base:
            return FakeResponse(200, {"full_name": "me/game", "private": True, "html_url": "https://github.com/me/game"})
        if method == "GET" and url.startswith(base + "/releases/tags/"):
            tag = url.rsplit("/", 1)[1]
            found = [r for r in self.releases if r["tag_name"] == tag and not r["draft"]]
            return FakeResponse(200, found[0]) if found else FakeResponse(404, {"message": "Not Found"})
        if method == "GET" and url == base + "/releases":
            return FakeResponse(200, self.releases)
        if method == "POST" and url == base + "/releases":
            rid = next(self._ids)
            release = {
                "id": rid,
                "tag_name": json["tag_name"],
                "name": json["name"],
                "body": json["body"],
                "draft": json["draft"],
                "assets": [],
                "upload_url": f"https://uploads.github.com/repos/me/game/releases/{rid}/assets{{?name,label}}",
                "html_url": f"https://github.com/me/game/releases/tag/{json['tag_name']}",
            }
            self.releases.append(release)
            return FakeResponse(201, release)
        match = re.fullmatch(base + r"/releases/(\d+)", url)
        if method == "PATCH" and match:
            release = self._release(int(match.group(1)))
            release.update(json)
            return FakeResponse(200, release)
        match = re.fullmatch(base + r"/releases/assets/(\d+)", url)
        if method == "DELETE" and match:
            aid = int(match.group(1))
            self.deleted_assets.append(aid)
            for release in self.releases:
                release["assets"] = [a for a in release["assets"] if a["id"] != aid]
            return FakeResponse(204)
        match = re.fullmatch(r"https://uploads.github.com/repos/me/game/releases/(\d+)/assets", url)
        if method == "POST" and match:
            assert headers["Content-Type"] == "application/zip"
            content = b""
            while chunk := data.read(65536):
                content += chunk
            assert len(content) == len(data)
            asset = {"id": next(self._ids), "name": params["name"], "size": len(content)}
            self._release(int(match.group(1)))["assets"].append(asset)
            return FakeResponse(201, asset)
        raise AssertionError(f"unexpected call {method} {url}")

    def _release(self, rid):
        return next(r for r in self.releases if r["id"] == rid)


class FakeDrive:
    def __init__(self):
        self.folders = {}
        self.files = {}
        self.shared = []

    def user_email(self):
        return "me@example.com"

    def find_or_create_folder(self, name, parent_id=None):
        return self.folders.setdefault((name, parent_id), f"folder{len(self.folders)}")

    def share_with_link(self, file_id):
        self.shared.append(file_id)

    def upload_file(self, path, folder_id, log=print):
        self.files[(folder_id, path.name)] = path.stat().st_size
        return {"id": path.name, "webViewLink": f"https://drive.google.com/file/d/{path.name}/view"}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("BUILDZIPPER_GITHUB_TOKEN", raising=False)
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps({"google_drive": {"root_folder": "Builds", "share_with_link": True}, "github": {"repo": "me/game", "token": "t"}}),
        encoding="utf-8",
    )
    win = tmp_path / "Builds" / "Windows"
    (win / "Game_Data").mkdir(parents=True)
    (win / "Game.exe").write_bytes(b"exe" * 100)
    (win / "Game_Data" / "level0").write_bytes(b"lvl" * 100)
    mac = tmp_path / "Builds" / "macOS" / "Game.app" / "Contents" / "MacOS"
    mac.mkdir(parents=True)
    (mac / "Game").write_bytes(b"bin" * 100)

    github = FakeGitHub()
    drive = FakeDrive()
    monkeypatch.setattr(github_release.requests, "Session", lambda: github)
    monkeypatch.setattr(gdrive, "load_credentials", lambda *a, **k: object())
    monkeypatch.setattr(gdrive, "DriveClient", lambda creds: drive)

    def run(*extra):
        return cli.main(["upload", "--config", str(config), "--out-dir", str(tmp_path / "zips"), *extra])

    return {"run": run, "github": github, "drive": drive, "win": win, "mac": mac.parents[1], "tmp": tmp_path}


def test_upload_both_platforms(setup, capsys):
    code = setup["run"]("--version", "1.0.0", "--name", "Gölge Oyunu", "--windows", str(setup["win"]),
                        "--mac", str(setup["mac"]), "--notes", "First release")
    assert code == 0, capsys.readouterr().out

    zips = sorted(p.name for p in (setup["tmp"] / "zips").iterdir())
    assert zips == ["Golge_Oyunu_v1.0.0_Windows.zip", "Golge_Oyunu_v1.0.0_macOS.zip"]

    drive = setup["drive"]
    assert ("v1.0.0", "folder0") in drive.folders  # version folder inside the root folder
    assert len(drive.files) == 2 and drive.shared == ["folder1"]

    (release,) = setup["github"].releases
    assert release["tag_name"] == "v1.0.0" and release["name"] == "Gölge Oyunu v1.0.0"
    assert sorted(a["name"] for a in release["assets"]) == zips
    assert "First release" in release["body"]
    assert release["body"].count("drive.google.com") == 2


def test_platforms_uploaded_separately_end_up_in_one_release(setup):
    run, github = setup["run"], setup["github"]
    assert run("--version", "2.0", "--name", "Game", "--windows", str(setup["win"]), "--no-drive") == 0
    assert run("--version", "v2.0", "--name", "Game", "--mac", str(setup["mac"]), "--no-drive") == 0
    # Re-uploading Windows replaces the old file instead of adding a duplicate.
    assert run("--version", "2.0", "--name", "Game", "--windows", str(setup["win"]), "--no-drive") == 0

    (release,) = github.releases
    assert sorted(a["name"] for a in release["assets"]) == ["Game_v2.0_Windows.zip", "Game_v2.0_macOS.zip"]
    assert len(github.deleted_assets) == 1
    assert "<!-- bz:Windows -->" in release["body"] and "<!-- bz:macOS -->" in release["body"]


def test_drive_failure_does_not_stop_github(setup, monkeypatch, capsys):
    def broken(*a, **k):
        raise gdrive.DriveError("not signed in")

    monkeypatch.setattr(gdrive, "load_credentials", broken)
    code = setup["run"]("--version", "3.0", "--windows", str(setup["win"]))
    out = capsys.readouterr().out
    assert code == 1
    assert "not signed in" in out and "Google Drive" in out
    assert setup["github"].releases[0]["assets"][0]["name"] == "Game_v3.0_Windows.zip"


def test_zip_only_and_bad_input(setup, capsys):
    assert setup["run"]("--version", "1", "--windows", str(setup["win"]), "--zip-only") == 0
    assert setup["github"].releases == []
    assert setup["run"]("--version", "1 0", "--windows", str(setup["win"])) == 2
    assert setup["run"]("--version", "1", "--mac", str(setup["win"])) == 2
    assert setup["run"]("--version", "1") == 2


def test_check_command(setup, capsys):
    config = setup["tmp"] / "config.json"
    assert cli.main(["check", "--config", str(config)]) == 0
    assert "me/game (private)" in capsys.readouterr().out


# ---- DriveClient against a fake googleapiclient service ----


class _Call:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result

    def next_chunk(self, num_retries=0):
        return None, self.result


class FakeService:
    def __init__(self, existing=()):
        self.existing = list(existing)
        self.log = []

    def files(self):
        return self

    def permissions(self):
        return self

    def list(self, q, **kwargs):
        self.log.append(("list", q))
        return _Call({"files": self.existing})

    def create(self, body=None, media_body=None, fileId=None, fields=None):
        self.log.append(("create", body, fileId))
        return _Call({"id": "new", "webViewLink": "https://drive/new"})

    def update(self, fileId, media_body, fields):
        self.log.append(("update", fileId))
        return _Call({"id": fileId, "webViewLink": "https://drive/" + fileId})


def test_drive_client_creates_folder_and_escapes_names():
    service = FakeService()
    client = DriveClient(None, service=service)
    assert client.find_or_create_folder("Game's Builds", parent_id="root1") == "new"
    query = service.log[0][1]
    assert "name = 'Game\\'s Builds'" in query and "'root1' in parents" in query
    assert service.log[1][1]["parents"] == ["root1"]


def test_drive_client_upload_replaces_existing(tmp_path):
    zip_path = tmp_path / "a.zip"
    zip_path.write_bytes(b"zip")
    service = FakeService(existing=[{"id": "old"}])
    result = DriveClient(None, service=service).upload_file(zip_path, "folder", log=lambda m: None)
    assert result["webViewLink"] == "https://drive/old"
    assert ("update", "old") in service.log

    service = FakeService()
    result = DriveClient(None, service=service).upload_file(Path(zip_path), "folder", log=lambda m: None)
    assert service.log[-1][0] == "create" and service.log[-1][1] == {"name": "a.zip", "parents": ["folder"]}


# ---- Linux, prebuilt macOS zips, checksums ----


def test_linux_and_prebuilt_mac_zip(setup, capsys):
    import hashlib
    import stat
    import zipfile

    tmp = setup["tmp"]
    linux = tmp / "Builds" / "Linux"
    linux.mkdir(parents=True)
    (linux / "Game.x86_64").write_bytes(b"elf" * 10)
    (linux / "Game.pck").write_bytes(b"pck" * 10)
    mac_zip = tmp / "Builds" / "Game-mac.zip"
    with zipfile.ZipFile(mac_zip, "w") as zf:
        zf.writestr("Game.app/Contents/MacOS/Game", b"bin")

    code = setup["run"]("--version", "4.0", "--name", "Game", "--linux", str(linux), "--mac", str(mac_zip))
    assert code == 0, capsys.readouterr().out

    out = tmp / "zips"
    assert (out / "Game_v4.0_macOS.zip").read_bytes() == mac_zip.read_bytes()
    with zipfile.ZipFile(out / "Game_v4.0_Linux.zip") as zf:
        binary = zf.getinfo("Game_v4.0_Linux/Game.x86_64")
        assert stat.S_IMODE(binary.external_attr >> 16) & 0o111
        assert not stat.S_IMODE(zf.getinfo("Game_v4.0_Linux/Game.pck").external_attr >> 16) & 0o111

    (release,) = setup["github"].releases
    digest = hashlib.sha256((out / "Game_v4.0_Linux.zip").read_bytes()).hexdigest()
    assert f"SHA-256 `{digest}`" in release["body"]
    assert "<!-- bz:Linux -->" in release["body"]


def test_sensitive_files_in_build_are_reported(setup, capsys):
    (setup["win"] / ".env").write_text("SECRET=1")
    assert setup["run"]("--version", "5.0", "--windows", str(setup["win"]), "--zip-only") == 0
    out = capsys.readouterr().out
    assert "look like secrets" in out and ".env" in out


def test_tokens_never_printed(setup, monkeypatch, capsys):
    token = "github_pat_" + "A1b2C3d4" * 8

    def broken(*a, **k):
        raise RuntimeError(f"request failed with Authorization: Bearer {token}")

    monkeypatch.setattr(cli, "upload_to_github", broken)
    assert setup["run"]("--version", "6.0", "--windows", str(setup["win"]), "--no-drive") == 1
    out = capsys.readouterr().out
    assert token not in out and "…[hidden]" in out


def test_github_upload_refuses_foreign_upload_url(tmp_path):
    from buildzipper.github_release import GitHubError, GitHubReleases

    gh = GitHubReleases("me/game", "t", log=lambda m: None, session=FakeGitHub())
    zip_path = tmp_path / "a.zip"
    zip_path.write_bytes(b"zip")
    release = {"id": 1, "assets": [], "upload_url": "https://evil.example.com/upload{?name}"}
    with pytest.raises(GitHubError, match="Unexpected upload address"):
        gh.upload_asset(release, zip_path)


@pytest.mark.parametrize("repo", ["", "me", "me/game/extra", "../x/y", "your-name/your-game", "me/ga me"])
def test_github_rejects_bad_repo_names(repo):
    from buildzipper.github_release import GitHubError, GitHubReleases

    with pytest.raises(GitHubError):
        GitHubReleases(repo, "t", session=FakeGitHub())
