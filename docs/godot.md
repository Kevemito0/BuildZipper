# Godot guide

Works with **Godot 4.2 or newer** (tested with 4.3) on Windows, macOS and Linux.

## Install

1. Install the buildZipper tool first ([Quick start](../README.md#-quick-start), steps 1–2).
2. Copy the folder `buildZipper/godot/addons/buildzipper` into your project, so you have
   `res://addons/buildzipper/plugin.cfg`.
3. **Project → Project Settings → Plugins** → enable **buildZipper**. A **buildZipper** dock appears
   (top-right, next to *Scene* / *Import*).
4. Click **Browse…** and choose the folder where you downloaded buildZipper. This is saved in your
   Editor Settings, per computer. (You can also set the `BUILDZIPPER_HOME` environment variable.)
5. Click **Check Setup**: a terminal opens and shows ✓ for Drive and GitHub.

## Export presets and templates

buildZipper uses your normal Godot export presets:

1. **Editor → Manage Export Templates → Download and Install** (once per Godot version).
2. **Project → Export → Add…** → *Windows Desktop*, *macOS* and/or *Linux*. The default settings are fine.
   - **macOS on Windows/Linux:** leave *Codesign* on **Built-in (ad-hoc only)**. Players will need to
     right-click → *Open* the first time (see [Troubleshooting](troubleshooting.md)).

The dock shows which preset each platform uses, e.g. `Windows  (preset: Windows Desktop)`.
Platforms without a preset are greyed out. If you have several presets for one platform, the first is used
(from the command line you can pick one with `--windows-preset "My Preset"`).

## The dock

| Section | |
|---|---|
| **Version** | Same as *Project Settings → Application → Config → Version*. `+ Patch / + Minor / + Major` bump it. |
| **Platforms** | Windows, macOS, Linux, and *Debug export* (debug template instead of release). |
| **Upload to** | Google Drive and/or GitHub Releases. |
| **buildZipper folder** | Where the tool is on this computer. |
| **Config file** | Which config in the buildZipper folder to use (e.g. `config-game2.json`). |
| **Release notes** | Optional text for the release description. |

| Button | What it does |
|---|---|
| **Export + Upload** | Saves the project, exports the selected platforms, zips and uploads them. Also in **Project → Tools**. |
| **Export only** | Exports without uploading. |
| **Upload existing** | Uploads this version's existing exports (no new export). |
| **Setup wizard** | Runs `buildzipper init` (GitHub repo, token, Drive). |
| **Google sign-in** | One-time Google sign-in. |
| **Check setup** | Tests Drive and GitHub access. |
| **Open builds** | Opens `builds/<version>/`. |

Dock settings are stored in `project.godot` under `buildzipper/…` (no secrets in there).

## How the export works

The dock opens a terminal that runs:

```
buildzipper godot --project <your project> --godot <this Godot editor> --version 1.2.0 --windows --mac --linux
```

which runs `godot --headless --export-release "<preset>" <file>` for each platform, so the editor stays
responsive. Exports go to:

```
<project>/builds/
├─ .gdignore              (so Godot doesn't import the exported files)
└─ 1.2.0/
   ├─ Windows/My_Game.exe (+ .pck)
   ├─ macOS/My_Game.zip   (Godot's macOS export, already contains My_Game.app)
   ├─ Linux/My_Game.x86_64 (+ .pck)
   ├─ My_Game_v1.2.0_Windows.zip   ← uploaded
   ├─ My_Game_v1.2.0_macOS.zip     ← uploaded
   └─ My_Game_v1.2.0_Linux.zip     ← uploaded
```

Add `builds/` to your game's `.gitignore`.

If one platform fails to export, the others are still uploaded; fix the problem and use
**Upload existing** or **Export + Upload** again — the release is updated, not duplicated.

## Without the editor (CI or scripts)

```bash
./buildzipper.sh godot --project ~/Projects/MyGame --godot /path/to/godot
```

See [docs/cli.md](cli.md#godot) for all options.
