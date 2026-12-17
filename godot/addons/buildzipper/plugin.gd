@tool
extends EditorPlugin

const Dock := preload("res://addons/buildzipper/dock.gd")

var _dock: Control


func _enter_tree() -> void:
	_dock = Dock.new()
	add_control_to_dock(DOCK_SLOT_RIGHT_UL, _dock)
	add_tool_menu_item("buildZipper: Export + Upload", func(): _dock.run_export(true))


func _exit_tree() -> void:
	remove_tool_menu_item("buildZipper: Export + Upload")
	if _dock:
		remove_control_from_docks(_dock)
		_dock.queue_free()
		_dock = null
