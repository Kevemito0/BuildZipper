"""Command line interface.

    buildzipper upload --version 1.2.0 --windows <folder> --mac <MyGame.app>
    buildzipper auth      # one-time Google login
    buildzipper check     # verifies config, Google and GitHub access
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .config import ConfigError, load_config
from .naming import MAC, WINDOWS, VersionError, format_size, normalize_version, zip_name
from .zipper import ZipError, find_mac_app, find_windows_build, make_zip, windows_exe_name


def step(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def info(msg: str) -> None:
    print(f"    {msg}", flush=True)


def ok(msg: str) -> None:
    print(f"    ✓ {msg}", flush=True)


def fail(msg: str) -> None:
    print(f"    ✗ {msg}", flush=True)


@dataclass
class Artifact:
    platform: str
    path: Path
    drive_link: str | None = None

    @property
    def size(self) -> int:
        return self.path.stat().st_size


# ---- upload ----


def cmd_upload(args: argparse.Namespace, cfg: dict) -> int:
    if not args.windows and not args.mac:
        fail("En az bir build verin: --windows <klasör> ve/veya --mac <Oyun.app>")
        return 2

    version = normalize_version(args.version)
    tag = cfg["github"]["tag_prefix"] + version
    windows_dir = find_windows_build(args.windows) if args.windows else None
    mac_app = find_mac_app(args.mac) if args.mac else None
    name = args.name or cfg["product_name"] or (mac_app.stem if mac_app else windows_exe_name(windows_dir))
    out_dir = Path(args.out_dir) if args.out_dir else cfg["output_dir"]
    notes = args.notes or (Path(args.notes_file).read_text(encoding="utf-8") if args.notes_file else "")

    print(f"Build Zipper {__version__} — {name} {tag}", flush=True)

    step("Zipleniyor")
    artifacts: list[Artifact] = []
    if windows_dir:
        dest = out_dir / zip_name(name, tag, WINDOWS)
        info(f"Windows: {windows_dir}")
        make_zip(windows_dir, dest, root_name=dest.stem, log=info)
        artifacts.append(Artifact(WINDOWS, dest))
        ok(f"{dest.name} ({format_size(artifacts[-1].size)})")
    if mac_app:
        dest = out_dir / zip_name(name, tag, MAC)
        info(f"macOS: {mac_app}")
        make_zip(mac_app, dest, root_name=mac_app.name, unix_permissions=True, log=info)
        artifacts.append(Artifact(MAC, dest))
        ok(f"{dest.name} ({format_size(artifacts[-1].size)})")

    if args.zip_only:
        step("Tamamlandı (sadece zip)")
        info(f"Klasör: {out_dir}")
        return 0

    failures: list[str] = []
    drive_folder = None
    release_url = None

    if cfg["google_drive"]["enabled"] and not args.no_drive:
        step("Google Drive'a yükleniyor")
        try:
            drive_folder = upload_to_drive(cfg, artifacts, tag)
        except Exception as e:  # keep going so GitHub still gets the files
            failures.append("Google Drive")
            fail(_describe(e))
    else:
        step("Google Drive atlandı")

    if cfg["github"]["enabled"] and not args.no_github:
        step("GitHub Releases'a yükleniyor")
        try:
            release_url = upload_to_github(cfg, artifacts, name, tag, notes, args.unity_version or "")
        except Exception as e:
            failures.append("GitHub")
            fail(_describe(e))
    else:
        step("GitHub atlandı")

    step("Özet")
    for a in artifacts:
        info(f"{a.platform:8} {a.path}")
    if drive_folder:
        info(f"Drive klasörü : {drive_folder}")
    if release_url:
        info(f"GitHub release: {release_url}")
    if failures:
        fail("Hata olan yerler: " + ", ".join(failures) + ". Sorunu düzeltip aynı komutu tekrar çalıştırabilirsiniz.")
        return 1
    ok("Hepsi tamam!")
    return 0


def upload_to_drive(cfg: dict, artifacts: list[Artifact], tag: str) -> str:
    from .gdrive import DriveClient, folder_link, load_credentials

    drive = cfg["google_drive"]
    creds = load_credentials(drive["credentials_file"], drive["token_file"], log=info)
    client = DriveClient(creds)
    root_id = client.find_or_create_folder(drive["root_folder"])
    folder_id = client.find_or_create_folder(tag, parent_id=root_id)
    if drive["share_with_link"]:
        client.share_with_link(folder_id)  # files inside inherit the link sharing

    for a in artifacts:
        info(f"{a.path.name} ({format_size(a.size)})")
        uploaded = client.upload_file(a.path, folder_id, log=info)
        a.drive_link = uploaded.get("webViewLink")
        ok(f"{a.platform}: {a.drive_link}")
    return folder_link(folder_id)


def upload_to_github(cfg: dict, artifacts: list[Artifact], name: str, tag: str, notes: str, unity_version: str) -> str:
    from .github_release import GitHubReleases
    from .notes import download_line, merge_body, new_body

    gh_cfg = cfg["github"]
    gh = GitHubReleases(gh_cfg["repo"], gh_cfg["token"], log=info)
    lines = {a.platform: download_line(a.platform, a.path.name, a.size, a.drive_link) for a in artifacts}

    release = gh.find_release(tag)
    if release is None:
        body = new_body(lines, notes=notes, unity_version=unity_version)
        release = gh.create_release(
            tag,
            f"{name} {tag}",
            body,
            draft=bool(gh_cfg["draft"]),
            prerelease=bool(gh_cfg["prerelease"]),
            target=gh_cfg["target"],
        )
        ok(f"Yeni release oluşturuldu: {tag}")
    else:
        info(f"'{tag}' release'i zaten var; dosyalar güncellenecek.")
        if notes.strip():
            info("Not: release notları sadece yeni release'lerde eklenir, mevcut açıklama korunuyor.")
        body = merge_body(release.get("body") or "", lines)
        if body != (release.get("body") or ""):
            release = gh.update_release(release, body=body)

    for a in artifacts:
        info(f"{a.path.name} ({format_size(a.size)})")
        gh.upload_asset(release, a.path)
        ok(f"{a.platform} yüklendi")
    return release.get("html_url", "")


# ---- auth / check ----


def cmd_auth(args: argparse.Namespace, cfg: dict) -> int:
    from .gdrive import DriveClient, load_credentials

    drive = cfg["google_drive"]
    if args.force and drive["token_file"].exists():
        drive["token_file"].unlink()
    creds = load_credentials(drive["credentials_file"], drive["token_file"], log=info)
    ok(f"Google Drive girişi tamam: {DriveClient(creds).user_email()}")
    info(f"Oturum bilgisi kaydedildi: {drive['token_file']}")
    return 0


def cmd_check(args: argparse.Namespace, cfg: dict) -> int:
    problems = 0
    step("Ayar dosyası")
    ok(str(cfg["config_path"]))

    step("Google Drive")
    drive = cfg["google_drive"]
    if not drive["enabled"]:
        info("Kapalı (google_drive.enabled = false)")
    else:
        try:
            from .gdrive import DriveClient, load_credentials

            creds = load_credentials(drive["credentials_file"], drive["token_file"], interactive=False, log=info)
            ok(f"Giriş yapılmış: {DriveClient(creds).user_email()}")
            ok(f"Build'ler şu klasöre gidecek: {drive['root_folder']}/<versiyon>/")
        except Exception as e:
            problems += 1
            fail(_describe(e))

    step("GitHub")
    gh_cfg = cfg["github"]
    if not gh_cfg["enabled"]:
        info("Kapalı (github.enabled = false)")
    else:
        try:
            from .github_release import GitHubReleases

            repo = GitHubReleases(gh_cfg["repo"], gh_cfg["token"], log=info).check_access()
            visibility = "private" if repo.get("private") else "public"
            ok(f"Repoya erişim var: {repo.get('full_name')} ({visibility})")
            ok(f"Release'ler: {repo.get('html_url')}/releases")
        except Exception as e:
            problems += 1
            fail(_describe(e))

    step("Sonuç")
    if problems:
        fail(f"{problems} sorun var, yukarıdaki mesajlara bakın.")
        return 1
    ok("Her şey hazır!")
    return 0


# ---- entry point ----


def _describe(error: Exception) -> str:
    from .gdrive import DriveError
    from .github_release import GitHubError

    if isinstance(error, (DriveError, GitHubError, ConfigError, ZipError)):
        return str(error)
    return f"{type(error).__name__}: {error}"


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", help="ayar dosyası (varsayılan: buildZipper klasöründeki config.json)")

    parser = argparse.ArgumentParser(
        prog="buildzipper",
        description="Unity build'lerini zipler; Google Drive ve GitHub Releases'a yükler.",
    )
    parser.add_argument("--version-info", action="version", version=f"buildzipper {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="KOMUT")

    up = sub.add_parser("upload", parents=[common], help="build'leri zipleyip yükler")
    up.add_argument("--version", required=True, help="oyun versiyonu, örn. 1.2.0 (release adı v1.2.0 olur)")
    up.add_argument("--windows", help="Windows build klasörü (ya da içindeki .exe)")
    up.add_argument("--mac", help="macOS build'i (.app ya da onu içeren klasör)")
    up.add_argument("--name", help="oyun adı (varsayılan: config.json → product_name ya da .exe/.app adı)")
    up.add_argument("--out-dir", help="zip dosyalarının konacağı klasör")
    up.add_argument("--notes", default="", help="release notu")
    up.add_argument("--notes-file", help="release notunu dosyadan oku")
    up.add_argument("--unity-version", default="", help="release açıklamasına yazılacak Unity sürümü")
    up.add_argument("--no-drive", action="store_true", help="Google Drive'a yükleme")
    up.add_argument("--no-github", action="store_true", help="GitHub'a yükleme")
    up.add_argument("--zip-only", action="store_true", help="sadece zip oluştur, hiçbir yere yükleme")
    up.set_defaults(func=cmd_upload)

    auth = sub.add_parser("auth", parents=[common], help="Google hesabına bir kerelik giriş")
    auth.add_argument("--force", action="store_true", help="kayıtlı oturumu silip yeniden giriş yap")
    auth.set_defaults(func=cmd_auth)

    check = sub.add_parser("check", parents=[common], help="ayarları ve erişimleri kontrol et")
    check.set_defaults(func=cmd_check)
    return parser


def _use_utf8_output() -> None:
    # Turkish characters must not crash output on Windows consoles with legacy code pages.
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    _use_utf8_output()
    args = build_parser().parse_args(argv)
    try:
        cfg = load_config(args.config)
        return args.func(args, cfg)
    except (ConfigError, ZipError, VersionError) as e:
        fail(str(e))
        return 2
    except KeyboardInterrupt:
        fail("İptal edildi.")
        return 130
