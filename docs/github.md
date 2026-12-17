# GitHub token for releases

buildZipper needs a token that lets it create releases in **one** repository: usually your game's
repository, or a separate one just for builds (e.g. `my-game-builds`).

## Create a fine-grained token (recommended)

1. GitHub → your profile picture (top right) → **Settings** → **Developer settings** (at the bottom) →
   **Personal access tokens → Fine-grained tokens** → **Generate new token**.
2. **Token name:** `buildZipper`. **Expiration:** pick what you like (when it expires, make a new one).
3. **Repository access:** **Only select repositories** → choose the repository for the releases.
4. **Permissions → Repository permissions → Contents:** **Read and write**. Nothing else is needed.
5. **Generate token** and copy it (it starts with `github_pat_`).

> The repository needs at least one commit (creating it with a README is enough).

## Save the token

Pick one of these, from safest to simplest:

| Where | How |
|---|---|
| **Environment variable** | Set `BUILDZIPPER_GITHUB_TOKEN` (or `GITHUB_TOKEN`) for your user account. Nothing is written to disk by buildZipper. |
| **Token file** (default) | Run `buildzipper init` (or **Setup Wizard** in the editor) and paste the token when asked. It's saved to `secrets/github_token.txt`, readable only by you. |
| `config.json` | Still supported (`"github": {"token": "..."}`), but `buildzipper check` will suggest moving it. |

If more than one is set, the first one in this list wins.

## Good to know

- `secrets/` and `config*.json` are in `.gitignore`, so the token is never committed from the buildZipper folder.
- If the token ever leaks, delete it on the same GitHub page and create a new one.
- Releases appear at `https://github.com/<owner>/<repo>/releases`. If the repository is **public**, so are its
  releases. Use a private repository if your builds are for testers only.
