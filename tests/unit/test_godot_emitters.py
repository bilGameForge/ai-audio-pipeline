"""Unit tests for Godot 4 emitters: .import, bus layout, templates, and agent rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_audio_pipeline.errors import PathBoundaryError, ValidationError
from ai_audio_pipeline.godot import (
    configure_godot_import,
    ensure_music_bus,
    export_agent_rules,
    render_agent_rules_md,
    render_audio_manager_gd,
)
from ai_audio_pipeline.models import (
    EnsureMusicBusRequest,
    ExportAgentRulesRequest,
    GodotImportRequest,
)


def test_configure_godot_import_wav_mp3_ogg_fresh(tmp_path: Path) -> None:
    """Fresh .import generation for .wav, .mp3, and .ogg assets."""
    wav_path = tmp_path / "assets/audio/music/bgm_boss_full.wav"
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    wav_path.write_bytes(b"RIFF")

    res_wav = configure_godot_import(
        GodotImportRequest(project_root=tmp_path, audio_path=wav_path, loop_enabled=True)
    )
    assert res_wav.created is True
    assert res_wav.preserved_uid is None
    assert res_wav.loop_enabled is True
    assert res_wav.import_path == tmp_path.resolve() / "assets/audio/music/bgm_boss_full.wav.import"

    wav_text = res_wav.import_path.read_text(encoding="utf-8")
    assert 'importer="wav"' in wav_text
    assert 'type="AudioStreamWAV"' in wav_text
    assert 'source_file="res://assets/audio/music/bgm_boss_full.wav"' in wav_text
    assert "force/8_bit=false" in wav_text
    assert "force/mono=false" in wav_text
    assert "compress/mode=0" in wav_text
    assert "edit/loop_mode=1" in wav_text
    assert "edit/loop_begin=0" in wav_text
    assert "edit/loop_end=-1" in wav_text

    # Stinger .wav with loop disabled
    stinger_path = tmp_path / "assets/audio/sfx/stinger_win.wav"
    stinger_path.parent.mkdir(parents=True, exist_ok=True)
    stinger_path.write_bytes(b"RIFF")
    res_stinger = configure_godot_import(
        GodotImportRequest(project_root=tmp_path, audio_path=stinger_path, loop_enabled=False)
    )
    assert "edit/loop_mode=0" in res_stinger.import_path.read_text(encoding="utf-8")

    # .mp3
    mp3_path = tmp_path / "assets/audio/music/loop_zone.mp3"
    mp3_path.write_bytes(b"ID3")
    res_mp3 = configure_godot_import(
        GodotImportRequest(project_root=tmp_path, audio_path=mp3_path, loop_enabled=True)
    )
    mp3_text = res_mp3.import_path.read_text(encoding="utf-8")
    assert 'importer="mp3"' in mp3_text
    assert 'type="AudioStreamMP3"' in mp3_text
    assert 'source_file="res://assets/audio/music/loop_zone.mp3"' in mp3_text
    assert "loop=true" in mp3_text
    assert "loop_offset=0" in mp3_text

    # .ogg
    ogg_path = tmp_path / "assets/audio/music/loop_cave.ogg"
    ogg_path.write_bytes(b"OggS")
    res_ogg = configure_godot_import(
        GodotImportRequest(project_root=tmp_path, audio_path=ogg_path, loop_enabled=False)
    )
    ogg_text = res_ogg.import_path.read_text(encoding="utf-8")
    assert 'importer="oggvorbisstr"' in ogg_text
    assert 'type="AudioStreamOggVorbis"' in ogg_text
    assert 'source_file="res://assets/audio/music/loop_cave.ogg"' in ogg_text
    assert "loop=false" in ogg_text
    assert "loop_offset=0" in ogg_text


def test_configure_godot_import_preserves_uid_and_extra_keys(tmp_path: Path) -> None:
    """Updating an existing .import preserves uid, unrelated keys, and extra sections."""
    wav_path = tmp_path / "assets/audio/stems/boss/boss_melody.wav"
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    wav_path.write_bytes(b"RIFF")

    import_path = Path(f"{wav_path}.import")
    import_path.write_text(
        '[remap]\n\n'
        'importer="wav"\n'
        'type="AudioStreamWAV"\n'
        'uid="uid://c99xyz123"\n'
        'path="res://.godot/imported/boss_melody.wav-abc.sample"\n\n'
        "[deps]\n\n"
        'source_file="res://assets/audio/stems/boss/boss_melody.wav"\n'
        'dest_files=["res://.godot/imported/boss_melody.wav-abc.sample"]\n\n'
        "[params]\n\n"
        "force/max_rate=true\n"
        "force/max_rate_hz=48000\n"
        "edit/loop_mode=0\n\n"
        "[metadata]\n\n"
        'custom_tag="keep_me"\n',
        encoding="utf-8",
    )

    res = configure_godot_import(
        GodotImportRequest(project_root=tmp_path, audio_path=wav_path, loop_enabled=True)
    )
    assert res.created is False
    assert res.preserved_uid == "uid://c99xyz123"

    updated = import_path.read_text(encoding="utf-8")
    assert 'uid="uid://c99xyz123"' in updated
    assert 'path="res://.godot/imported/boss_melody.wav-abc.sample"' in updated
    assert 'dest_files=["res://.godot/imported/boss_melody.wav-abc.sample"]' in updated
    assert "force/max_rate=true" in updated
    assert "force/max_rate_hz=48000" in updated
    assert "edit/loop_mode=1" in updated
    assert "[metadata]" in updated
    assert 'custom_tag="keep_me"' in updated


def test_configure_godot_import_rejects_bad_extension_and_escape(tmp_path: Path) -> None:
    """Unsupported audio extension raises ValidationError; path escape raises PathBoundaryError."""
    bad_file = tmp_path / "assets/audio/song.flac"
    bad_file.parent.mkdir(parents=True, exist_ok=True)
    bad_file.write_bytes(b"fLaC")

    with pytest.raises(ValidationError) as exc_info:
        configure_godot_import(
            GodotImportRequest(project_root=tmp_path, audio_path=bad_file, loop_enabled=True)
        )
    assert exc_info.value.field == "audio_path"

    with pytest.raises(PathBoundaryError):
        configure_godot_import(
            GodotImportRequest(
                project_root=tmp_path,
                audio_path=Path("../escape.wav"),
                loop_enabled=True,
            )
        )


def test_ensure_music_bus_fresh_and_preserve_existing(tmp_path: Path) -> None:
    """Creates default_bus_layout.tres when missing and preserves existing buses/effects."""
    # Fresh creation
    res1 = ensure_music_bus(EnsureMusicBusRequest(project_root=tmp_path))
    assert res1.created_file is True
    assert res1.added_bus is True
    assert res1.bus_name == "Music"
    assert res1.bus_index == 1
    assert res1.bus_layout_path == tmp_path.resolve() / "default_bus_layout.tres"

    text1 = res1.bus_layout_path.read_text(encoding="utf-8")
    assert '[gd_resource type="AudioBusLayout" format=3]' in text1
    assert "[resource]" in text1
    assert 'bus/0/name = &"Master"' in text1
    assert 'bus/1/name = &"Music"' in text1
    assert 'bus/1/send = &"Master"' in text1

    # Idempotent second call
    res2 = ensure_music_bus(EnsureMusicBusRequest(project_root=tmp_path))
    assert res2.created_file is False
    assert res2.added_bus is False
    assert res2.bus_index == 1
    assert res2.bus_layout_path.read_text(encoding="utf-8") == text1

    # Existing layout with SFX (bus 1) + effect and Voice (bus 2)
    existing_layout = (
        '[gd_resource type="AudioBusLayout" load_steps=2 format=3]\n\n'
        '[sub_resource type="AudioEffectLimiter" id="AudioEffectLimiter_1"]\n'
        'resource_name = "Limiter"\n\n'
        "[resource]\n"
        'bus/0/name = &"Master"\n'
        'bus/1/name = &"SFX"\n'
        "bus/1/solo = false\n"
        "bus/1/mute = false\n"
        "bus/1/bypass_fx = false\n"
        "bus/1/volume_db = -2.5\n"
        'bus/1/send = &"Master"\n'
        'bus/1/effect/0/effect = SubResource("AudioEffectLimiter_1")\n'
        "bus/1/effect/0/enabled = true\n"
        'bus/2/name = &"Voice"\n'
        "bus/2/solo = false\n"
        "bus/2/mute = false\n"
        "bus/2/bypass_fx = false\n"
        "bus/2/volume_db = 0.0\n"
        'bus/2/send = &"Master"\n'
    )
    res1.bus_layout_path.write_text(existing_layout, encoding="utf-8")

    res3 = ensure_music_bus(EnsureMusicBusRequest(project_root=tmp_path))
    assert res3.created_file is False
    assert res3.added_bus is True
    assert res3.bus_index == 3

    text3 = res1.bus_layout_path.read_text(encoding="utf-8")
    assert text3.startswith(existing_layout)
    assert 'bus/3/name = &"Music"' in text3
    assert "bus/3/solo = false" in text3
    assert "bus/3/mute = false" in text3
    assert "bus/3/bypass_fx = false" in text3
    assert "bus/3/volume_db = 0.0" in text3
    assert 'bus/3/send = &"Master"' in text3


def test_ensure_music_bus_rejects_invalid_bus_name(tmp_path: Path) -> None:
    """Empty, quote-containing, or newline-containing bus names raise ValidationError."""
    for bad_name in ("", "   ", 'Mus"ic', "Mus'ic", "Music\nBus"):
        with pytest.raises(ValidationError) as exc_info:
            ensure_music_bus(EnsureMusicBusRequest(project_root=tmp_path, bus_name=bad_name))
        assert exc_info.value.field == "bus_name"


def test_render_audio_manager_gd_contracts() -> None:
    """AudioManager.gd contains required Godot 4 signatures, bus routing, and guards."""
    gd = render_audio_manager_gd()
    assert "extends Node" in gd
    assert 'music_player.bus = &"Music"' in gd
    assert "func load_stem_track(track_id: String, duration_fade: float = 1.0) -> void:" in gd
    assert "func set_combat_intensity(level: int, fade_time: float = 1.2) -> void:" in gd
    assert "AudioStreamSynchronized" in gd
    assert "sync_stream.stream_count = 3" in gd
    assert '_melody.wav"' in gd
    assert '_bass.wav"' in gd
    assert '_drums.wav"' in gd
    assert "var _active_tween: Tween" in gd
    assert "_active_tween.is_valid()" in gd
    assert "_active_tween.kill()" in gd
    assert "fade_time <= 0.0" in gd
    assert "clampi(level, 0, 2)" in gd
    assert "push_error(" in gd


def test_agent_rules_render_and_export(tmp_path: Path) -> None:
    """Agent rules markdown matches spec and refuses clobber when overwrite=False."""
    md = render_agent_rules_md()
    assert "# AI Game Audio Automation Specification (Godot 4 + Google Lyria)" in md
    assert "AudioStreamSynchronized" in md
    assert "lyria-3.5" in md

    res = export_agent_rules(ExportAgentRulesRequest(project_root=tmp_path, filename="AGENTS.md"))
    assert res.written is True
    assert res.output_path == tmp_path.resolve() / "AGENTS.md"
    assert res.output_path.read_text(encoding="utf-8") == md

    with pytest.raises(ValidationError) as exc_info:
        export_agent_rules(
            ExportAgentRulesRequest(project_root=tmp_path, filename="AGENTS.md", overwrite=False)
        )
    assert exc_info.value.field == "overwrite"

    res_claude = export_agent_rules(
        ExportAgentRulesRequest(project_root=tmp_path, filename="CLAUDE.md", overwrite=False)
    )
    assert res_claude.written is True
    assert res_claude.output_path.name == "CLAUDE.md"

    res_overwrite = export_agent_rules(
        ExportAgentRulesRequest(project_root=tmp_path, filename="AGENTS.md", overwrite=True)
    )
    assert res_overwrite.written is True
