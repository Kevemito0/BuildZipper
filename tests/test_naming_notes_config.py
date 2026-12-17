import json
from datetime import datetime

import pytest

from buildzipper.config import ConfigError, load_config, normalize_repo
from buildzipper.naming import VersionError, format_size, normalize_version, safe_name, zip_name
from buildzipper.notes import download_line, merge_body, new_body


@pytest.mark.parametrize("raw, expected", [("1.2.0", "1.2.0"), (" v1.2 ", "1.2"), ("V3", "3"), ("1.0.0-beta+5", "1.0.0-beta+5")])
def test_normalize_version(raw, expected):
    assert normalize_version(raw) == expected


@pytest.mark.parametrize("raw", ["", "v", "1 2", "1/2", "-1"])
def test_normalize_version_rejects(raw):
    with pytest.raises(VersionError):
        normalize_version(raw)


def test_safe_name_and_zip_name():
    assert safe_name("Şahane Oyun: Gölge") == "Sahane_Oyun_Golge"
    assert safe_name("???") == "Build"
    assert zip_name("My Game", "v1.0.0", "Windows") == "My_Game_v1.0.0_Windows.zip"


def test_format_size():
    assert format_size(512) == "512 B"
    assert format_size(1536) == "1.5 KB"
    assert format_size(5 * 1024**3) == "5.0 GB"


def test_new_body_contains_lines_and_notes():
    lines = {"Windows": download_line("Windows", "a.zip", 2048, "https://drive/x")}
    body = new_body(lines, notes="New level", engine="Unity 2022.3.1f1", now=datetime(2026, 1, 2, 3, 4))
    assert "[Google Drive](https://drive/x)" in body
    assert "<!-- bz:Windows -->" in body
    assert "New level" in body
    assert "Unity 2022.3.1f1 · 2026-01-02 03:04" in body


def test_merge_body_replaces_and_appends_platform_lines():
    first = new_body({"Windows": download_line("Windows", "old.zip", 1)}, notes="Notes here")
    mac = download_line("macOS", "m.zip", 1)
    merged = merge_body(first, {"macOS": mac})
    assert "old.zip" in merged and "m.zip" in merged and "Notes here" in merged
    assert merged.index("old.zip") < merged.index("m.zip") < merged.index("Notes here")

    win = download_line("Windows", "new.zip", 1)
    merged_again = merge_body(merged, {"Windows": win})
    assert "old.zip" not in merged_again and "new.zip" in merged_again
    assert merged_again.count("<!-- bz:") == 2


def test_merge_body_without_markers_prepends_downloads():
    merged = merge_body("Hand-written description", {"Windows": download_line("Windows", "w.zip", 1)})
    assert merged.startswith("## Downloads")
    assert merged.rstrip().endswith("Hand-written description")


def test_load_config_merges_defaults_and_resolves_paths(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("BUILDZIPPER_GITHUB_TOKEN", raising=False)
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps({"github": {"repo": "https://github.com/a/b.git"}}), encoding="utf-8")
    cfg = load_config(cfg_file)
    assert cfg["github"]["repo"] == "a/b"
    assert cfg["github"]["tag_prefix"] == "v"
    assert cfg["google_drive"]["token_file"] == tmp_path / "secrets" / "token.json"
    assert cfg["output_dir"] == tmp_path / "dist"

    monkeypatch.setenv("GITHUB_TOKEN", "from-env")
    assert load_config(cfg_file)["github"]["token"] == "from-env"


def test_load_config_errors(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text('{"github": {"repo": "a/b",}}', encoding="utf-8")
    with pytest.raises(ConfigError, match="line"):
        load_config(bad)


def test_normalize_repo():
    assert normalize_repo(" Kevemito0/Game ") == "Kevemito0/Game"
    assert normalize_repo("https://github.com/Kevemito0/Game/") == "Kevemito0/Game"
