"""Creates zip archives from game build output (Unity or Godot).

macOS and Linux builds need care: the game binary must keep its executable bit, otherwise
the game won't start after unzipping. Windows file systems have no such bit, so for macOS and
Linux archives the Unix permissions are written into the zip explicitly (this also fixes
builds made on a Windows PC). Symlinks inside .app bundles are kept.
"""

from __future__ import annotations

import fnmatch
import os
import shutil
import stat
import time
import zipfile
from pathlib import Path
from typing import Callable, Iterator

from .naming import LINUX, MAC, format_size
from .security import find_sensitive_files

# Folders/files engines put next to the build that must not be shipped.
EXCLUDE_PATTERNS = (
    "*_BurstDebugInformation_DoNotShip",
    "*_BackUpThisFolder_ButDontShipItWithYourGame",
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
    ".gdignore",
)
CRASH_HANDLERS = {"unitycrashhandler64.exe", "unitycrashhandler32.exe"}
# Executable extensions used by Godot and Unity Linux exports.
LINUX_BINARY_EXTENSIONS = (".x86_64", ".x86_32", ".x86", ".arm64", ".arm32", ".rv64", ".sh")
_COPY_CHUNK = 1024 * 1024
_MIN_DATE = (1980, 1, 1, 0, 0, 0)


class ZipError(Exception):
    """Raised when a build can't be found or zipped."""


def is_excluded(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in EXCLUDE_PATTERNS)


def find_windows_build(path: str | Path) -> Path:
    """Returns the Windows build folder for a folder or .exe path."""
    path = Path(path)
    if path.is_file() and path.suffix.lower() == ".exe":
        path = path.parent
    if not path.is_dir():
        raise ZipError(f"Windows build folder not found: {path}")
    exes = [p for p in path.glob("*.exe") if p.name.lower() not in CRASH_HANDLERS]
    if not exes:
        raise ZipError(f"No game .exe found in '{path}'. Make sure you passed the Windows build folder.")
    return path


def windows_exe_name(folder: Path) -> str:
    exes = sorted(p for p in folder.glob("*.exe") if p.name.lower() not in CRASH_HANDLERS)
    # Godot can export an extra "<name>.console.exe" next to the game.
    exes.sort(key=lambda p: p.name.lower().endswith(".console.exe"))
    return exes[0].stem if exes else folder.name


def find_mac_build(path: str | Path) -> Path:
    """Returns the macOS build: a .app bundle, or a .zip that already contains one (Godot's export).

    Accepts the .app / .zip itself, or a folder that contains exactly one of them.
    """
    path = Path(path)
    if path.suffix.lower() == ".app" and path.is_dir():
        return path
    if path.suffix.lower() == ".zip" and path.is_file():
        return _check_mac_zip(path)
    if path.is_dir():
        apps = sorted(p for p in path.iterdir() if p.suffix.lower() == ".app" and p.is_dir())
        if len(apps) == 1:
            return apps[0]
        if len(apps) > 1:
            names = ", ".join(p.name for p in apps)
            raise ZipError(f"'{path}' contains more than one .app ({names}). Pass the .app path directly.")
        zips = sorted(p for p in path.iterdir() if p.suffix.lower() == ".zip" and p.is_file())
        if len(zips) == 1:
            return _check_mac_zip(zips[0])
    raise ZipError(f"macOS build (.app or .zip) not found: {path}")


def _check_mac_zip(path: Path) -> Path:
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
    except zipfile.BadZipFile:
        raise ZipError(f"'{path}' is not a valid zip file.") from None
    if not any(".app/" in name for name in names):
        raise ZipError(f"'{path}' does not contain a macOS .app bundle.")
    return path


def find_linux_build(path: str | Path) -> Path:
    """Returns the Linux build folder for a folder or game binary path."""
    path = Path(path)
    if path.is_file():
        path = path.parent
    if not path.is_dir():
        raise ZipError(f"Linux build folder not found: {path}")
    if not linux_binaries(path):
        raise ZipError(
            f"No Linux game binary found in '{path}' (expected a file like MyGame.x86_64). "
            "Make sure you passed the Linux build folder."
        )
    return path


def linux_binaries(folder: Path) -> list[Path]:
    found = []
    for p in sorted(folder.iterdir()):
        if not p.is_file():
            continue
        if p.name.lower().endswith(LINUX_BINARY_EXTENSIONS[:-1]):
            found.append(p)
        elif os.name != "nt" and "." not in p.name and os.access(p, os.X_OK):
            found.append(p)
    return found


def linux_binary_name(folder: Path) -> str:
    binaries = linux_binaries(folder)
    return binaries[0].name.split(".")[0] if binaries else folder.name


