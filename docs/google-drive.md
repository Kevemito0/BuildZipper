# Google Drive setup (one time, free)

To upload to *your* Google Drive, Google needs you to create a small OAuth "app" that you then allow
to upload files. This takes about five minutes and is only done once.

1. Go to [console.cloud.google.com](https://console.cloud.google.com/) → project picker at the top →
   **New project** → name: `buildZipper` → **Create**. Select the new project.
2. In the search box at the top, type **Google Drive API** → **Enable**.
3. Left menu: **APIs & Services → OAuth consent screen** (also called *Google Auth Platform*) → **Get started**:
   - App name: `buildZipper`, support email: your Gmail address
   - Audience: **External**
   - Contact information: your email → accept → **Create**
4. **Audience** page → **Publish app** → **Confirm**.
   (If you skip this, add your Gmail under *Test users*, and Google will ask you to sign in again **every 7 days**.)
5. **Clients** page → **Create client** → Application type: **Desktop app** → **Create** →
   **Download JSON**. Rename the file to `credentials.json` and put it in `buildZipper/secrets/`.
6. Sign in once: the **Google Sign-in** button in the Unity window / Godot dock, or `buildzipper auth`.
   Your browser opens → choose your account → allow.
   - If you see *"Google hasn't verified this app"*: click **Advanced → Go to buildZipper (unsafe)**.
     It's your own app, created in the steps above, so this is expected.

## What access does it get?

Only the `drive.file` permission: buildZipper can see and change **only the files and folders it
created itself**. It can't read or delete anything else in your Drive. The sign-in is stored in
`secrets/token.json`, readable only by your user account. To sign out, delete that file
(and optionally remove the app at [myaccount.google.com/permissions](https://myaccount.google.com/permissions)).

## Folders and sharing

Uploads go to `<root_folder>/v1.2.0/` (the root folder is "Game Builds" unless you change it).
You can move the root folder anywhere in your Drive afterwards.

`share_with_link` (asked by the setup wizard) decides who can open the files:

- `false` (default): only you.
- `true`: anyone **who has the link** can download — handy for sending builds to testers. The files
  are not searchable or listed anywhere public.
