# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [v0.1.0] - 2026-12-19

### Added
- Initial `ai-audio-pipeline` package with Pydantic models, shared `core` pipeline/dispatcher, lazy credential resolution, and secret redaction.
- `ai-audio` CLI and `lyria-mcp` MCP server with surface parity across offline (`--fake`) and Google GenAI Lyria backends.
- Godot 4 integration emitters for bus layouts, audio `.import` configuration, and idempotent scene/script wiring.
- Audio processing utilities for WAV handling, MP3-to-WAV decoding, crossfade looping, and stem workflow orchestration.
- 8-tier local verification suite (`scripts/verify.sh`): lint, mypy, smoke, unit, integration, system, perf, stress, torture, and security tests.
- User, system, and developer documentation hub (`README.md`, `docs/`) with ASCII, Mermaid, and draw.io diagrams (`docs/diagrams/`).
- Brand logo, icon, and 6 subsystem icon SVG/PNG assets with generator script (`scripts/generate_brand_assets.py`).

### Fixed
- Routed `generate_music` via `v1alpha` API version and added MP3-to-WAV decoding for live Lyria output.
- Omitted unsupported `audio/*` `response_mime_type` from Google GenAI Lyria config.
- Disabled retired `models/lyria-realtime-exp` live streaming backend (`BidiGenerateMusic` / `live.music.connect` retired 2026-12-15) with fail-fast `BackendUnavailableError` directing callers to `--fake` until a replacement backend is chosen.

### Verified
- `scripts/verify.sh` → `PASS 15/15 25s`
- Live generation verified against active Google GenAI models (`lyria-3.5`, `lyria-3-clip-preview`).
