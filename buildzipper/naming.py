"""Version, file name and size helpers."""

from __future__ import annotations

import re
import unicodedata

WINDOWS = "Windows"
MAC = "macOS"
LINUX = "Linux"
PLATFORMS = (WINDOWS, MAC, LINUX)

# Letters NFKD can't split into an ASCII base letter + accent.
_TRANSLITERATE = str.maketrans({"ı": "i", "İ": "I", "ß": "ss", "ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE", "ł": "l", "Ł": "L"})
_VERSION_RE = re.compile(r"^[0-9][0-9A-Za-z._+-]*$")


class VersionError(ValueError):
    """Raised for a version string that can't be used as a tag or folder name."""


def normalize_version(version: str) -> str:
    """'v1.2.0 ' -> '1.2.0'. Rejects characters that are invalid in git tags or file names."""
    v = (version or "").strip()
    if len(v) > 1 and v[0] in "vV" and v[1].isdigit():
        v = v[1:]
    if not _VERSION_RE.match(v) or len(v) > 64 or ".." in v or v.endswith((".", ".lock")):
        raise VersionError(
            f"Invalid version: '{version}'. It must start with a digit and may only contain "
            "letters, digits and . - _ +  (example: 1.0.0)."
        )
    return v


def safe_name(name: str) -> str:
    """Product name -> ASCII, file-name friendly text ('Şahane Oyun' -> 'Sahane_Oyun')."""
    text = unicodedata.normalize("NFKD", (name or "").translate(_TRANSLITERATE))
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"\s+", "_", text.strip())
    text = re.sub(r"[^A-Za-z0-9._-]", "", text).strip("._-")
    return text or "Build"


def zip_name(product: str, tag: str, platform: str) -> str:
    return f"{safe_name(product)}_{tag}_{platform}.zip"


def format_size(num_bytes: float) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"
