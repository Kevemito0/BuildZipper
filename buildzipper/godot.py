"""Godot 4 support: reads project.godot / export_presets.cfg and runs headless exports.

Exports go to <project>/builds/<version>/<Platform>/ by default. A .gdignore file is put in
the builds folder so the Godot editor doesn't try to import the exported files.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .naming import LINUX, MAC, WINDOWS, safe_name

# Godot's platform names in export_presets.cfg ("Linux/X11" is the Godot 4.0/4.1 name).
GODOT_PLATFORMS = {
    WINDOWS: ("Windows Desktop",),
    MAC: ("macOS", "Mac OSX"),
    LINUX: ("Linux", "Linux/X11"),
}
GODOT_ENV_VARS = ("GODOT", "GODOT4", "GODOT_BIN")
GODOT_NAMES = ("godot", "godot4", "Godot", "godot.exe", "Godot.exe")


class GodotError(Exception):
    """Raised when a Godot project, preset or export can't be used."""


@dataclass
class Preset:
    name: str
    platform: str
    export_path: str = ""
    options: dict = field(default_factory=dict)


@dataclass
class GodotProject:
    path: Path
    name: str
    version: str
    presets: list[Preset]

    def preset_for(self, platform: str, wanted_name: str = "") -> Preset | None:
        if wanted_name:
            return next((p for p in self.presets if p.name == wanted_name), None)
        names = GODOT_PLATFORMS[platform]
        return next((p for p in self.presets if p.platform in names), None)


# ---- reading Godot's config files ----


def parse_cfg(text: str) -> dict[str, dict[str, str]]:
    """Parses Godot's ConfigFile text format into {section: {key: raw value}}.

    Values are kept as Godot variant text, except plain strings which are unquoted.
    Handles strings and brackets that span several lines.
    """
    sections: dict[str, dict[str, str]] = {"": {}}
    current = sections[""]
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line or line.startswith(";") or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]") and "=" not in line:
            current = sections.setdefault(line[1:-1].strip(), {})
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        # Keep reading lines while a string or bracket is still open.
        while not _value_complete(value) and i < len(lines):
            value += "\n" + lines[i]
            i += 1
        current[key.strip()] = _unquote(value.strip())
    return sections


def _value_complete(value: str) -> bool:
    depth = 0
    in_string = False
    escaped = False
    for ch in value:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
    return not in_string and depth <= 0


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        out, escaped = [], False
        for ch in value[1:-1]:
            if escaped:
                out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(ch, "\\" + ch))
                escaped = False
            elif ch == "\\":
                escaped = True
            else:
                out.append(ch)
        return "".join(out)
    return value


def find_project(path: str | Path | None) -> Path:
    """Returns the folder that holds project.godot (accepts the folder or the file itself)."""
    path = Path(path or Path.cwd()).expanduser().resolve()
    if path.is_file() and path.name == "project.godot":
        path = path.parent
    if not (path / "project.godot").is_file():
        raise GodotError(f"No Godot project found in '{path}' (project.godot is missing).")
    return path


def load_project(path: str | Path | None) -> GodotProject:
    folder = find_project(path)
    project = parse_cfg((folder / "project.godot").read_text(encoding="utf-8-sig"))
    app = project.get("application", {})
    name = app.get("config/name", "") or folder.name
    version = app.get("config/version", "")

    presets: list[Preset] = []
    presets_file = folder / "export_presets.cfg"
    if presets_file.is_file():
        cfg = parse_cfg(presets_file.read_text(encoding="utf-8-sig"))
        index = 0
        while f"preset.{index}" in cfg:
            section = cfg[f"preset.{index}"]
            presets.append(
                Preset(
                    name=section.get("name", ""),
                    platform=section.get("platform", ""),
                    export_path=section.get("export_path", ""),
                    options=cfg.get(f"preset.{index}.options", {}),
                )
            )
            index += 1
    return GodotProject(folder, name, version, presets)


# ---- running Godot ----


