"""TC-06, TC-08, TC-09: Contract boundary and validation tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from ai_audio_pipeline.errors import ValidationError
from ai_audio_pipeline.models import (
    ExportStemSetRequest,
    GenerateMusicRequest,
    LoopKind,
    StemLayer,
    StreamRealtimeRequest,
)
from ai_audio_pipeline.paths import (
    MAX_IMAGE_BYTES,
    resolve_audio_output_path,
    validate_identifier,
    validate_image_paths,
)


def test_identifier_boundaries() -> None:
    """TC-08: Strict snake_case bounds [a-z][a-z0-9_]{0,63}."""
    assert validate_identifier("a", "name") == "a"
    max_id = "a" + ("b0_" * 21)
    assert len(max_id) == 64
    assert validate_identifier(max_id, "track_id") == max_id

    bad_values = [
        "",
        "a" * 65,
        "1abc",
        "_abc",
        "BossArena",
        "boss-arena",
        "boss arena",
        "boss/arena",
        "café",
        "boss\x00arena",
    ]
    for bad in bad_values:
        with pytest.raises(ValidationError) as exc_info:
            validate_identifier(bad, "name")
        assert exc_info.value.field == "name"


def test_numeric_and_collection_boundaries(tmp_path: Path) -> None:
    """TC-06: BPM, duration_seconds, crossfade_ms, and image_paths bounds."""
    # Valid BPM and duration edges
    s1 = StreamRealtimeRequest(
        project_root=tmp_path,
        track_id="track_min",
        layer=StemLayer.DRUMS,
        prompt="drums",
        bpm=40,
        duration_seconds=1.0,
    )
    assert s1.bpm == 40
    s2 = StreamRealtimeRequest(
        project_root=tmp_path,
        track_id="track_max",
        layer=StemLayer.BASS,
        prompt="bass",
        bpm=240,
        duration_seconds=300.0,
        crossfade_ms=5000,
    )
    assert s2.bpm == 240

    # Out-of-range BPM & duration rejected by Pydantic model bounds
    for bad_bpm in (39, 241):
        with pytest.raises(PydanticValidationError):
            StreamRealtimeRequest(
                project_root=tmp_path,
                track_id="bad",
                layer=StemLayer.DRUMS,
                prompt="drums",
                bpm=bad_bpm,
            )
    for bad_dur in (0.0, 0.9, 300.1):
        with pytest.raises(PydanticValidationError):
            ExportStemSetRequest(
                project_root=tmp_path,
                track_id="bad",
                style_prompt="synth",
                bpm=120,
                duration_seconds=bad_dur,
            )

    # image_paths 0, 1, 10 accepted vs 11 rejected
    imgs: list[Path] = []
    for idx in range(11):
        img = tmp_path / f"img_{idx}.png"
        img.write_bytes(b"PNG")
        imgs.append(img)

    assert validate_image_paths(tmp_path, []) == []
    assert len(validate_image_paths(tmp_path, imgs[:1])) == 1
    assert len(validate_image_paths(tmp_path, imgs[:10])) == 10
    with pytest.raises(ValidationError) as exc_info:
        validate_image_paths(tmp_path, imgs)
    assert exc_info.value.field == "image_paths"

    with pytest.raises(PydanticValidationError):
        GenerateMusicRequest(
            project_root=tmp_path,
            prompt="ambient",
            name="zone",
            image_paths=imgs,
        )


def test_routing_and_image_negatives(tmp_path: Path) -> None:
    """TC-09: Image existence, extension, size cap, and output path formatting."""
    # Missing image
    with pytest.raises(ValidationError):
        validate_image_paths(tmp_path, [tmp_path / "missing.png"])

    # Invalid extension
    txt = tmp_path / "notes.txt"
    txt.write_text("hi", encoding="utf-8")
    with pytest.raises(ValidationError) as exc_ext:
        validate_image_paths(tmp_path, [txt])
    assert exc_ext.value.field == "image_paths"

    # Oversized image (> 20 MiB)
    huge = tmp_path / "huge.png"
    with huge.open("wb") as handle:
        handle.truncate(MAX_IMAGE_BYTES + 1)
    with pytest.raises(ValidationError) as exc_size:
        validate_image_paths(tmp_path, [huge])
    assert exc_size.value.field == "image_paths"

    # Output path formatting per Spec section 2
    p_bgm, r_bgm = resolve_audio_output_path(tmp_path, LoopKind.BGM, "boss_arena", "wav")
    assert p_bgm == tmp_path.resolve() / "assets/audio/music/bgm_boss_arena_full.wav"
    assert r_bgm == "res://assets/audio/music/bgm_boss_arena_full.wav"

    p_loop, r_loop = resolve_audio_output_path(tmp_path, LoopKind.LOOP, "forest_camp", "mp3")
    assert r_loop == "res://assets/audio/music/loop_forest_camp.mp3"
    assert p_loop.name == "loop_forest_camp.mp3"

    p_stinger, r_stinger = resolve_audio_output_path(tmp_path, LoopKind.STINGER, "win", "wav")
    assert r_stinger == "res://assets/audio/sfx/stinger_win.wav"
    assert p_stinger.name == "stinger_win.wav"

    p_stem, r_stem = resolve_audio_output_path(
        tmp_path, LoopKind.STEM, "cyber_chase", "wav", layer=StemLayer.MELODY
    )
    assert r_stem == "res://assets/audio/stems/cyber_chase/cyber_chase_melody.wav"
    assert p_stem.name == "cyber_chase_melody.wav"

    with pytest.raises(ValidationError):
        resolve_audio_output_path(tmp_path, LoopKind.STEM, "cyber_chase", "wav", layer=None)
