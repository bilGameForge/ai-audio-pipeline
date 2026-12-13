"""TC-11: Integration tests for Godot project wiring and byte-identical idempotency."""

from __future__ import annotations

from pathlib import Path

from ai_audio_pipeline.godot import render_audio_manager_gd, wire_godot_project
from ai_audio_pipeline.models import WireGodotProjectRequest


def test_wire_godot_project_end_to_end_and_idempotency(tmp_path: Path) -> None:
    """TC-11: Full wiring preserves existing config and is byte-identical on re-run."""
    project_godot = tmp_path / "project.godot"
    project_godot.write_text(
        "; Engine configuration file.\n"
        "config_version=5\n\n"
        "[application]\n\n"
        'config/name="CyberGame"\n\n'
        "[autoload]\n\n"
        'GameState="*res://autoload/game_state.gd"\n',
        encoding="utf-8",
    )

    bus_layout = tmp_path / "default_bus_layout.tres"
    bus_layout.write_text(
        '[gd_resource type="AudioBusLayout" format=3]\n\n'
        "[resource]\n"
        'bus/0/name = &"Master"\n'
        'bus/1/name = &"SFX"\n'
        "bus/1/solo = false\n"
        "bus/1/mute = false\n"
        "bus/1/bypass_fx = false\n"
        "bus/1/volume_db = 0.0\n"
        'bus/1/send = &"Master"\n',
        encoding="utf-8",
    )

    stems_dir = tmp_path / "assets/audio/stems/cyber_chase"
    stems_dir.mkdir(parents=True, exist_ok=True)
    for layer in ("drums", "bass", "melody"):
        (stems_dir / f"cyber_chase_{layer}.wav").write_bytes(b"RIFF")

    # Pre-existing .import with UID on melody stem
    melody_import = stems_dir / "cyber_chase_melody.wav.import"
    melody_import.write_text(
        '[remap]\n\nimporter="wav"\ntype="AudioStreamWAV"\nuid="uid://stemmelody1"\n',
        encoding="utf-8",
    )

    stinger = tmp_path / "assets/audio/sfx/stinger_win.wav"
    stinger.parent.mkdir(parents=True, exist_ok=True)
    stinger.write_bytes(b"RIFF")

    loop_mp3 = tmp_path / "assets/audio/music/loop_zone.mp3"
    loop_mp3.parent.mkdir(parents=True, exist_ok=True)
    loop_mp3.write_bytes(b"ID3")

    req = WireGodotProjectRequest(
        project_root=tmp_path,
        track_id="cyber_chase",
        audio_paths=[stinger, loop_mp3],
        register_autoload=True,
        overwrite_manager=False,
    )

    first = wire_godot_project(req)
    assert first.bus_result.added_bus is True
    assert first.bus_result.bus_index == 2
    assert first.audio_manager_written is True
    assert first.audio_manager_path == tmp_path.resolve() / "autoload/audio_manager.gd"
    assert first.audio_manager_path.read_text(encoding="utf-8") == render_audio_manager_gd()
    assert first.autoload_registered is True

    # Verify import loop settings and UID preservation
    by_name = {res.import_path.name: res for res in first.import_results}
    assert by_name["stinger_win.wav.import"].loop_enabled is False
    assert "edit/loop_mode=0" in by_name["stinger_win.wav.import"].import_path.read_text(
        encoding="utf-8"
    )
    assert by_name["loop_zone.mp3.import"].loop_enabled is True
    assert "loop=true" in by_name["loop_zone.mp3.import"].import_path.read_text(encoding="utf-8")
    assert by_name["cyber_chase_melody.wav.import"].preserved_uid == "uid://stemmelody1"
    assert by_name["cyber_chase_drums.wav.import"].loop_enabled is True
    assert by_name["cyber_chase_bass.wav.import"].loop_enabled is True

    # Verify project.godot keeps GameState and registers AudioManager
    pg_text = project_godot.read_text(encoding="utf-8")
    assert 'GameState="*res://autoload/game_state.gd"' in pg_text
    assert 'AudioManager="*res://autoload/audio_manager.gd"' in pg_text

    # Snapshot all managed files before second run
    tracked_files = [
        project_godot,
        bus_layout,
        first.audio_manager_path,
        *[res.import_path for res in first.import_results],
    ]
    before_bytes = {p: p.read_bytes() for p in tracked_files}

    # Second run must be completely idempotent and byte-identical
    second = wire_godot_project(req)
    assert second.bus_result.added_bus is False
    assert second.bus_result.bus_index == 2
    assert second.audio_manager_written is False
    assert second.autoload_registered is True
    assert [r.import_path for r in second.import_results] == [
        r.import_path for r in first.import_results
    ]

    for p, expected in before_bytes.items():
        assert p.read_bytes() == expected, f"File changed on second run: {p}"


def test_wire_godot_project_autoload_section_creation_and_overwrite_guard(tmp_path: Path) -> None:
    """Creates [autoload] section when absent and respects overwrite_manager flag."""
    project_godot = tmp_path / "project.godot"
    project_godot.write_text(
        'config_version=5\n\n[application]\n\nconfig/name="Demo"\n',
        encoding="utf-8",
    )

    res1 = wire_godot_project(
        WireGodotProjectRequest(project_root=tmp_path, register_autoload=True)
    )
    assert res1.autoload_registered is True
    assert res1.audio_manager_written is True
    pg_text = project_godot.read_text(encoding="utf-8")
    assert "[autoload]" in pg_text
    assert 'AudioManager="*res://autoload/audio_manager.gd"' in pg_text

    # Customize audio_manager.gd; overwrite_manager=False must preserve it
    res1.audio_manager_path.write_text("# custom manager\n", encoding="utf-8")
    res2 = wire_godot_project(
        WireGodotProjectRequest(
            project_root=tmp_path, register_autoload=True, overwrite_manager=False
        )
    )
    assert res2.audio_manager_written is False
    assert res1.audio_manager_path.read_text(encoding="utf-8") == "# custom manager\n"

    # overwrite_manager=True restores template
    res3 = wire_godot_project(
        WireGodotProjectRequest(
            project_root=tmp_path, register_autoload=True, overwrite_manager=True
        )
    )
    assert res3.audio_manager_written is True
    assert res1.audio_manager_path.read_text(encoding="utf-8") == render_audio_manager_gd()
