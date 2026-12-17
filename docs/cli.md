# Command line and config reference

Run commands with the launcher in the buildZipper folder:

- Windows: `buildzipper.bat <command> …`
- macOS / Linux: `./buildzipper.sh <command> …`

Every command accepts `--config <file>` to use another config file (default: `config.json` in the buildZipper folder).

## Commands

### `init`

Guided setup: GitHub repository and token, Google Drive folder and link sharing. Safe to run again;
it keeps your existing values as defaults and moves a token out of `config.json` into the private token file.

### `upload`

Zips existing builds and uploads them.

```bash
./buildzipper.sh upload --version 1.2.0 --windows ~/Builds/Windows --mac ~/Builds/MyGame.app --linux ~/Builds/Linux
```

| Option | |
|---|---|
| `--version` | **Required.** `1.2.0` → release `v1.2.0` |
| `--windows` | Windows build folder (or the `.exe` in it) |
| `--mac` | `MyGame.app`, a `.zip` that contains it, or a folder holding one of them |
| `--linux` | Linux build folder (or the game binary in it, e.g. `MyGame.x86_64`) |
| `--name` | Game name for zip files and the release title (default: `product_name` or the `.exe`/`.app` name) |
| `--out-dir` | Where to put the zips (default: `output_dir` from the config) |
| `--notes` / `--notes-file` | Release notes |
| `--engine` | Shown under the release, e.g. `"Unity 2022.3.20f1"` |
| `--no-drive` / `--no-github` | Skip one destination |
| `--zip-only` | Only create the zips |

### `godot`

Exports a Godot 4 project with its export presets, then zips and uploads.

```bash
./buildzipper.sh godot --project ~/Projects/MyGame --godot ~/Apps/Godot_v4.3-stable_linux.x86_64
```

| Option | |
|---|---|
| `--project` | Folder with `project.godot` (default: current folder) |
| `--godot` | Godot executable (default: `godot.executable` in the config, the `GODOT` environment variable, or `godot` on `PATH`) |
| `--version` | Default: *Project Settings → Application → Config → Version* |
| `--windows` / `--mac` / `--linux` | Platforms to export (default: every platform that has a preset) |
| `--windows-preset` / `--mac-preset` / `--linux-preset` | Use a specific preset name |
| `--debug` | Debug export |
| `--out-dir` | Builds folder (default: `<project>/builds`) |
| `--export-only` | Export, don't zip or upload |
| `--skip-export` | Upload the existing exports for this version |
| plus | `--name`, `--notes`, `--notes-file`, `--engine`, `--no-drive`, `--no-github`, `--zip-only` |

### `auth`

One-time Google sign-in (opens your browser). `--force` forgets the saved session, e.g. to switch accounts.

### `check`

Checks the config, the Google sign-in and access to the GitHub repository, and says where the token was found.

### Exit codes

`0` success · `1` something failed (the summary says what; re-running is safe) · `2` invalid input or config · `130` cancelled.

## `config.json`

Created by `init`; you can also copy `config.example.json` and edit it.

```json
{
  "product_name": "",
  "output_dir": "dist",
  "google_drive": {
    "enabled": true,
    "root_folder": "Game Builds",
    "share_with_link": false,
    "credentials_file": "secrets/credentials.json",
    "token_file": "secrets/token.json"
  },
  "github": {
    "enabled": true,
    "repo": "your-name/your-game",
    "token_file": "secrets/github_token.txt",
    "tag_prefix": "v",
    "target": "",
    "draft": false,
    "prerelease": false
  },
  "godot": {
    "executable": ""
  }
}
```

| Field | |
|---|---|
| `product_name` | Empty: use the name from Unity / Godot. |
| `output_dir` | Where `upload` puts zips (the editor plugins put them next to the builds instead). |
| `google_drive.enabled` / `github.enabled` | Turn a destination off completely. |
| `google_drive.root_folder` | Drive folder; each version gets a sub-folder like `v1.2.0`. |
| `google_drive.share_with_link` | `true`: anyone with the link can download. Default `false`. |
| `google_drive.credentials_file` / `token_file` | OAuth client and saved sign-in. Relative paths are relative to the config file. |
| `github.repo` | `owner/repo` or the repository URL. |
| `github.token_file` | File with the token (see [github.md](github.md)). `github.token` also works but is less safe. |
| `github.tag_prefix` | Put before the version: `1.2.0` → `v1.2.0`. |
| `github.target` | Branch or commit to tag. Empty: the default branch. |
| `github.draft` | `true`: create the release as a draft you publish yourself. |
| `github.prerelease` | `true`: mark the release as a pre-release. |
| `godot.executable` | Godot path for the `godot` command (the Godot dock passes it automatically). |

**Several games?** Create `config-game2.json` etc. and pick it in the editor's *Config file* field or with `--config`.

## Environment variables

| Variable | |
|---|---|
| `BUILDZIPPER_GITHUB_TOKEN` / `GITHUB_TOKEN` | GitHub token (takes priority over the token file). |
| `GODOT` | Godot executable for the `godot` command. |
| `BUILDZIPPER_HOME` | The buildZipper folder, for the Godot dock. |
