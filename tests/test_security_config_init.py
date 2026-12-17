import json
import os
import stat

import pytest

from buildzipper import cli
from buildzipper.config import ConfigError, load_config
from buildzipper.security import find_sensitive_files, redact, sha256_file, write_secret


@pytest.fixture(autouse=True)
def no_token_env(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("BUILDZIPPER_GITHUB_TOKEN", raising=False)


def test_redact_masks_github_and_google_tokens():
    text = "a ghp_" + "x" * 36 + " b github_pat_" + "y" * 60 + " c ya29." + "z" * 40
    out = redact(text)
    assert "x" * 36 not in out and "y" * 60 not in out and "z" * 40 not in out
    assert out.count("[hidden]") == 3
    assert redact("nothing secret here") == "nothing secret here"


def test_find_sensitive_files(tmp_path):
    (tmp_path / "Game_Data").mkdir()
    (tmp_path / "Game_Data" / "level0").write_text("x")
    (tmp_path / ".env").write_text("x")
    (tmp_path / "Game_Data" / "server.pem").write_text("x")
    names = sorted(p.name for p in find_sensitive_files(tmp_path))
    assert names == [".env", "server.pem"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_write_secret_is_private(tmp_path):
    path = tmp_path / "secrets" / "token.txt"
    write_secret(path, "abc")
    assert path.read_text() == "abc"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_sha256_file(tmp_path):
    path = tmp_path / "a"
    path.write_bytes(b"abc")
    assert sha256_file(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def _config(tmp_path, github):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"github": github}), encoding="utf-8")
    return path


def test_token_lookup_order(tmp_path, monkeypatch):
    path = _config(tmp_path, {"repo": "me/game", "token": "from-config"})
    cfg = load_config(path)
    assert cfg["github"]["token"] == "from-config"
    assert cfg["github"]["token_source"].startswith("config.json")

    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "github_token.txt").write_text("from-file\n")
    assert load_config(path)["github"]["token"] == "from-file"

    monkeypatch.setenv("GITHUB_TOKEN", "from-gh-env")
    assert load_config(path)["github"]["token"] == "from-gh-env"
    monkeypatch.setenv("BUILDZIPPER_GITHUB_TOKEN", "from-bz-env")
    cfg = load_config(path)
    assert cfg["github"]["token"] == "from-bz-env"
    assert cfg["github"]["token_source"] == "environment variable BUILDZIPPER_GITHUB_TOKEN"


def test_link_sharing_is_off_by_default(tmp_path):
    assert load_config(_config(tmp_path, {}))["google_drive"]["share_with_link"] is False


def test_bad_tag_prefix_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="tag_prefix"):
        load_config(_config(tmp_path, {"tag_prefix": "../"}))


def _answers(*values):
    it = iter(values)
    return lambda prompt: next(it)


def test_init_writes_config_and_private_token_file(tmp_path, capsys):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"github": {"token": "github_pat_old"}}), encoding="utf-8")
    args = cli.build_parser().parse_args(["init", "--config", str(path)])
    code = cli.cmd_init(
        args,
        None,
        # GitHub on, bad repo, good repo URL, Drive on, folder name, link sharing on
        ask=_answers("", "nope", "https://github.com/me/game.git", "y", "My Builds", "y"),
        ask_secret=_answers("github_pat_new"),
    )
    assert code == 0, capsys.readouterr().out

    data = json.loads(path.read_text())
    assert data["github"]["repo"] == "me/game"
    assert data["github"]["token"] == ""  # moved out of config.json
    assert data["google_drive"]["root_folder"] == "My Builds"
    assert data["google_drive"]["share_with_link"] is True

    token_file = tmp_path / "secrets" / "github_token.txt"
    assert token_file.read_text().strip() == "github_pat_new"
    if os.name != "nt":
        assert stat.S_IMODE(token_file.stat().st_mode) == 0o600

    cfg = load_config(path)
    assert cfg["github"]["token"] == "github_pat_new"


def test_init_can_turn_services_off(tmp_path):
    path = tmp_path / "config.json"
    args = cli.build_parser().parse_args(["init", "--config", str(path)])
    assert cli.cmd_init(args, None, ask=_answers("n", "n"), ask_secret=_answers()) == 0
    data = json.loads(path.read_text())
    assert data["github"]["enabled"] is False and data["google_drive"]["enabled"] is False
