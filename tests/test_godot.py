"""Godot project parsing and the `godot` command, using a fake Godot executable."""

import os
import stat
import sys
import textwrap
import zipfile

import pytest

from buildzipper import cli, godot
from test_upload_flow import FakeDrive, FakeGitHub

PROJECT_GODOT = """\
; Engine configuration file.
config_version=5

[application]

config/name="Shadow Game"
config/version="1.4.0"
run/main_scene="res://main.tscn"
config/features=PackedStringArray("4.3", "Forward Plus")
"""

EXPORT_PRESETS = '''\
[preset.0]

name="Windows Desktop"
platform="Windows Desktop"
runnable=true
export_filter="all_resources"
export_path="../out/game.exe"

[preset.0.options]

binary_format/embed_pck=false
ssh_remote_deploy/run_script="#!/usr/bin/env bash
export DISPLAY=:0
\\"{temp_dir}/{exe_name}\\" {cmd_args}"

[preset.1]

name="Mac"
platform="macOS"
export_path=""

[preset.1.options]

application/bundle_identifier="com.example.shadow"

[preset.2]

name="Linux"
platform="Linux"
custom_features=""
export_path=""

[preset.2.options]

binary_format/architecture="arm64"
'''

FAKE_GODOT = '''\
#!{python}
import os, sys, zipfile
args = sys.argv[1:]
if args == ["--version"]:
    print("4.3.stable.official.77dcf97d8")
    sys.exit(0)
if os.environ.get("FAKE_GODOT_FAIL"):
    print("ERROR: Cannot export project with preset: No export template found at the expected path")
    sys.exit(1)
assert args[0] == "--headless" and args[1] == "--path", args
mode, preset, out = args[3], args[4], args[5]
print("exporting", preset, mode)
if out.endswith(".zip"):
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr("Shadow_Game.app/Contents/MacOS/Shadow_Game", "bin")
elif out.endswith(".exe"):
    open(out, "w").write("exe")
    open(out[:-4] + ".pck", "w").write("pck")
else:
    open(out, "w").write("elf")
    open(os.path.splitext(out)[0] + ".pck", "w").write("pck")
'''


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "game"
    folder.mkdir()
    (folder / "project.godot").write_text(PROJECT_GODOT, encoding="utf-8")
    (folder / "export_presets.cfg").write_text(EXPORT_PRESETS, encoding="utf-8")
    return folder


