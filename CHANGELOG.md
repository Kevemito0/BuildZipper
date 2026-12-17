# Changelog

## 2.0.0

- **Godot 4 support:** editor dock (`godot/addons/buildzipper`) and a `buildzipper godot` command that
  exports with your export presets in headless mode, then zips and uploads.
- **Linux builds** for Unity, Godot and the command line (`--linux`), with correct executable permissions.
- **Setup wizard** (`buildzipper init`, *Setup Wizard* button) for the GitHub repository, token and Google Drive.
- **Security:** GitHub token kept in a private file or environment variable instead of `config.json`;
  tokens masked in all output; private permissions for secret files; repository/version/tag validation;
  upload address check; warning for secret-looking files in builds; Drive link sharing off by default.
- SHA-256 checksums in the release description and size check after upload.
- macOS builds can be given as a `.zip` that already contains the `.app` (Godot's macOS export).
- Python 3.10 or newer is now required (3.9 is end-of-life).
- Everything translated to English; new documentation in `docs/`.
- Unity: Linux-editor terminal support; `--engine` replaces `--unity-version` (still accepted).

## 1.0.0

- Unity window: build Windows and macOS, zip, upload to Google Drive and GitHub Releases.
