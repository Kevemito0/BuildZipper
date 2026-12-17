@tool
extends RefCounted
## Finds the buildZipper tool and runs its commands in a terminal window, so progress
## stays visible and the Godot editor never freezes while exporting or uploading.

const TOOL_FOLDER_SETTING := "buildzipper/tool_folder"
const VERSION_SETTING := "application/config/version"
const VERSION_REGEX := "^[0-9][0-9A-Za-z._+-]*$"

## Godot's platform names in export_presets.cfg ("Linux/X11" is the Godot 4.0/4.1 name).
const PLATFORM_NAMES := {
	"Windows": ["Windows Desktop"],
	"macOS": ["macOS", "Mac OSX"],
	"Linux": ["Linux", "Linux/X11"],
}


# ---------- Settings ----------

static func get_tool_folder() -> String:
	var settings := EditorInterface.get_editor_settings()
	if settings.has_setting(TOOL_FOLDER_SETTING):
		var value := str(settings.get_setting(TOOL_FOLDER_SETTING)).strip_edges()
		if not value.is_empty():
			return value
	return OS.get_environment("BUILDZIPPER_HOME").strip_edges()


static func set_tool_folder(path: String) -> void:
	# Stored per computer (Editor Settings), because the folder differs between machines.
	EditorInterface.get_editor_settings().set_setting(TOOL_FOLDER_SETTING, path.strip_edges())


static func project_setting(key: String, default_value: Variant) -> Variant:
	return ProjectSettings.get_setting("buildzipper/" + key, default_value)


static func set_project_setting(key: String, value: Variant) -> void:
	ProjectSettings.set_setting("buildzipper/" + key, value)
	ProjectSettings.save()


# ---------- Checks ----------

static func is_tool_folder(folder: String) -> bool:
	return not folder.is_empty() and FileAccess.file_exists(folder.path_join("buildzipper").path_join("__main__.py"))


static func python_path(folder: String) -> String:
	if OS.get_name() == "Windows":
		return folder.path_join(".venv").path_join("Scripts").path_join("python.exe")
	return folder.path_join(".venv").path_join("bin").path_join("python")


static func config_path(folder: String) -> String:
	var file := str(project_setting("config_file", "config.json")).strip_edges()
	if file.is_empty():
		file = "config.json"
	if file.is_absolute_path():
		return file
	return folder.path_join(file).simplify_path()


## Returns "" when everything is ready, otherwise a message saying what to fix.
static func readiness_problem() -> String:
	var folder := get_tool_folder()
	if not is_tool_folder(folder):
		return "buildZipper folder not set. Click 'Browse…' and choose the folder you downloaded buildZipper to (it contains setup.bat / setup.sh)."
	if not FileAccess.file_exists(python_path(folder)):
		var setup := "setup.bat" if OS.get_name() == "Windows" else "setup.sh"
		return "Python environment not installed yet. Run %s once in %s." % [setup, folder]
	if not FileAccess.file_exists(config_path(folder)):
		return "No config file yet. Click 'Setup wizard' to create it."
	return ""


static func is_valid_version(version: String) -> bool:
	var regex := RegEx.new()
	regex.compile(VERSION_REGEX)
	return regex.search(version) != null


static func get_version() -> String:
	var version := str(ProjectSettings.get_setting(VERSION_SETTING, "")).strip_edges()
	if version.length() > 1 and version[0] in ["v", "V"] and version[1].is_valid_int():
		version = version.substr(1)
	return version


static func bump_version(version: String, part: int) -> String:
	var numbers: Array[int] = []
	for piece in version.strip_edges().trim_prefix("v").trim_prefix("V").split("."):
		numbers.append(piece.to_int() if piece.is_valid_int() else 0)
	while numbers.size() < 3:
		numbers.append(0)
	numbers[part] += 1
	for i in range(part + 1, numbers.size()):
		numbers[i] = 0
	return ".".join(numbers.map(func(n): return str(n)))


## Returns {"Windows": "preset name", ...} for the platforms that have an export preset.
static func find_presets() -> Dictionary:
	var result := {}
	var cfg := ConfigFile.new()
	if cfg.load("res://export_presets.cfg") != OK:
		return result
	var index := 0
	while cfg.has_section("preset.%d" % index):
		var section := "preset.%d" % index
		var platform := str(cfg.get_value(section, "platform", ""))
		for key in PLATFORM_NAMES:
			if platform in PLATFORM_NAMES[key] and not result.has(key):
				result[key] = str(cfg.get_value(section, "name", ""))
		index += 1
	return result


