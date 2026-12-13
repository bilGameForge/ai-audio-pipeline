"""TC-10: Trust boundary, path traversal, symlink escape, and secret redaction tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_audio_pipeline.errors import AudioPipelineError, PathBoundaryError, redact_secrets
from ai_audio_pipeline.paths import atomic_write_bytes, resolve_project_path


def test_path_injection_and_secret_redaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-10: Reject path traversal, symlinks outside root, NUL bytes; redact secrets."""
    proj = tmp_path / "godot_proj"
    proj.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("do not read", encoding="utf-8")

    # Traversal & absolute escape
    for bad in ("../../etc/passwd", "../secret.txt", str(outside), "a\x00b.wav"):
        with pytest.raises(PathBoundaryError):
            resolve_project_path(proj, bad)

    # Symlink escape inside project pointing outside
    sym = proj / "assets" / "escape.png"
    sym.parent.mkdir(parents=True)
    sym.symlink_to(outside)
    with pytest.raises(PathBoundaryError):
        resolve_project_path(proj, "assets/escape.png")

    # Valid contained path succeeds
    ok = resolve_project_path(proj, "assets/audio/music/test.wav")
    assert ok == proj.resolve() / "assets/audio/music/test.wav"

    # Secret redaction strips env keys and AIza patterns
    fake_key = "AIzaSyD1234567890ABCDEFGHIJKLMNOPQRSTU"
    monkeypatch.setenv("GEMINI_API_KEY", fake_key)
    err = AudioPipelineError(f"Request failed with key={fake_key} and AIzaSyZZZZZZZZZZZZZZZZZZZZ")
    assert fake_key not in str(err)
    assert "AIza" not in str(err)
    assert "***REDACTED***" in str(err)
    assert redact_secrets("custom_secret_token", extra_secrets=["custom_secret_token"]) == (
        "***REDACTED***"
    )

    # Atomic write leaves no .tmp_ files
    target = proj / "assets/audio/test.bin"
    atomic_write_bytes(target, b"hello")
    assert target.read_bytes() == b"hello"
    assert not list(target.parent.glob(".tmp_*"))
