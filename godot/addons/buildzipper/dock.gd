@tool
extends ScrollContainer
## The buildZipper dock: version, platforms, upload targets and the action buttons.

const Runner := preload("res://addons/buildzipper/runner.gd")
const PLATFORMS := ["Windows", "macOS", "Linux"]

var _version_edit: LineEdit
var _platform_checks := {}
var _debug_check: CheckBox
var _drive_check: CheckBox
var _github_check: CheckBox
var _tool_edit: LineEdit
var _config_edit: LineEdit
var _notes_edit: TextEdit
var _status: Label
var _folder_dialog: EditorFileDialog


func _ready() -> void:
	name = "buildZipper"
	horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	custom_minimum_size = Vector2(240, 0)
	var box := VBoxContainer.new()
	box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	add_child(box)

	# --- Version ---
	_heading(box, "Version")
	var version_row := HBoxContainer.new()
	box.add_child(version_row)
	_version_edit = LineEdit.new()
	_version_edit.placeholder_text = "1.0.0"
	_version_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_version_edit.tooltip_text = "Same as Project Settings > Application > Config > Version."
	_version_edit.text_submitted.connect(func(_t): _save_version())
	_version_edit.focus_exited.connect(_save_version)
	version_row.add_child(_version_edit)
	var bump_row := HBoxContainer.new()
	box.add_child(bump_row)
	for item in [["+ Patch", 2], ["+ Minor", 1], ["+ Major", 0]]:
		var button := Button.new()
		button.text = item[0]
		button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		button.pressed.connect(_bump.bind(item[1]))
		bump_row.add_child(button)

	# --- Platforms ---
	_heading(box, "Platforms")
	for platform in PLATFORMS:
		var check := CheckBox.new()
		check.button_pressed = bool(Runner.project_setting("platform_" + platform.to_lower(), true))
		check.toggled.connect(func(on): Runner.set_project_setting("platform_" + platform.to_lower(), on))
		box.add_child(check)
		_platform_checks[platform] = check
	_debug_check = _toggle(box, "Debug export", "debug_export", false, "Export with the debug template instead of release.")

	# --- Upload ---
	_heading(box, "Upload to")
	_drive_check = _toggle(box, "Google Drive", "upload_drive", true, "")
	_github_check = _toggle(box, "GitHub Releases", "upload_github", true, "")

	# --- buildZipper tool ---
	_heading(box, "buildZipper folder (this computer)")
	var tool_row := HBoxContainer.new()
	box.add_child(tool_row)
	_tool_edit = LineEdit.new()
	_tool_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_tool_edit.placeholder_text = "Folder with setup.bat / setup.sh"
	_tool_edit.text = Runner.get_tool_folder()
	_tool_edit.text_changed.connect(func(t): Runner.set_tool_folder(t); _refresh_status())
	tool_row.add_child(_tool_edit)
	var browse := Button.new()
	browse.text = "Browse…"
	browse.pressed.connect(_browse_tool_folder)
	tool_row.add_child(browse)

	var config_row := HBoxContainer.new()
	box.add_child(config_row)
	var config_label := Label.new()
	config_label.text = "Config file"
	config_row.add_child(config_label)
	_config_edit = LineEdit.new()
	_config_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_config_edit.text = str(Runner.project_setting("config_file", "config.json"))
	_config_edit.tooltip_text = "Config file in the buildZipper folder. Use a different one per game if you like."
	_config_edit.text_changed.connect(func(t): Runner.set_project_setting("config_file", t.strip_edges()); _refresh_status())
	config_row.add_child(_config_edit)

	# --- Release notes ---
	_heading(box, "Release notes (optional)")
	_notes_edit = TextEdit.new()
	_notes_edit.custom_minimum_size = Vector2(0, 70)
	_notes_edit.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
	_notes_edit.placeholder_text = "What's new in this version?"
	box.add_child(_notes_edit)

	# --- Actions ---
	box.add_child(HSeparator.new())
	var main_button := Button.new()
	main_button.text = "Export + Upload"
	main_button.custom_minimum_size = Vector2(0, 36)
	main_button.pressed.connect(run_export.bind(true))
	box.add_child(main_button)
	var row := HBoxContainer.new()
	box.add_child(row)
	_action(row, "Export only", func(): run_export(false))
	_action(row, "Upload existing", _upload_existing)
	var row2 := HBoxContainer.new()
	box.add_child(row2)
	_action(row2, "Setup wizard", func(): _run_simple("init"))
	_action(row2, "Google sign-in", func(): _run_simple("auth"))
	var row3 := HBoxContainer.new()
	box.add_child(row3)
	_action(row3, "Check setup", func(): _run_simple("check"))
	_action(row3, "Open builds", _open_builds_folder)

	_status = Label.new()
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_status.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	box.add_child(_status)

	_folder_dialog = EditorFileDialog.new()
	_folder_dialog.file_mode = EditorFileDialog.FILE_MODE_OPEN_DIR
	_folder_dialog.access = EditorFileDialog.ACCESS_FILESYSTEM
	_folder_dialog.title = "Choose the buildZipper folder"
	_folder_dialog.dir_selected.connect(func(dir): _tool_edit.text = dir; Runner.set_tool_folder(dir); _refresh_status())
	add_child(_folder_dialog)

	visibility_changed.connect(_refresh)
	_refresh()


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_FOCUS_IN and is_inside_tree():
		_refresh()  # export presets may have changed


# ---------- UI helpers ----------

