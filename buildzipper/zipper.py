"""Creates zip archives from Unity build output.

macOS builds need care: the game binary inside MyGame.app/Contents/MacOS must keep its
executable bit, otherwise the app won't start after unzipping. Windows file systems have no
such bit, so for macOS archives the Unix permissions are written into the zip explicitly
(this also fixes macOS builds made on a Windows PC). Symlinks inside .app bundles are kept.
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

from .naming import format_size

# Folders Unity puts next to the build that must not be shipped.
EXCLUDE_PATTERNS = (
    "*_BurstDebugInformation_DoNotShip",
    "*_BackUpThisFolder_ButDontShipItWithYourGame",
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
)
CRASH_HANDLERS = {"unitycrashhandler64.exe", "unitycrashhandler32.exe"}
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
        raise ZipError(f"Windows build klasörü bulunamadı: {path}")
    exes = [p for p in path.glob("*.exe") if p.name.lower() not in CRASH_HANDLERS]
    if not exes:
        raise ZipError(
            f"'{path}' içinde oyunun .exe dosyası yok. Windows build klasörünü verdiğinizden emin olun."
        )
    return path


def windows_exe_name(folder: Path) -> str:
    exes = sorted(p for p in folder.glob("*.exe") if p.name.lower() not in CRASH_HANDLERS)
    return exes[0].stem if exes else folder.name


def find_mac_app(path: str | Path) -> Path:
    """Returns the .app bundle for a .app path or a folder that contains exactly one .app."""
    path = Path(path)
    if path.suffix.lower() == ".app" and path.is_dir():
        return path
    if path.is_dir():
        apps = sorted(p for p in path.iterdir() if p.suffix.lower() == ".app" and p.is_dir())
        if len(apps) == 1:
            return apps[0]
        if len(apps) > 1:
            names = ", ".join(p.name for p in apps)
            raise ZipError(f"'{path}' içinde birden fazla .app var ({names}). .app yolunu doğrudan verin.")
    raise ZipError(f"macOS build (.app) bulunamadı: {path}")


def make_zip(
    source: str | Path,
    dest: str | Path,
    *,
    root_name: str,
    unix_permissions: bool = False,
    log: Callable[[str], None] = print,
) -> Path:
    """Zips the contents of `source` into `dest`, under a top-level folder named `root_name`.

    unix_permissions=True writes Unix file modes (needed for macOS builds) and keeps symlinks.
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
                    progress.add(_add_file(zf, full, arcname, unix_permissions))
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


def _needs_exec(arcname: str) -> bool:
    if "/Contents/MacOS/" in arcname:
        return True
    name = arcname.rsplit("/", 1)[-1]
    if name.endswith((".dylib", ".so")):
        return True
    # Extension-less binaries inside frameworks, e.g. Foo.framework/Versions/A/Foo
    return "/Contents/Frameworks/" in arcname and "." not in name


def _unix_mode(full: str, arcname: str) -> int:
    mode = stat.S_IMODE(os.stat(full).st_mode) if os.name != "nt" else 0o644
    if _needs_exec(arcname):
        mode |= 0o755
    return mode


def _timestamp(mtime: float) -> tuple:
    t = time.localtime(mtime)[:6]
    return t if t >= _MIN_DATE else _MIN_DATE


def _add_file(zf: zipfile.ZipFile, full: str, arcname: str, unix_permissions: bool) -> int:
    info = zipfile.ZipInfo.from_file(full, arcname, strict_timestamps=False)
    info.compress_type = zipfile.ZIP_DEFLATED
    if unix_permissions:
        info.create_system = 3  # Unix: tells unzip tools to honour the mode bits
        info.external_attr = (stat.S_IFREG | _unix_mode(full, arcname)) << 16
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
