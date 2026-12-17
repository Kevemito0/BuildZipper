# Troubleshooting

Start with **Check Setup** (or `buildzipper check`): it tests every connection and tells you what's missing.

### macOS: "MyGame is damaged and can't be opened" / "can't be opened because Apple cannot check it"

Games that aren't signed and notarized by Apple show this after being downloaded. The player can:

- right-click the app → **Open** → **Open** (once), or
- run in Terminal: `xattr -cr ~/Downloads/MyGame.app`

buildZipper already keeps the executable permissions correct, even for macOS builds made on Windows.
Real fix for public releases: sign and notarize with an Apple Developer account.

### Google asks me to sign in every week

Do step 4 of [google-drive.md](google-drive.md) (*Publish app*), then `buildzipper auth --force`.

### GitHub 401

The token is invalid or expired. Create a new one ([github.md](github.md)) and run `buildzipper init`.

### GitHub 403 / 404

Check `github.repo` and that the token has **Contents: Read and write** for that repository.
Fine-grained tokens only see the repositories you selected when creating them.

### "must be smaller than 2 GB"

GitHub limits each release file to 2 GB. That platform is then only uploaded to Google Drive.

### One destination failed

The other one still gets the files. Fix the problem and run the same thing again: files that are
already there are replaced, not duplicated.

### Unity: "build module is not installed"

Add the module in Unity Hub (see [unity.md](unity.md#building-for-other-operating-systems)).

### Godot: "export templates are not installed"

In Godot: **Editor → Manage Export Templates → Download and Install**.

### Godot: a platform is greyed out in the dock

There's no export preset for it: **Project → Export → Add…**.

### "WARNING: the build contains files that look like secrets"

A file such as `.env`, `*.pem` or `credentials.json` is inside the build folder and would be shipped
to players. Remove it from the build unless it's really meant to be there.

### Nothing happens when I click a button (Linux)

buildZipper opens a terminal emulator (`x-terminal-emulator`, GNOME Terminal, Konsole, Xfce Terminal,
kitty, Alacritty or xterm). If none is installed, the Godot dock writes the output to
`.godot/buildzipper/<command>.log` in your project instead.

### Strange characters in the Windows terminal

Only a display issue of old consoles; uploads are not affected.