func _heading(parent: Control, text: String) -> void:
	var label := Label.new()
	label.text = text
	label.add_theme_color_override("font_color", get_theme_color("accent_color", "Editor"))
	parent.add_child(label)


func _toggle(parent: Control, text: String, key: String, default_value: bool, tooltip: String) -> CheckBox:
	var check := CheckBox.new()
	check.text = text
	check.tooltip_text = tooltip
	check.button_pressed = bool(Runner.project_setting(key, default_value))
	check.toggled.connect(func(on): Runner.set_project_setting(key, on))
	parent.add_child(check)
	return check


func _action(parent: Control, text: String, callback: Callable) -> void:
	var button := Button.new()
	button.text = text
	button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	button.pressed.connect(callback)
	parent.add_child(button)


func _refresh() -> void:
	if _version_edit == null:
		return
	if not _version_edit.has_focus():
		_version_edit.text = Runner.get_version()
	var presets := Runner.find_presets()
	for platform in PLATFORMS:
		var check: CheckBox = _platform_checks[platform]
		if presets.has(platform):
			check.text = "%s  (preset: %s)" % [platform, presets[platform]]
			check.disabled = false
			check.tooltip_text = ""
		else:
			check.text = "%s  (no export preset)" % platform
			check.disabled = true
			check.tooltip_text = "Add a %s preset in Project > Export to build this platform." % platform
	_refresh_status()


func _refresh_status() -> void:
	if _status == null:
		return
	var problem := Runner.readiness_problem()
	if problem.is_empty():
		_set_status("Ready. Exports go to builds/<version>/.", false)
	else:
		_set_status(problem, true)


func _set_status(text: String, is_warning: bool) -> void:
	_status.text = text
	var color := get_theme_color("warning_color", "Editor") if is_warning else get_theme_color("success_color", "Editor")
	_status.add_theme_color_override("font_color", color)


# ---------- Actions ----------

func _save_version() -> void:
	var version := _version_edit.text.strip_edges()
	if version != Runner.get_version():
		ProjectSettings.set_setting(Runner.VERSION_SETTING, version)
		ProjectSettings.save()


func _bump(part: int) -> void:
	_version_edit.text = Runner.bump_version(_version_edit.text, part)
	_save_version()


func _browse_tool_folder() -> void:
	var current := Runner.get_tool_folder()
	if not current.is_empty():
		_folder_dialog.current_dir = current
	_folder_dialog.popup_file_dialog()


func _selected_platform_flags() -> PackedStringArray:
	var flags := PackedStringArray()
	for platform in PLATFORMS:
		var check: CheckBox = _platform_checks[platform]
		if check.button_pressed and not check.disabled:
			flags.append("--" + platform.to_lower())
	return flags


func _common_args(command: String) -> PackedStringArray:
	return PackedStringArray([command, "--config=" + Runner.config_path(Runner.get_tool_folder())])


func run_export(upload: bool) -> void:
	_run_godot_command(["--export-only"] if not upload else [])


func _upload_existing() -> void:
	_run_godot_command(["--skip-export"])


func _run_godot_command(extra: Array) -> void:
	_save_version()
	var version := Runner.get_version()
	if not Runner.is_valid_version(version):
		_set_status("Set a valid version first, e.g. 1.0.0 (digits, letters and . - _ + only).", true)
		return
	var platforms := _selected_platform_flags()
	if platforms.is_empty():
		_set_status("Choose at least one platform that has an export preset (Project > Export).", true)
		return
	var upload := not extra.has("--export-only")
	if upload and not _drive_check.button_pressed and not _github_check.button_pressed:
		_set_status("Choose Google Drive and/or GitHub Releases, or use 'Export only'.", true)
		return

	# The export runs in a separate Godot process that reads the project from disk.
	if EditorInterface.has_method("save_all_scenes"):
		EditorInterface.call("save_all_scenes")
	elif EditorInterface.get_edited_scene_root() != null:
		EditorInterface.save_scene()
	ProjectSettings.save()

	var args := _common_args("godot")
	args.append_array([
		"--project=" + ProjectSettings.globalize_path("res://").trim_suffix("/"),
		"--godot=" + OS.get_executable_path(),
		"--version=" + version,
		"--engine=Godot " + Engine.get_version_info().get("string", ""),
	])
	args.append_array(platforms)
	if _debug_check.button_pressed:
		args.append("--debug")
	if not _drive_check.button_pressed:
		args.append("--no-drive")
	if not _github_check.button_pressed:
		args.append("--no-github")
	for flag in extra:
		args.append(flag)
	var notes := _notes_edit.text.strip_edges()
	if upload and not notes.is_empty():
		var notes_file := Runner.write_notes_file(notes)
		if not notes_file.is_empty():
			args.append("--notes-file=" + notes_file)
	_report(Runner.run_tool("godot", args), "A terminal window opened; follow the progress there.")


func _run_simple(command: String) -> void:
	_report(Runner.run_tool(command, _common_args(command)), "A terminal window opened for '%s'." % command)


func _report(error: String, success: String) -> void:
	if error.is_empty():
		_set_status(success, false)
		print("[buildZipper] ", success)
	else:
		_set_status(error, true)
		push_warning("[buildZipper] " + error)


func _open_builds_folder() -> void:
	var folder := ProjectSettings.globalize_path("res://builds")
	var version_folder := folder.path_join(Runner.get_version())
	if DirAccess.dir_exists_absolute(version_folder):
		folder = version_folder
	if not DirAccess.dir_exists_absolute(folder):
		_set_status("Nothing exported yet.", true)
		return
	OS.shell_open(folder)
