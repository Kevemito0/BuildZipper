import os
import stat
import zipfile

import pytest

from buildzipper.zipper import ZipError, find_mac_build, find_windows_build, make_zip


def _write(path, data=b"x", mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.chmod(path, mode)
    return path


@pytest.fixture
def windows_build(tmp_path):
    root = tmp_path / "Windows"
    _write(root / "MyGame.exe", b"exe")
    _write(root / "UnityCrashHandler64.exe", b"crash")
    _write(root / "UnityPlayer.dll", b"dll" * 1000)
    _write(root / "MyGame_Data" / "data.unity3d", b"data" * 1000)
    _write(root / "MyGame_BurstDebugInformation_DoNotShip" / "debug.pdb", b"debug")
    _write(root / "MyGame_BackUpThisFolder_ButDontShipItWithYourGame" / "il2cpp.cpp", b"src")
    return root


@pytest.fixture
def mac_build(tmp_path):
    root = tmp_path / "macOS"
    app = root / "MyGame.app"
    _write(app / "Contents" / "MacOS" / "MyGame", b"binary", mode=0o644)  # exec bit lost, e.g. built on Windows
    _write(app / "Contents" / "Frameworks" / "UnityPlayer.dylib", b"dylib", mode=0o644)
    _write(app / "Contents" / "Resources" / "Data" / "level0", b"level")
    _write(app / "Contents" / "Info.plist", b"<plist/>")
    _write(root / "MyGame_BackUpThisFolder_ButDontShipItWithYourGame" / "x.cpp", b"src")
    return root


def test_find_windows_build_accepts_folder_or_exe(windows_build):
    assert find_windows_build(windows_build) == windows_build
    assert find_windows_build(windows_build / "MyGame.exe") == windows_build


def test_find_windows_build_rejects_folder_without_game_exe(tmp_path):
    _write(tmp_path / "UnityCrashHandler64.exe")
    with pytest.raises(ZipError):
        find_windows_build(tmp_path)


def test_find_mac_build(mac_build):
    app = mac_build / "MyGame.app"
    assert find_mac_build(app) == app
    assert find_mac_build(mac_build) == app
    with pytest.raises(ZipError):
        find_mac_build(mac_build / "Missing.app")


def test_windows_zip_skips_do_not_ship_folders(windows_build, tmp_path):
    dest = make_zip(windows_build, tmp_path / "out" / "w.zip", root_name="MyGame_v1_Windows", log=lambda m: None)
    names = set(zipfile.ZipFile(dest).namelist())
    assert "MyGame_v1_Windows/MyGame.exe" in names
    assert "MyGame_v1_Windows/MyGame_Data/data.unity3d" in names
    assert "MyGame_v1_Windows/UnityCrashHandler64.exe" in names
    assert not any("DoNotShip" in n or "DontShip" in n for n in names)
    assert not (tmp_path / "out" / "w.zip.part").exists()


def test_mac_zip_marks_binaries_executable(mac_build, tmp_path):
    app = find_mac_build(mac_build)
    dest = make_zip(app, tmp_path / "m.zip", root_name=app.name, unix_permissions=True, log=lambda m: None)
    with zipfile.ZipFile(dest) as zf:
        infos = {i.filename: i for i in zf.infolist()}
    assert not any("DontShip" in n for n in infos)

    def mode(name):
        info = infos[name]
        assert info.create_system == 3
        return info.external_attr >> 16

    assert stat.S_IMODE(mode("MyGame.app/Contents/MacOS/MyGame")) == 0o755
    assert stat.S_IMODE(mode("MyGame.app/Contents/Frameworks/UnityPlayer.dylib")) == 0o755
    assert stat.S_IMODE(mode("MyGame.app/Contents/Info.plist")) == 0o644
    assert stat.S_ISDIR(mode("MyGame.app/"))
    assert stat.S_ISDIR(mode("MyGame.app/Contents/MacOS/"))


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_mac_zip_keeps_symlinks_and_unzips_with_permissions(mac_build, tmp_path):
    framework = mac_build / "MyGame.app" / "Contents" / "Frameworks" / "Foo.framework"
    _write(framework / "Versions" / "A" / "Foo", b"bin")
    os.symlink("A", framework / "Versions" / "Current")
    os.symlink("Versions/Current/Foo", framework / "Foo")

    dest = make_zip(mac_build / "MyGame.app", tmp_path / "m.zip", root_name="MyGame.app",
                    unix_permissions=True, log=lambda m: None)
    with zipfile.ZipFile(dest) as zf:
        link = zf.getinfo("MyGame.app/Contents/Frameworks/Foo.framework/Versions/Current")
        assert stat.S_ISLNK(link.external_attr >> 16)
        assert zf.read(link) == b"A"

    # Info-ZIP unzip honours the stored modes and symlinks, like macOS Archive Utility.
    if not __import__("shutil").which("unzip"):
        pytest.skip("unzip not installed")
    out = tmp_path / "extracted"
    assert os.system(f"unzip -q '{dest}' -d '{out}'") == 0
    binary = out / "MyGame.app" / "Contents" / "MacOS" / "MyGame"
    assert os.access(binary, os.X_OK)
    assert os.path.islink(out / "MyGame.app" / "Contents" / "Frameworks" / "Foo.framework" / "Foo")
    assert (out / "MyGame.app" / "Contents" / "Frameworks" / "Foo.framework" / "Foo").read_bytes() == b"bin"


def test_progress_is_logged(windows_build, tmp_path):
    lines = []
    make_zip(windows_build, tmp_path / "w.zip", root_name="x", log=lines.append)
    assert lines and lines[-1].strip().startswith("%100")
