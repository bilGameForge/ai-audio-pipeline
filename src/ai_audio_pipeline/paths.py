"""Path trust boundaries, identifier validation, and atomic file writes."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from ai_audio_pipeline.errors import PathBoundaryError, ValidationError
from ai_audio_pipeline.models import AudioFormat, LoopKind, StemLayer

IDENTIFIER_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
MAX_IMAGE_COUNT = 10
MAX_IMAGE_BYTES = 20 * 1024 * 1024
ALLOWED_IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})


def validate_identifier(value: str, field: str) -> str:
    """Enforce strict snake_case identifier bounds without path/control chars."""
    if not isinstance(value, str) or "\x00" in value or not IDENTIFIER_RE.fullmatch(value):
        raise ValidationError(
            f"Invalid {field}: must match {IDENTIFIER_RE.pattern}",
            field=field,
            details={"value": value},
        )
    return value


def resolve_project_path(
    project_root: Path,
    candidate: Path | str,
    *,
    must_exist: bool = False,
) -> Path:
    """Resolve a path strictly confined within project_root, blocking symlink escapes."""
    raw_str = str(candidate)
    if "\x00" in raw_str:
        raise PathBoundaryError("NUL byte in path", path=raw_str)

    root_resolved = project_root.resolve()
    cand_path = Path(candidate)
    joined = cand_path if cand_path.is_absolute() else (root_resolved / cand_path)

    # Check lexical normalization & symlink target resolution against project_root
    try:
        resolved = joined.resolve()
    except OSError as exc:
        raise PathBoundaryError(f"Failed to resolve path: {exc}", path=raw_str) from exc

    if resolved != root_resolved and not resolved.is_relative_to(root_resolved):
        raise PathBoundaryError(
            f"Path escapes project_root ({root_resolved})",
            path=raw_str,
        )

    # Also verify non-symlink lexical parents don't contain '..' escaping root
    if must_exist and not resolved.exists():
        raise ValidationError(
            f"Required path does not exist: {candidate}",
            field="path",
            details={"path": str(candidate)},
        )
    return resolved


def to_res_path(project_root: Path, file_path: Path) -> str:
    """Convert an in-project path to a Godot res:// URI."""
    root_resolved = project_root.resolve()
    resolved = file_path.resolve()
    if resolved != root_resolved and not resolved.is_relative_to(root_resolved):
        raise PathBoundaryError("Path escapes project_root", path=str(file_path))
    rel = resolved.relative_to(root_resolved).as_posix()
    return f"res://{rel}"


def resolve_audio_output_path(
    project_root: Path,
    kind: LoopKind,
    name: str,
    audio_format: AudioFormat | str,
    layer: StemLayer | None = None,
) -> tuple[Path, str]:
    """Return (absolute_path, res://_path) per Spec section 2 naming rules."""
    clean_name = validate_identifier(name, "track_id" if kind == LoopKind.STEM else "name")
    fmt = audio_format.value if isinstance(audio_format, AudioFormat) else audio_format
    if kind == LoopKind.BGM:
        rel = Path("assets/audio/music") / f"bgm_{clean_name}_full.{fmt}"
    elif kind == LoopKind.LOOP:
        rel = Path("assets/audio/music") / f"loop_{clean_name}.{fmt}"
    elif kind == LoopKind.STINGER:
        rel = Path("assets/audio/sfx") / f"stinger_{clean_name}.{fmt}"
    elif kind == LoopKind.STEM:
        if layer is None:
            raise ValidationError("Stem layer is required for stem output path", field="layer")
        rel = (
            Path("assets/audio/stems")
            / clean_name
            / f"{clean_name}_{layer.value}.{fmt}"
        )
    else:  # pragma: no cover
        raise ValidationError(f"Unsupported loop kind: {kind}", field="kind")

    abs_path = resolve_project_path(project_root, rel)
    return abs_path, to_res_path(project_root, abs_path)


def validate_image_paths(project_root: Path, image_paths: list[Path]) -> list[Path]:
    """Validate count, confinement, existence, extension, and size cap for mood images."""
    if len(image_paths) > MAX_IMAGE_COUNT:
        raise ValidationError(
            f"Too many image_paths ({len(image_paths)} > {MAX_IMAGE_COUNT})",
            field="image_paths",
        )
    validated: list[Path] = []
    for raw in image_paths:
        resolved = resolve_project_path(project_root, raw, must_exist=True)
        if not resolved.is_file():
            raise ValidationError(
                f"Image path is not a regular file: {raw}",
                field="image_paths",
            )
        if resolved.suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS:
            raise ValidationError(
                f"Unsupported image extension '{resolved.suffix}' for {raw}",
                field="image_paths",
            )
        size = resolved.stat().st_size
        if size > MAX_IMAGE_BYTES:
            raise ValidationError(
                f"Image exceeds max size ({size} > {MAX_IMAGE_BYTES} bytes): {raw}",
                field="image_paths",
            )
        validated.append(resolved)
    return validated


def atomic_write_bytes(dest: Path, data: bytes) -> None:
    """Atomically write bytes via sibling temp file + os.replace."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", suffix=dest.suffix, dir=dest.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, dest)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_text(dest: Path, text: str) -> None:
    """Atomically write UTF-8 text via sibling temp file + os.replace."""
    atomic_write_bytes(dest, text.encode("utf-8"))