# ---------- Running commands ----------

## Runs `python -m buildzipper <args>` in a terminal window. Returns "" or an error message.
static func run_tool(name: String, args: PackedStringArray) -> String:
	var problem := readiness_problem()
	if not problem.is_empty() and not (name == "init" and problem.begins_with("No config")):
		return problem
	var folder := get_tool_folder()
	var command := PackedStringArray([python_path(folder), "-u", "-m", "buildzipper"])
	command.append_array(args)
	return _run_in_terminal(name, folder, command)


static func temp_folder() -> String:
	var folder := ProjectSettings.globalize_path("res://.godot/buildzipper")
	DirAccess.make_dir_recursive_absolute(folder)
	return folder


static func write_notes_file(notes: String) -> String:
	# A file keeps multi-line notes intact; they can't be passed safely on a command line.
	var path := temp_folder().path_join("release-notes.txt")
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return ""
	file.store_string(notes)
	file.close()
	return path


static func _run_in_terminal(name: String, folder: String, command: PackedStringArray) -> String:
	var os_name := OS.get_name()
	var quoted := PackedStringArray()
	if os_name == "Windows":
		for arg in command:
			quoted.append(quote_windows(arg))
		var script := temp_folder().path_join(name + ".bat")
		var lines := PackedStringArray([
			"@echo off",
			"chcp 65001 >nul",
			"set PYTHONIOENCODING=utf-8",
			"set \"PYTHONPATH=%s\"" % folder.replace("%", "%%").replace("\"", ""),
			"cd /d " + quote_windows(folder),
			" ".join(quoted),
			"echo.",
			"pause",
		])
		if not _write_text(script, "\r\n".join(lines) + "\r\n"):
			return "Could not write " + script
		OS.shell_open(script)
		return ""

	for arg in command:
		quoted.append(quote_shell(arg))
	var extension := ".command" if os_name == "macOS" else ".sh"
	var script := temp_folder().path_join(name + extension)
	var lines := PackedStringArray([
		"#!/bin/bash",
		"export PYTHONIOENCODING=utf-8",
		"export PYTHONPATH=" + quote_shell(folder),
		"cd " + quote_shell(folder),
		" ".join(quoted),
		"echo",
		"read -n 1 -s -r -p \"Press any key to close...\"",
		"echo",
	])
	if not _write_text(script, "\n".join(lines) + "\n"):
		return "Could not write " + script
	OS.execute("chmod", PackedStringArray(["+x", script]))

	if os_name == "macOS":
		OS.create_process("open", PackedStringArray([script]))
		return ""

	# Linux / BSD: use the first terminal emulator that is installed.
	var terminals := [
		["x-terminal-emulator", ["-e", "bash", script]],
		["gnome-terminal", ["--", "bash", script]],
		["konsole", ["-e", "bash", script]],
		["xfce4-terminal", ["-x", "bash", script]],
		["kitty", ["bash", script]],
		["alacritty", ["-e", "bash", script]],
		["xterm", ["-e", "bash", script]],
	]
	var has_display := not (OS.get_environment("DISPLAY") + OS.get_environment("WAYLAND_DISPLAY")).is_empty()
	for terminal in terminals:
		if has_display and _has_command(terminal[0]):
			OS.create_process(terminal[0], PackedStringArray(terminal[1]))
			return ""
	# No terminal found: run in the background and write the output to a log file.
	var log_path := temp_folder().path_join(name + ".log")
	OS.create_process("bash", PackedStringArray(["-c", "bash %s > %s 2>&1 < /dev/null" % [quote_shell(script), quote_shell(log_path)]]))
	print("[buildZipper] No terminal emulator found; output goes to ", log_path)
	return ""


static func _has_command(command_name: String) -> bool:
	var output := []
	return OS.execute("sh", PackedStringArray(["-c", "command -v " + quote_shell(command_name)]), output) == 0


static func _write_text(path: String, text: String) -> bool:
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return false
	file.store_string(text)
	file.close()
	return true


## Quotes an argument for a .bat line (cmd + MSVCRT argument rules).
static func quote_windows(arg: String) -> String:
	arg = arg.replace("\"", "'").replace("%", "%%")
	# Backslashes right before the closing quote would escape it, so double them.
	var trailing := arg.length() - arg.rstrip("\\").length()
	return "\"" + arg + "\\".repeat(trailing) + "\""


static func quote_shell(arg: String) -> String:
	return "'" + arg.replace("'", "'\\''") + "'"
