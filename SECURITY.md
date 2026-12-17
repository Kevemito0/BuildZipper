# Security

buildZipper uploads files with **your** GitHub and Google accounts, so it is built to keep those
credentials safe and to publish only what you mean to publish.

## What is stored, and where

All secrets live in the buildZipper folder on your own computer. Nothing is sent anywhere except
to `api.github.com` / `uploads.github.com` and Google's APIs.

| File | Contains | Protection |
|---|---|---|
| `secrets/github_token.txt` | Your GitHub token (if you don't use an environment variable) | Created with `600` permissions (only you) on macOS/Linux; git-ignored |
| `secrets/credentials.json` | Your Google OAuth *client* (identifies your app, not your account) | git-ignored |
| `secrets/token.json` | Your Google sign-in | `600` permissions on macOS/Linux; git-ignored |
| `config.json` | Settings only (repository name, folder names) | git-ignored |

On Windows these files are inside your user folder, which other standard users can't read.
The editor plugins store only non-secret settings in your game project
(`ProjectSettings/BuildZipperSettings.json` for Unity, `project.godot` for Godot).

## Safeguards

- **Least privilege.** Google Drive access uses the `drive.file` scope: the tool can only see the files
  and folders it created. For GitHub, use a fine-grained token limited to one repository with only
  *Contents: Read and write* ([docs/github.md](docs/github.md)).
- **Tokens out of config files.** The setup wizard saves the token to a private file and removes it from
  `config.json`; `buildzipper check` warns if a token is still stored there. Environment variables
  (`BUILDZIPPER_GITHUB_TOKEN`) are supported for CI.
- **No secrets in output.** GitHub and Google tokens are masked (`github_p…[hidden]`) in every message,
  error and log line.
- **Token only goes to GitHub.** Upload addresses returned by the API are checked to be on
  `uploads.github.com` before the token is sent.
- **Input validation.** Repository names, versions and tag prefixes are validated so they can't be
  used to reach other API paths or create odd tags/folders. Commands launched from the editors are
  quoted, and release notes are passed through a file, never the command line.
- **Private by default.** Google Drive link sharing is off unless you enable it; even then files are
  not discoverable, only reachable by link.
- **Build hygiene.** A warning is shown if a build contains files that look like secrets (`.env`,
  `*.pem`, `*.key`, `credentials.json`, SSH keys…). Unity's "DoNotShip" debug folders are never zipped.
- **Integrity.** Each upload is size-checked, and its SHA-256 checksum is published in the release
  so players can verify their download:
  - Windows (PowerShell): `Get-FileHash MyGame_v1.2.0_Windows.zip`
  - macOS / Linux: `shasum -a 256 MyGame_v1.2.0_macOS.zip`
- **Safe cleanup.** The Godot exporter only deletes old exports inside its own `builds/` folder and
  refuses an output folder that contains the project.

## If a token leaks

- **GitHub:** delete it at *Settings → Developer settings → Personal access tokens*, create a new one and run `buildzipper init`.
- **Google:** remove access at [myaccount.google.com/permissions](https://myaccount.google.com/permissions) and delete `secrets/token.json`.

## Reporting a vulnerability

Please **don't open a public issue**. Use GitHub's
[private vulnerability reporting](https://github.com/Kevemito0/buildZipper/security/advisories/new)
for this repository, with steps to reproduce. You'll get an answer as soon as possible.