def copy_zip(source: Path, dest: Path) -> Path:
    """Copies an already-zipped build (e.g. Godot's macOS export) to `dest`."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() == dest.resolve():
        return dest
    tmp = dest.with_name(dest.name + ".part")
    try:
        shutil.copyfile(source, tmp)
        os.replace(tmp, dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return dest


def warn_sensitive_files(source: Path, log: Callable[[str], None]) -> list[Path]:
    """Logs a warning for files in the build that look like keys or credentials."""
    found = find_sensitive_files(source)
    if found:
        log("WARNING: the build contains files that look like secrets. Check they are meant to ship:")
        for path in found:
            log(f"  ! {path}")
    return found


def make_zip(
    source: str | Path,
    dest: str | Path,
    *,
    root_name: str,
    unix_permissions: bool = False,
    platform: str = MAC,
    log: Callable[[str], None] = print,
) -> Path:
    """Zips the contents of `source` into `dest`, under a top-level folder named `root_name`.

    unix_permissions=True writes Unix file modes (needed for macOS and Linux builds) and keeps
    symlinks. `platform` decides which files are marked executable.
    """
    source = Path(source)
    dest = Path(dest)
    keep_symlinks = unix_permissions and os.name != "nt"
    entries = list(_iter_tree(source, keep_symlinks))
    total = sum(os.path.getsize(p) for p, kind in entries if kind == "file")
    progress = _Progress(total, log)

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
            _add_dir(zf, str(source), root_name, unix_permissions)
            for full, kind in entries:
                arcname = root_name + "/" + os.path.relpath(full, source).replace(os.sep, "/")
                if kind == "dir":
                    _add_dir(zf, full, arcname, unix_permissions)
                elif kind == "link":
                    _add_symlink(zf, full, arcname)
                else:
                    progress.add(_add_file(zf, full, arcname, unix_permissions, platform))
        os.replace(tmp, dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return dest


def _iter_tree(root: Path, keep_symlinks: bool) -> Iterator[tuple[str, str]]:
    """Yields (path, kind) for everything under root; kind is 'dir', 'file' or 'link'."""
    for dirpath, dirnames, filenames in os.walk(root):
        descend = []
        for name in sorted(dirnames):
            if is_excluded(name):
                continue
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                if keep_symlinks:
                    yield full, "link"
                continue
            descend.append(name)
            yield full, "dir"
        dirnames[:] = descend

        for name in sorted(filenames):
            if is_excluded(name):
                continue
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                if keep_symlinks:
                    yield full, "link"
                    continue
                if not os.path.exists(full):
                    continue  # broken symlink
            yield full, "file"


def _needs_exec(arcname: str, platform: str = MAC) -> bool:
    name = arcname.rsplit("/", 1)[-1]
    if name.endswith((".dylib", ".so")) or ".so." in name:
        return True
    if platform == LINUX:
        if name.lower().endswith(LINUX_BINARY_EXTENSIONS):
            return True
        # Extension-less files next to the game, e.g. a launcher or crash handler.
        return arcname.count("/") == 1 and "." not in name
    if "/Contents/MacOS/" in arcname:
        return True
    # Extension-less binaries inside frameworks, e.g. Foo.framework/Versions/A/Foo
    return "/Contents/Frameworks/" in arcname and "." not in name


def _unix_mode(full: str, arcname: str, platform: str = MAC) -> int:
    mode = stat.S_IMODE(os.stat(full).st_mode) if os.name != "nt" else 0o644
    if _needs_exec(arcname, platform):
        mode |= 0o755
    return mode


def _timestamp(mtime: float) -> tuple:
    t = time.localtime(mtime)[:6]
    return t if t >= _MIN_DATE else _MIN_DATE


def _add_file(zf: zipfile.ZipFile, full: str, arcname: str, unix_permissions: bool, platform: str = MAC) -> int:
    info = zipfile.ZipInfo.from_file(full, arcname, strict_timestamps=False)
    info.compress_type = zipfile.ZIP_DEFLATED
    if unix_permissions:
        info.create_system = 3  # Unix: tells unzip tools to honour the mode bits
        info.external_attr = (stat.S_IFREG | _unix_mode(full, arcname, platform)) << 16
    with open(full, "rb") as src, zf.open(info, "w") as dst:
        shutil.copyfileobj(src, dst, _COPY_CHUNK)
    return info.file_size


def _add_dir(zf: zipfile.ZipFile, full: str, arcname: str, unix_permissions: bool) -> None:
    info = zipfile.ZipInfo(arcname.rstrip("/") + "/", _timestamp(os.stat(full).st_mtime))
    if unix_permissions:
        info.create_system = 3
    info.external_attr = ((stat.S_IFDIR | 0o755) << 16) | 0x10  # 0x10 = MS-DOS directory flag
    zf.writestr(info, b"")


def _add_symlink(zf: zipfile.ZipFile, full: str, arcname: str) -> None:
    info = zipfile.ZipInfo(arcname, _timestamp(os.lstat(full).st_mtime))
    info.create_system = 3
    info.external_attr = (stat.S_IFLNK | 0o755) << 16
    zf.writestr(info, os.readlink(full))


class _Progress:
    def __init__(self, total: int, log: Callable[[str], None], step: int = 10):
        self.total = max(total, 1)
        self.done = 0
        self.step = step
        self.next = step
        self.log = log

    def add(self, num_bytes: int) -> None:
        self.done += num_bytes
        percent = self.done * 100 // self.total
        if percent >= self.next:
            self.log(f"  %{percent}  ({format_size(self.done)} / {format_size(self.total)})")
            self.next = (percent // self.step + 1) * self.step
