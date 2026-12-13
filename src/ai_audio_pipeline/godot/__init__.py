"""Godot 4 integration emitters and project wiring helpers."""

from __future__ import annotations

from ai_audio_pipeline.godot.bus_layout import ensure_music_bus
from ai_audio_pipeline.godot.importer import configure_godot_import
from ai_audio_pipeline.godot.templates import (
    export_agent_rules,
    render_agent_rules_md,
    render_audio_manager_gd,
)
from ai_audio_pipeline.godot.wiring import wire_godot_project

__all__ = [
    "configure_godot_import",
    "ensure_music_bus",
    "export_agent_rules",
    "render_agent_rules_md",
    "render_audio_manager_gd",
    "wire_godot_project",
]
