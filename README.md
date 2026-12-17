<div align="center">

# 📦 buildZipper

**One click in Unity or Godot → your game is built, zipped and published as a versioned release.**

Builds Windows, macOS and Linux versions of your game, zips them correctly, and uploads them to
**GitHub Releases** and **Google Drive**, with download links and checksums written into the release.

[![Tests](https://github.com/Kevemito0/buildZipper/actions/workflows/tests.yml/badge.svg)](https://github.com/Kevemito0/buildZipper/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![Unity 2021.3+](https://img.shields.io/badge/Unity-2021.3%2B-000000?logo=unity)
![Godot 4.2+](https://img.shields.io/badge/Godot-4.2%2B-478CBF?logo=godotengine&logoColor=white)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Quick start](#-quick-start) · [Unity](docs/unity.md) · [Godot](docs/godot.md) · [Command line](docs/cli.md) · [Security](SECURITY.md) · [Troubleshooting](docs/troubleshooting.md)

</div>

---

## Why?

Sending a new build to playtesters usually means: build for each platform, find the right
folder, zip it (and on macOS, fix the permissions that zipping on Windows breaks), upload it
somewhere, copy the links, write a changelog… every single time.

buildZipper turns all of that into **one button** inside the editor:

| | |
|---|---|
| 🎮 **Unity and Godot** | Editor windows for Unity 2021.3+ and Godot 4.2+, plus a command line tool for anything else. |
| 🖥️ **Windows, macOS, Linux** | Builds every platform from one computer (Windows → Mac works too). |
| 🏷️ **Versioned releases** | Version `1.2.0` becomes the GitHub release `v1.2.0`, with `+ Patch / + Minor / + Major` buttons. |
| ☁️ **GitHub Releases + Google Drive** | Use one or both. Download links, sizes and SHA-256 checksums are written into the release. |
| 🔁 **Safe to re-run** | Uploading the same version again replaces the files instead of duplicating them. Builds from different computers end up in the same release. |
| 🍏 **macOS-correct zips** | Executable bits and symlinks are kept, so `.app` bundles zipped on Windows still open on a Mac. |
| 🔒 **Secure by default** | Tokens stay out of config files and logs, secret files are private, Drive access is limited to files the tool made. [More](#-security) |

## How it works

```mermaid
flowchart LR
    A["Unity window / Godot dock<br/>(click 'Build + Upload')"] --> B["Build or export<br/>Windows · macOS · Linux"]
    B --> C["Zip each platform<br/>MyGame_v1.2.0_Windows.zip …"]
    C --> D["GitHub Releases<br/>release v1.2.0"]
    C --> E["Google Drive<br/>Game Builds/v1.2.0/"]
```

The editor plugins do the building; a small Python tool (this repository) does the zipping and
uploading in a terminal window, so you can watch the progress and keep working in the editor.

**The result** on your repository's Releases page:

> ### My Game v1.2.0
> #### Downloads
> - **Windows** — `My_Game_v1.2.0_Windows.zip` (182.4 MB) · [Google Drive](#) · SHA-256 `9f2c…`
> - **macOS** — `My_Game_v1.2.0_macOS.zip` (190.1 MB) · [Google Drive](#) · SHA-256 `41ab…`
> - **Linux** — `My_Game_v1.2.0_Linux.zip` (176.8 MB) · [Google Drive](#) · SHA-256 `c07e…`
> #### Notes
> New level, fixed the jump bug.

## 🚀 Quick start

**You need:** [Python 3.10+](https://www.python.org/downloads/) (on Windows tick *"Add python.exe to PATH"*),
and Unity 2021.3+ or Godot 4.2+.

### 1. Download and install the tool (once per computer)

Download this repository to a permanent folder (**Code → Download ZIP**, or `git clone`), e.g.
`C:\Tools\buildZipper` or `~/Tools/buildZipper`, then:

- **Windows:** double-click **`setup.bat`**
- **macOS / Linux:** open a terminal in the folder and run `bash setup.sh`

### 2. Answer the setup wizard

At the end of the setup a short wizard asks:

1. **Upload to GitHub Releases?** → the repository for the releases (`your-name/your-game`) and a
   GitHub token. Creating the token takes a minute: **[docs/github.md](docs/github.md)**.
2. **Upload to Google Drive?** → a folder name, and whether to share builds by link.
   Drive needs a free one-time Google setup: **[docs/google-drive.md](docs/google-drive.md)**.

You can run the wizard again anytime with `buildzipper init` (or the **Setup Wizard** button in the editor).

### 3. Add the plugin to your game

| Unity | Godot |
|---|---|
| **Window → Package Manager → + → Add package from disk…** → choose `unity/com.kevemito.buildzipper/package.json`. Then **Tools → Build Zipper → Open Window**. | Copy `godot/addons/buildzipper` into your project's `addons/` folder → **Project → Project Settings → Plugins** → enable **buildZipper**. The dock appears on the right. |
| [Full Unity guide →](docs/unity.md) | [Full Godot guide →](docs/godot.md) |

Point the plugin at the buildZipper folder if it asks, click **Check Setup**, and you should see ✓ marks.

### 4. Ship it

Set the version, tick the platforms, optionally write release notes, and click **Build + Upload**
(Unity) or **Export + Upload** (Godot). A terminal window shows the progress and prints the
release and Drive links when it's done.

> **No Unity or Godot?** The tool works on its own too:
> `buildzipper upload --version 1.2.0 --windows path/to/WindowsBuild --mac path/to/MyGame.app` → [docs/cli.md](docs/cli.md)

## 🔒 Security

buildZipper handles credentials for your GitHub and Google accounts, so it is careful with them:

- **Tokens stay out of `config.json`.** The wizard saves the GitHub token to `secrets/github_token.txt`
  (or use the `BUILDZIPPER_GITHUB_TOKEN` environment variable). `config*.json` and `secrets/` are git-ignored.
- **Private secret files.** On macOS/Linux token files are created readable only by you (`600`).
- **Tokens never appear in output.** Anything that looks like a GitHub or Google token is masked in logs and errors.
- **Minimal access.** Google Drive uses the `drive.file` scope: the tool only sees files it created itself.
  A fine-grained GitHub token limited to one repository with *Contents: read & write* is all it needs.
- **Private by default.** Drive link sharing is **off** unless you turn it on.
- **Build checks.** Warns if a build folder contains files that look like keys or credentials (`.env`, `*.pem`, `credentials.json`…)
  and publishes a SHA-256 checksum for every download.

Details and how to report a vulnerability: **[SECURITY.md](SECURITY.md)**.

## Documentation

| Guide | |
|---|---|
| [Unity guide](docs/unity.md) | Install, window reference, auto-upload of normal builds |
| [Godot guide](docs/godot.md) | Install, export presets, dock reference, export templates |
| [GitHub token](docs/github.md) | Create a fine-grained token for releases |
| [Google Drive](docs/google-drive.md) | One-time Google Cloud setup |
| [Command line & config](docs/cli.md) | All commands, options and `config.json` fields |
| [Troubleshooting](docs/troubleshooting.md) | macOS "app is damaged", 403/404 errors, export templates… |

## Project structure

```
buildZipper/
├─ buildzipper/                      Python tool (zips and uploads)
│  ├─ cli.py                         commands: init / upload / godot / auth / check
│  ├─ zipper.py                      zipping (macOS/Linux permissions, skips Unity "DoNotShip" folders)
│  ├─ godot.py                       Godot project/preset reading and headless export
│  ├─ github_release.py              GitHub Releases API
│  ├─ gdrive.py                      Google Drive API
│  ├─ security.py                    token masking, private files, secret scan, checksums
│  └─ notes.py                       release description
├─ unity/com.kevemito.buildzipper/   Unity editor package  (Tools ▸ Build Zipper)
├─ godot/addons/buildzipper/         Godot 4 editor plugin (buildZipper dock)
├─ tests/                            pytest suite (fake GitHub / Drive / Godot back ends)
├─ docs/                             guides
├─ setup.bat / setup.sh              one-time setup
└─ buildzipper.bat / buildzipper.sh  command line launcher
```

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

The tests run the whole upload flow against fake GitHub, Google Drive and Godot back ends, so no
accounts are needed. CI runs them on Windows, macOS and Linux.

## License

[MIT](LICENSE) — free to use in personal and commercial projects.