@pytest.fixture
def fake_godot(tmp_path):
    if os.name == "nt":
        pytest.skip("fake Godot is a POSIX script")
    path = tmp_path / "fake-godot"
    path.write_text(FAKE_GODOT.format(python=sys.executable), encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


@pytest.fixture
def backends(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("BUILDZIPPER_GITHUB_TOKEN", raising=False)
    from buildzipper import gdrive, github_release

    github, drive = FakeGitHub(), FakeDrive()
    monkeypatch.setattr(github_release.requests, "Session", lambda: github)
    monkeypatch.setattr(gdrive, "load_credentials", lambda *a, **k: object())
    monkeypatch.setattr(gdrive, "DriveClient", lambda creds: drive)
    config = tmp_path / "config.json"
    config.write_text('{"github": {"repo": "me/game", "token": "t"}}', encoding="utf-8")
    return {"github": github, "drive": drive, "config": config}


def test_parse_cfg_handles_multiline_strings():
    cfg = godot.parse_cfg(EXPORT_PRESETS)
    assert cfg["preset.0"]["name"] == "Windows Desktop"
    assert cfg["preset.0.options"]["ssh_remote_deploy/run_script"].startswith("#!/usr/bin/env bash\nexport")
    assert cfg["preset.0.options"]["binary_format/embed_pck"] == "false"
    assert cfg["preset.2.options"]["binary_format/architecture"] == "arm64"


def test_load_project(project):
    p = godot.load_project(project / "project.godot")
    assert p.name == "Shadow Game" and p.version == "1.4.0"
    assert [x.name for x in p.presets] == ["Windows Desktop", "Mac", "Linux"]
    assert p.preset_for("macOS").name == "Mac"
    assert p.preset_for("Linux", "Windows Desktop").name == "Windows Desktop"
    assert godot.export_file_name(p, "Linux", p.preset_for("Linux")) == "Shadow_Game.arm64"


def test_missing_project(tmp_path):
    with pytest.raises(godot.GodotError, match="project.godot"):
        godot.load_project(tmp_path)


def test_godot_export_and_upload(project, fake_godot, backends, capsys):
    code = cli.main(["godot", "--config", str(backends["config"]), "--project", str(project), "--godot", str(fake_godot)])
    out = capsys.readouterr().out
    assert code == 0, out

    version_dir = project / "builds" / "1.4.0"
    assert (project / "builds" / ".gdignore").exists()
    assert (version_dir / "Windows" / "Shadow_Game.exe").exists()
    assert (version_dir / "Windows" / "Shadow_Game.pck").exists()
    zips = sorted(p.name for p in version_dir.glob("*.zip"))
    assert zips == ["Shadow_Game_v1.4.0_Linux.zip", "Shadow_Game_v1.4.0_Windows.zip", "Shadow_Game_v1.4.0_macOS.zip"]
    with zipfile.ZipFile(version_dir / "Shadow_Game_v1.4.0_macOS.zip") as zf:
        assert "Shadow_Game.app/Contents/MacOS/Shadow_Game" in zf.namelist()

    (release,) = backends["github"].releases
    assert release["name"] == "Shadow Game v1.4.0"
    assert sorted(a["name"] for a in release["assets"]) == zips
    assert "Godot 4.3.stable" in release["body"]


def test_godot_single_platform_export_only_then_skip_export(project, fake_godot, backends, capsys):
    base = ["godot", "--config", str(backends["config"]), "--project", str(project), "--godot", str(fake_godot), "--linux"]
    assert cli.main(base + ["--export-only", "--version", "2.0"]) == 0
    assert backends["github"].releases == []
    assert (project / "builds" / "2.0" / "Linux" / "Shadow_Game.arm64").exists()

    assert cli.main(base + ["--skip-export", "--version", "2.0", "--no-drive"]) == 0
    (release,) = backends["github"].releases
    assert [a["name"] for a in release["assets"]] == ["Shadow_Game_v2.0_Linux.zip"]


def test_godot_export_failure_explains_templates(project, fake_godot, backends, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_GODOT_FAIL", "1")
    code = cli.main(["godot", "--config", str(backends["config"]), "--project", str(project),
                     "--godot", str(fake_godot), "--windows"])
    out = capsys.readouterr().out
    assert code == 1
    assert "Manage Export Templates" in out
    assert backends["github"].releases == []


def test_godot_missing_preset(project, fake_godot, backends, capsys):
    code = cli.main(["godot", "--config", str(backends["config"]), "--project", str(project),
                     "--godot", str(fake_godot), "--windows", "--windows-preset", "Nope"])
    assert code == 2
    assert "no export preset 'Nope'" in capsys.readouterr().out


def test_godot_needs_a_version(project, fake_godot, backends, capsys):
    (project / "project.godot").write_text(PROJECT_GODOT.replace('config/version="1.4.0"\n', ""), encoding="utf-8")
    code = cli.main(["godot", "--config", str(backends["config"]), "--project", str(project), "--godot", str(fake_godot)])
    assert code == 2
    assert "Config > Version" in capsys.readouterr().out


def test_builds_folder_must_not_contain_the_project(project, fake_godot, backends, capsys):
    code = cli.main(["godot", "--config", str(backends["config"]), "--project", str(project),
                     "--godot", str(fake_godot), "--out-dir", str(project.parent)])
    assert code == 2
    assert "can't be the project folder" in capsys.readouterr().out


def test_clean_platform_folder_refuses_outside_paths(tmp_path):
    with pytest.raises(godot.GodotError):
        godot.clean_platform_folder(tmp_path / "elsewhere", tmp_path / "builds")
    with pytest.raises(godot.GodotError):
        godot.clean_platform_folder(tmp_path / "builds", tmp_path / "builds")


def test_find_godot(tmp_path, fake_godot, monkeypatch):
    assert godot.find_godot(str(fake_godot)) == fake_godot
    monkeypatch.setenv("GODOT", str(fake_godot))
    assert godot.find_godot() == fake_godot
    with pytest.raises(godot.GodotError):
        godot.find_godot(str(tmp_path / "missing"))