def find_godot(explicit: str = "") -> Path:
    """Finds the Godot editor executable: explicit path, env var, then PATH."""
    candidates = [explicit] if explicit else []
    candidates += [os.environ.get(name, "") for name in GODOT_ENV_VARS]
    for candidate in candidates:
        if candidate:
            path = Path(candidate).expanduser()
            # A macOS .app bundle: use the binary inside it.
            if path.suffix == ".app" and path.is_dir():
                path = path / "Contents" / "MacOS" / "Godot"
            if path.is_file():
                return path
            found = shutil.which(candidate)
            if found:
                return Path(found)
            if explicit and candidate == explicit:
                raise GodotError(f"Godot executable not found: {explicit}")
    for name in GODOT_NAMES:
        found = shutil.which(name)
        if found:
            return Path(found)
    raise GodotError(
        "Godot executable not found. Pass --godot <path to Godot>, set the GODOT environment "
        "variable, or set godot.executable in config.json."
    )


def godot_version(godot: Path) -> str:
    try:
        result = subprocess.run(
            [str(godot), "--version"], capture_output=True, text=True, timeout=60, errors="replace"
        )
        line = (result.stdout or "").strip().splitlines()
        return line[-1].strip() if line else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def export_file_name(project: GodotProject, platform: str, preset: Preset) -> str:
    base = safe_name(project.name)
    if platform == WINDOWS:
        return base + ".exe"
    if platform == MAC:
        return base + ".zip"  # works on every OS; Godot puts the .app inside
    arch = (preset.options.get("binary_format/architecture") or "x86_64").strip()
    return f"{base}.{arch}"


def prepare_output_root(out_root: Path, project: Path) -> None:
    if project.resolve().is_relative_to(out_root.resolve()):
        raise GodotError(f"The builds folder can't be the project folder itself or contain it: {out_root}")
    out_root.mkdir(parents=True, exist_ok=True)
    try:
        out_root.resolve().relative_to(project.resolve())
        inside_project = True
    except ValueError:
        inside_project = False
    if inside_project:
        (out_root / ".gdignore").touch(exist_ok=True)


def clean_platform_folder(folder: Path, out_root: Path) -> None:
    """Deletes an old export, but only one that lives inside the builds folder."""
    folder = folder.resolve()
    out_root = out_root.resolve()
    if folder == out_root or not folder.is_relative_to(out_root):
        raise GodotError(f"Refusing to delete a folder outside the builds folder: {folder}")
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)


def export(
    godot: Path,
    project: GodotProject,
    preset: Preset,
    output: Path,
    *,
    debug: bool = False,
    log: Callable[[str], None] = print,
) -> Path:
    """Runs `godot --headless --export-release <preset> <output>` and returns the output path."""
    command = [
        str(godot),
        "--headless",
        "--path",
        str(project.path),
        "--export-debug" if debug else "--export-release",
        preset.name,
        str(output),
    ]
    tail: deque[str] = deque(maxlen=200)
    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as e:
        raise GodotError(f"Could not start Godot ({godot}): {e}") from None
    assert process.stdout is not None
    for line in process.stdout:
        line = line.rstrip()
        if line:
            tail.append(line)
            log("  " + line)
    code = process.wait()

    if code != 0 or not output.exists():
        raise GodotError(_explain_failure(preset, code, "\n".join(tail)))
    return output


def _explain_failure(preset: Preset, code: int, output: str) -> str:
    text = output.lower()
    if "export template" in text or "no export template" in text or "template file not found" in text:
        return (
            "Godot export templates are not installed for this Godot version.\n"
            "      In Godot: Editor > Manage Export Templates > Download and Install, then try again."
        )
    if "invalid export preset name" in text or "unknown preset" in text:
        return f"Godot couldn't find the export preset '{preset.name}'. Check Project > Export."
    if "rcodesign" in text or "codesign" in text:
        return (
            f"The '{preset.name}' export failed while code-signing. In Project > Export > macOS, set "
            "Codesign to 'Built-in (ad-hoc only)' or configure your signing identity."
        )
    return f"The '{preset.name}' export failed (Godot exit code {code}). See the Godot output above."
