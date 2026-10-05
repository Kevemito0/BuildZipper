"""Release description (body) text.

Each download line ends with a hidden marker such as <!-- bz:Windows -->. When the same
version is uploaded again (or Windows and macOS are uploaded separately), only that
platform's line is replaced and everything else in the description is kept.
"""

from __future__ import annotations

import re
from datetime import datetime

from .naming import format_size

DOWNLOADS_HEADING = "## İndir"
_MARKER_RE = re.compile(r"<!-- bz:([A-Za-z0-9_-]+) -->\s*$")


def download_line(platform: str, file_name: str, size: int, drive_link: str | None = None) -> str:
    line = f"- **{platform}** — `{file_name}` ({format_size(size)})"
    if drive_link:
        line += f" · [Google Drive]({drive_link})"
    return f"{line} <!-- bz:{platform} -->"


def new_body(lines: dict[str, str], *, notes: str = "", unity_version: str = "", now: datetime | None = None) -> str:
    out = [DOWNLOADS_HEADING, "", *lines.values()]
    if notes.strip():
        out += ["", "## Notlar", "", notes.strip()]
    footer = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
    if unity_version:
        footer = f"Unity {unity_version} · {footer}"
    out += ["", f"<sub>{footer} · buildZipper ile yüklendi</sub>"]
    return "\n".join(out) + "\n"


def merge_body(existing: str, lines: dict[str, str]) -> str:
    """Replaces the marked download lines in `existing` and adds lines for new platforms."""
    out: list[str] = []
    replaced: set[str] = set()
    last_marked = None
    for line in (existing or "").splitlines():
        match = _MARKER_RE.search(line)
        if match:
            platform = match.group(1)
            if platform in lines:
                line = lines[platform]
                replaced.add(platform)
            last_marked = len(out)
        out.append(line)

    missing = [line for platform, line in lines.items() if platform not in replaced]
    if missing:
        if last_marked is None:
            out = [DOWNLOADS_HEADING, "", *missing, ""] + out
        else:
            out[last_marked + 1 : last_marked + 1] = missing
    return "\n".join(out).rstrip("\n") + "\n"
