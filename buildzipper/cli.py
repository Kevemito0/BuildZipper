"""Command line interface.

    buildzipper init                                   # guided setup (GitHub repo, token, Google Drive)
    buildzipper upload --version 1.2.0 --windows <folder> --mac <MyGame.app> --linux <folder>
    buildzipper godot --project <folder>               # export a Godot project, then upload
    buildzipper auth                                   # one-time Google sign-in
    buildzipper check                                  # verifies config, Google and GitHub access
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import __version__
from .config import ConfigError, DEFAULTS, default_config_path, is_valid_repo, load_config, normalize_repo
from .naming import LINUX, MAC, PLATFORMS, WINDOWS, VersionError, format_size, normalize_version, zip_name
from .security import redact, sha256_file, write_secret
from .zipper import (
    ZipError,
    copy_zip,
    find_linux_build,
    find_mac_build,
    find_windows_build,
    linux_binary_name,
    make_zip,
    warn_sensitive_files,
    windows_exe_name,
)


def step(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def info(msg: str) -> None:
    print(redact(f"    {msg}"), flush=True)


def ok(msg: str) -> None:
    print(redact(f"    ✓ {msg}"), flush=True)


def warn(msg: str) -> None:
    print(redact(f"    ! {msg}"), flush=True)


def fail(msg: str) -> None:
    print(redact(f"    ✗ {msg}"), flush=True)


@dataclass
class Artifact:
    platform: str
    path: Path
    drive_link: str | None = None
    sha256: str = ""

    @property
    def size(self) -> int:
        return self.path.stat().st_size


@dataclass
class PublishOptions:
    name: str
    version: str
    out_dir: Path
    notes: str = ""
    engine: str = ""
    zip_only: bool = False
    drive: bool = True
    github: bool = True


# ---- upload ----


def cmd_upload(args: argparse.Namespace, cfg: dict) -> int:
    sources: dict[str, Path] = {}
    if args.windows:
        sources[WINDOWS] = find_windows_build(args.windows)
    if args.mac:
        sources[MAC] = find_mac_build(args.mac)
    if args.linux:
        sources[LINUX] = find_linux_build(args.linux)
    if not sources:
        fail("Give at least one build: --windows <folder>, --mac <MyGame.app> and/or --linux <folder>")
        return 2

    engine = args.engine or (f"Unity {args.unity_version}" if args.unity_version else "")
    options = PublishOptions(
        name=args.name or cfg["product_name"] or _guess_name(sources),
        version=normalize_version(args.version),
        out_dir=Path(args.out_dir) if args.out_dir else cfg["output_dir"],
        notes=_read_notes(args),
        engine=engine,
        zip_only=args.zip_only,
        drive=not args.no_drive,
        github=not args.no_github,
    )
    return publish(cfg, sources, options)


def _guess_name(sources: dict[str, Path]) -> str:
    if MAC in sources and sources[MAC].suffix.lower() == ".app":
        return sources[MAC].stem
    if WINDOWS in sources:
        return windows_exe_name(sources[WINDOWS])
    if LINUX in sources:
        return linux_binary_name(sources[LINUX])
    return sources[MAC].stem


def _read_notes(args: argparse.Namespace) -> str:
    if args.notes:
        return args.notes
    if args.notes_file:
        return Path(args.notes_file).read_text(encoding="utf-8-sig")
    return ""


def publish(cfg: dict, sources: dict[str, Path], opt: PublishOptions, *, failures: list[str] | None = None) -> int:
    """Zips the builds and uploads them to Google Drive and GitHub Releases."""
    tag = cfg["github"]["tag_prefix"] + opt.version
    failures = list(failures or [])
    print(f"buildZipper {__version__} — {opt.name} {tag}", flush=True)

    step("Zipping")
    artifacts: list[Artifact] = []
    for platform in PLATFORMS:
        source = sources.get(platform)
        if source is None:
            continue
        dest = opt.out_dir / zip_name(opt.name, tag, platform)
        info(f"{platform}: {source}")
        warn_sensitive_files(source, warn)
        if platform == MAC and source.suffix.lower() == ".zip":
            copy_zip(source, dest)  # Godot already zipped the .app with the right permissions
        elif platform == WINDOWS:
            make_zip(source, dest, root_name=dest.stem, log=info)
        else:
            root = source.name if platform == MAC else dest.stem
            make_zip(source, dest, root_name=root, unix_permissions=True, platform=platform, log=info)
        artifact = Artifact(platform, dest, sha256=sha256_file(dest))
        artifacts.append(artifact)
        ok(f"{dest.name} ({format_size(artifact.size)})")

    if opt.zip_only:
        step("Done (zip only)")
        info(f"Folder: {opt.out_dir}")
        return 1 if failures else 0

    drive_folder = None
    release_url = None

    if cfg["google_drive"]["enabled"] and opt.drive:
        step("Uploading to Google Drive")
        try:
            drive_folder = upload_to_drive(cfg, artifacts, tag)
        except Exception as e:  # keep going so GitHub still gets the files
            failures.append("Google Drive")
            fail(_describe(e))
    else:
        step("Google Drive skipped")

    if cfg["github"]["enabled"] and opt.github:
        step("Uploading to GitHub Releases")
        try:
            release_url = upload_to_github(cfg, artifacts, opt.name, tag, opt.notes, opt.engine)
        except Exception as e:
            failures.append("GitHub")
            fail(_describe(e))
    else:
        step("GitHub skipped")

    step("Summary")
    for a in artifacts:
        info(f"{a.platform:8} {a.path}")
    if drive_folder:
        info(f"Drive folder  : {drive_folder}")
    if release_url:
        info(f"GitHub release: {release_url}")
    if failures:
        fail("Something went wrong with: " + ", ".join(failures) + ". Fix it and run the same command again; "
             "files that were already uploaded are replaced, not duplicated.")
        return 1
    ok("All done!")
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
        info("Link sharing is on: anyone with the link can download these files.")

    for a in artifacts:
        info(f"{a.path.name} ({format_size(a.size)})")
        uploaded = client.upload_file(a.path, folder_id, log=info)
        a.drive_link = uploaded.get("webViewLink")
        ok(f"{a.platform}: {a.drive_link}")
    return folder_link(folder_id)


def upload_to_github(cfg: dict, artifacts: list[Artifact], name: str, tag: str, notes: str, engine: str) -> str:
    from .github_release import GitHubReleases
    from .notes import download_line, merge_body, new_body

    gh_cfg = cfg["github"]
    gh = GitHubReleases(gh_cfg["repo"], gh_cfg["token"], log=info)
    lines = {
        a.platform: download_line(a.platform, a.path.name, a.size, a.drive_link, a.sha256 or None) for a in artifacts
    }

    release = gh.find_release(tag)
    if release is None:
        body = new_body(lines, notes=notes, engine=engine)
        release = gh.create_release(
            tag,
            f"{name} {tag}",
            body,
            draft=bool(gh_cfg["draft"]),
            prerelease=bool(gh_cfg["prerelease"]),
            target=gh_cfg["target"],
        )
        ok(f"Created a new release: {tag}")
    else:
        info(f"Release '{tag}' already exists; its files will be updated.")
        if notes.strip():
            info("Note: release notes are only added to new releases; the existing description is kept.")
        body = merge_body(release.get("body") or "", lines)
        if body != (release.get("body") or ""):
            release = gh.update_release(release, body=body)

    for a in artifacts:
        info(f"{a.path.name} ({format_size(a.size)})")
        gh.upload_asset(release, a.path)
        ok(f"{a.platform} uploaded")
    return release.get("html_url", "")


# ---- godot ----


def cmd_godot(args: argparse.Namespace, cfg: dict) -> int:
    from . import godot

    project = godot.load_project(args.project)
    if not args.version and not project.version:
        raise VersionError("Set the game version (Project Settings > Application > Config > Version) or pass --version.")
    version = normalize_version(args.version or project.version)
    wanted = [p for p, flag in ((WINDOWS, args.windows), (MAC, args.mac), (LINUX, args.linux)) if flag]
    preset_names = {WINDOWS: args.windows_preset, MAC: args.mac_preset, LINUX: args.linux_preset}
    out_root = Path(args.out_dir).expanduser() if args.out_dir else project.path / "builds"
    if not out_root.is_absolute():
        out_root = project.path / out_root
    version_dir = out_root / version

    print(f"buildZipper {__version__} — Godot project '{project.name}' {version}", flush=True)

    # Which platforms: the ones asked for, or every platform that has an export preset.
    presets: dict[str, godot.Preset] = {}
    for platform in wanted or PLATFORMS:
        preset = project.preset_for(platform, preset_names[platform] or "")
        if preset is not None:
            presets[platform] = preset
        elif wanted:
            name = preset_names[platform] or " / ".join(godot.GODOT_PLATFORMS[platform])
            fail(f"{platform}: no export preset '{name}'. Add one in Godot: Project > Export > Add...")
            return 2
    if not presets:
        fail("No Windows, macOS or Linux export presets found. Add them in Godot: Project > Export > Add...")
        return 2

    sources: dict[str, Path] = {}
    failures: list[str] = []
    if args.skip_export:
        step("Using existing exports")
        for platform, preset in presets.items():
            path = version_dir / platform / godot.export_file_name(project, platform, preset)
            if path.exists():
                sources[platform] = path if platform == MAC else path.parent
                ok(f"{platform}: {path}")
            else:
                warn(f"{platform}: not exported yet ({path}), skipping")
    else:
        godot_exe = godot.find_godot(args.godot or cfg["godot"].get("executable", ""))
        engine_version = godot.godot_version(godot_exe)
        args.engine = args.engine or (f"Godot {engine_version}" if engine_version else "Godot")
        godot.prepare_output_root(out_root, project.path)
        for platform, preset in presets.items():
            step(f"Exporting {platform} (preset '{preset.name}'{', debug' if args.debug else ''})")
            folder = version_dir / platform
            output = folder / godot.export_file_name(project, platform, preset)
            try:
                godot.clean_platform_folder(folder, out_root)
                godot.export(godot_exe, project, preset, output, debug=args.debug, log=info)
            except godot.GodotError as e:
                failures.append(f"{platform} export")
                fail(str(e))
                continue
            sources[platform] = output if platform == MAC else folder
            ok(f"{platform} exported: {output}")

    if not sources:
        fail("Nothing to upload.")
        return 1
    if args.export_only:
        step("Done (export only)")
        info(f"Folder: {version_dir}")
        if failures:
            fail("Failed: " + ", ".join(failures))
            return 1
        return 0

    options = PublishOptions(
        name=args.name or cfg["product_name"] or project.name,
        version=version,
        out_dir=version_dir,
        notes=_read_notes(args),
        engine=args.engine or "Godot",
        zip_only=args.zip_only,
        drive=not args.no_drive,
        github=not args.no_github,
    )
    return publish(cfg, sources, options, failures=failures)


# ---- init (guided setup) ----


def cmd_init(args: argparse.Namespace, cfg: dict | None, *, ask: Callable[[str], str] = input,
             ask_secret: Callable[[str], str] = getpass.getpass) -> int:
    path = Path(args.config).expanduser().resolve() if args.config else default_config_path()
    data: dict = json.loads(json.dumps(DEFAULTS))  # deep copy
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(existing, dict):
                for key, value in existing.items():
                    if isinstance(value, dict) and isinstance(data.get(key), dict):
                        data[key].update(value)
                    else:
                        data[key] = value
        except json.JSONDecodeError:
            warn(f"{path.name} could not be read; it will be rewritten.")
    base = path.parent

    def yes(question: str, default: bool) -> bool:
        hint = "Y/n" if default else "y/N"
        while True:
            answer = ask(f"{question} [{hint}]: ").strip().lower()
            if not answer:
                return default
            if answer in ("y", "yes", "n", "no"):
                return answer.startswith("y")

    print(f"buildZipper setup — writing {path}\n(press Enter to keep the value in [brackets])", flush=True)

    step("GitHub Releases")
    gh = data["github"]
    gh["enabled"] = yes("Upload builds to GitHub Releases?", bool(gh.get("enabled", True)))
    if gh["enabled"]:
        current = normalize_repo(gh.get("repo", ""))
        current = current if is_valid_repo(current) else ""
        while True:
            repo = normalize_repo(ask(f"Repository for the releases (owner/repo){f' [{current}]' if current else ''}: ") or current)
            if is_valid_repo(repo):
                gh["repo"] = repo
                break
            fail("Write it as owner/repo, for example: your-name/your-game")
        token_file = Path(gh.get("token_file") or DEFAULTS["github"]["token_file"])
        token_path = token_file if token_file.is_absolute() else base / token_file
        have_token = token_path.is_file() and token_path.read_text(encoding="utf-8-sig").strip()
        prompt = "GitHub token (input is hidden; Enter keeps the saved one): " if have_token else \
            "GitHub token, starts with github_pat_ (input is hidden; see docs/github.md): "
        token = ask_secret(prompt).strip()
        if token:
            write_secret(token_path, token + "\n")
            ok(f"Token saved to {token_path} (only you can read it)")
        if gh.get("token"):
            if token or have_token:
                gh["token"] = ""  # the token file is used from now on; keep the secret out of config.json
                ok("Removed the token from config.json; it's in the token file now.")
            else:
                warn("Your token is stored inside config.json. Run init again and paste it to move it to a private file.")
        gh["token_file"] = str(token_file).replace("\\", "/")

    step("Google Drive")
    drive = data["google_drive"]
    drive["enabled"] = yes("Upload builds to Google Drive?", bool(drive.get("enabled", True)))
    if drive["enabled"]:
        drive["root_folder"] = ask(f"Drive folder name [{drive['root_folder']}]: ").strip() or drive["root_folder"]
        drive["share_with_link"] = yes(
            "Make uploads downloadable by anyone who has the link? (handy for testers)", bool(drive.get("share_with_link"))
        )
        creds = Path(drive.get("credentials_file") or DEFAULTS["google_drive"]["credentials_file"])
        creds = creds if creds.is_absolute() else base / creds
        if creds.is_file():
            ok(f"Google OAuth client found: {creds}")
        else:
            warn(f"Google OAuth client not found yet: {creds}")
            info("Create it with docs/google-drive.md, then run: buildzipper auth")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    step("Saved")
    ok(str(path))
    info("Next: 'buildzipper auth' (Google sign-in, once) and 'buildzipper check'.")
    return 0


# ---- auth / check ----


def cmd_auth(args: argparse.Namespace, cfg: dict) -> int:
    from .gdrive import DriveClient, load_credentials

    drive = cfg["google_drive"]
    if args.force and drive["token_file"].exists():
        drive["token_file"].unlink()
    creds = load_credentials(drive["credentials_file"], drive["token_file"], log=info)
    ok(f"Signed in to Google Drive as {DriveClient(creds).user_email()}")
    info(f"Session saved to {drive['token_file']} (private to your user account)")
    return 0


def cmd_check(args: argparse.Namespace, cfg: dict) -> int:
    problems = 0
    step("Config file")
    ok(str(cfg["config_path"]))

    step("Google Drive")
    drive = cfg["google_drive"]
    if not drive["enabled"]:
        info("Off (google_drive.enabled = false)")
    else:
        try:
            from .gdrive import DriveClient, load_credentials

            creds = load_credentials(drive["credentials_file"], drive["token_file"], interactive=False, log=info)
            ok(f"Signed in as {DriveClient(creds).user_email()}")
            ok(f"Builds will go to: {drive['root_folder']}/<version>/")
            if drive["share_with_link"]:
                info("Link sharing is on: anyone with a link can download the builds.")
            else:
                info("Link sharing is off: only you can open the uploaded files.")
        except Exception as e:
            problems += 1
            fail(_describe(e))

    step("GitHub")
    gh_cfg = cfg["github"]
    if not gh_cfg["enabled"]:
        info("Off (github.enabled = false)")
    else:
        try:
            from .github_release import GitHubReleases

            repo = GitHubReleases(gh_cfg["repo"], gh_cfg["token"], log=info).check_access()
            visibility = "private" if repo.get("private") else "public"
            ok(f"Token found in {gh_cfg['token_source']}")
            ok(f"Repository access: {repo.get('full_name')} ({visibility})")
            ok(f"Releases: {repo.get('html_url')}/releases")
            if gh_cfg["token_source"].startswith("config.json"):
                warn("The token is stored inside config.json. Safer: run 'buildzipper init' to move it to a private file.")
        except Exception as e:
            problems += 1
            fail(_describe(e))

    step("Result")
    if problems:
        fail(f"{problems} problem(s) found, see the messages above.")
        return 1
    ok("Everything is ready!")
    return 0


# ---- entry point ----


def _describe(error: Exception) -> str:
    from .gdrive import DriveError
    from .github_release import GitHubError

    if isinstance(error, (DriveError, GitHubError, ConfigError, ZipError)):
        return redact(str(error))
    return redact(f"{type(error).__name__}: {error}")


def _add_upload_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--name", help="game name for zip files and the release title (default: product name)")
    parser.add_argument("--notes", default="", help="release notes text")
    parser.add_argument("--notes-file", help="read the release notes from a text file")
    parser.add_argument("--engine", default="", help="engine and version shown under the release, e.g. 'Unity 2022.3.1f1'")
    parser.add_argument("--unity-version", default="", help=argparse.SUPPRESS)  # kept for older Unity packages
    parser.add_argument("--no-drive", action="store_true", help="don't upload to Google Drive")
    parser.add_argument("--no-github", action="store_true", help="don't upload to GitHub Releases")
    parser.add_argument("--zip-only", action="store_true", help="only create the zip files, upload nothing")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", help="config file (default: config.json in the buildZipper folder)")

    parser = argparse.ArgumentParser(
        prog="buildzipper",
        description="Zips Unity and Godot builds and uploads them to Google Drive and GitHub Releases.",
    )
    parser.add_argument("--version-info", action="version", version=f"buildzipper {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    init = sub.add_parser("init", parents=[common], help="guided setup: GitHub repo, token and Google Drive")
    init.set_defaults(func=cmd_init, needs_config=False)

    up = sub.add_parser("upload", parents=[common], help="zip existing builds and upload them")
    up.add_argument("--version", required=True, help="game version, e.g. 1.2.0 (the release becomes v1.2.0)")
    up.add_argument("--windows", help="Windows build folder (or the .exe in it)")
    up.add_argument("--mac", help="macOS build: MyGame.app, a .zip containing it, or a folder with one of them")
    up.add_argument("--linux", help="Linux build folder (or the game binary in it)")
    up.add_argument("--out-dir", help="folder for the zip files")
    _add_upload_options(up)
    up.set_defaults(func=cmd_upload)

    gd = sub.add_parser("godot", parents=[common], help="export a Godot 4 project, then zip and upload it")
    gd.add_argument("--project", help="Godot project folder (default: current folder)")
    gd.add_argument("--version", help="game version (default: Project Settings > Application > Config > Version)")
    gd.add_argument("--windows", action="store_true", help="export Windows")
    gd.add_argument("--mac", action="store_true", help="export macOS")
    gd.add_argument("--linux", action="store_true", help="export Linux")
    gd.add_argument("--windows-preset", default="", help="export preset name for Windows (default: auto-detect)")
    gd.add_argument("--mac-preset", default="", help="export preset name for macOS (default: auto-detect)")
    gd.add_argument("--linux-preset", default="", help="export preset name for Linux (default: auto-detect)")
    gd.add_argument("--godot", default="", help="path to the Godot executable (default: GODOT env var or PATH)")
    gd.add_argument("--debug", action="store_true", help="debug export instead of release")
    gd.add_argument("--out-dir", help="builds folder (default: <project>/builds)")
    gd.add_argument("--export-only", action="store_true", help="export but don't zip or upload")
    gd.add_argument("--skip-export", action="store_true", help="upload the existing exports for this version")
    _add_upload_options(gd)
    gd.set_defaults(func=cmd_godot)

    auth = sub.add_parser("auth", parents=[common], help="one-time Google sign-in")
    auth.add_argument("--force", action="store_true", help="forget the saved session and sign in again")
    auth.set_defaults(func=cmd_auth)

    check = sub.add_parser("check", parents=[common], help="check the config and access to Drive and GitHub")
    check.set_defaults(func=cmd_check)
    return parser


def _use_utf8_output() -> None:
    # Non-ASCII game names must not crash output on Windows consoles with legacy code pages.
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    from .godot import GodotError

    _use_utf8_output()
    args = build_parser().parse_args(argv)
    try:
        if getattr(args, "needs_config", True):
            cfg = load_config(args.config)
        else:
            cfg = None
        return args.func(args, cfg)
    except (ConfigError, ZipError, VersionError, GodotError) as e:
        fail(str(e))
        return 2
    except (KeyboardInterrupt, EOFError):
        print()
        fail("Cancelled.")
        return 130
