# Unity guide

Works with **Unity 2021.3 or newer** on Windows, macOS and Linux editors.

## Install

1. Install the buildZipper tool first ([Quick start](../README.md#-quick-start), steps 1–2).
2. In your game project: **Window → Package Manager → + → Add package from disk…** →
   choose `buildZipper/unity/com.kevemito.buildzipper/package.json`.
3. **Tools → Build Zipper → Open Window**. The box under *Folders* should say **Ready**.
   Click **Check Setup**: a terminal opens and shows ✓ for Drive and GitHub.

> **Alternative:** if your copy of buildZipper is on GitHub, use **Add package from git URL…** →
> `https://github.com/Kevemito0/buildZipper.git?path=/unity/com.kevemito.buildzipper`.
> Then choose the downloaded buildZipper folder in the **buildZipper folder** field (saved per computer).

Add `Builds/` to your game's `.gitignore`.

### Building for other operating systems

Install the build modules in **Unity Hub → Installs → your Unity version → ⚙ → Add modules**:
*Windows Build Support (Mono)*, *Mac Build Support (Mono)* and/or *Linux Build Support (Mono)*.

To build for another OS than the one you're on, **Player Settings → Other Settings → Scripting Backend**
must be **Mono** (IL2CPP can't cross-compile).

## The window

| Section | |
|---|---|
| **Version** | Same as *Player Settings → Version*. `+ Patch / + Minor / + Major` bump it (`1.2.3` → `1.2.4` / `1.3.0` / `2.0.0`). |
| **Platforms** | Windows (64-bit), macOS, Linux (64-bit), and *Development Build*. |
| **Upload to** | Google Drive and/or GitHub Releases. |
| **Also upload builds made with File > Build Settings** | When on, every normal build is uploaded too. Build into an **empty folder**: everything next to the .exe goes into the zip. |
| **Build folder** | Where builds go, relative to the project: `Builds/<version>/Windows`, `/macOS`, `/Linux`. |
| **Config file** | Which config in the buildZipper folder to use (e.g. `config-game2.json` for a second game). |
| **buildZipper folder** | Where the tool is on this computer. Detected automatically when installed from disk. |
| **Release notes** | Optional text for the release description. |

| Button | What it does |
|---|---|
| **Build + Upload** | Builds the selected platforms, zips and uploads them. |
| **Build Only** | Builds without uploading. |
| **Upload Existing Build** | Uploads this version's existing builds (no rebuild). |
| **Setup Wizard** | Runs `buildzipper init` (GitHub repo, token, Drive). |
| **Google Sign-in** | One-time Google sign-in. |
| **Check Setup** | Tests Drive and GitHub access. |
| **Open Build Folder** | Opens `Builds/<version>/`. |

The same actions are in the **Tools → Build Zipper** menu.

If one platform fails to build, the window offers to upload the ones that worked. Fix the error and
use **Upload Existing Build** later: the missing platform is added to the same release.

## What gets zipped

The whole platform folder, except Unity's `*_BurstDebugInformation_DoNotShip` and
`*_BackUpThisFolder_ButDontShipItWithYourGame` folders. macOS and Linux zips keep executable
permissions so the game starts after unzipping.

Settings are saved in `ProjectSettings/BuildZipperSettings.json` (safe to commit: it contains no secrets).
