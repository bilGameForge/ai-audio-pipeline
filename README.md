<p align="center">
  <img src="docs/assets/logo.svg" alt="ai-audio-pipeline" width="100%">
</p>

# ai-audio-pipeline

> **Bootstrap first.** Before using Game Factory tools in any game, read the [Game Factory Handbook](https://github.com/bilGameForge/game-factory-handbook#readme) and its [agent instructions](https://github.com/bilGameForge/game-factory-handbook/blob/main/AGENTS.md). Use its catalog to select tools, then follow the local setup instructions.

<!-- game-skills:start -->
## Game skills: everything stays coordinated

This applies to people and AI agents alike. Skills for this game factory live in [game-skills](https://github.com/bilGameForge/game-skills). Planned skill: `godot-adaptive-music`.

When you change a command, flag, format, paid behaviour or workflow here, update the skills that describe it in [game-skills](https://github.com/bilGameForge/game-skills) and this repo's [handbook](https://github.com/bilGameForge/game-factory-handbook) page in the same working session. If you cannot, write "game-skills update needed" or "Handbook update needed" in your pull request or checkpoint.

Check the [skill catalog](https://github.com/bilGameForge/game-skills/blob/HEAD/docs/CATALOG.md) before writing a new skill. New game skills go in game-skills, not here.
<!-- game-skills:end -->

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Godot 4](https://img.shields.io/badge/Godot-4.x-478CBF?logo=godotengine&logoColor=white)](docs/godot-integration.md)
[![MCP](https://img.shields.io/badge/MCP-google--lyria-111827)](docs/running.md#mcp-stdio-server)
[![Offline Gate](https://img.shields.io/badge/offline%20gate-8%20tiers%20%2F%20--fake-16A34A)](scripts/verify.sh)

Automated game audio generation, frame-locked stem verification, FFmpeg loop-boundary crossfading, and non-destructive Godot 4 project wiring powered by Google Lyria (`lyria-3.5`, `lyria-3-clip-preview`) and exposed uniformly via Python, CLI (`ai-audio`), and the `google-lyria` MCP stdio server (`lyria-mcp`).

> [!WARNING]
> **Realtime Backend Notice (`models/lyria-realtime-exp` Retired 2026-12-15):**
> Google retired `models/lyria-realtime-exp` (`BidiGenerateMusic` / `aio.live.music.connect`) on 2026-12-15. Live `stream-realtime` and live `export-stems` calls are **disabled** in [`GoogleGenAILyriaBackend.stream_realtime_pcm`](src/ai_audio_pipeline/backends/google_genai.py) and raise `BACKEND_UNAVAILABLE` (exit code `4`) until a replacement backend is selected. Offline `--fake` / `AI_AUDIO_BACKEND=fake` workflows and all 9 CLI/MCP commands remain fully operational for deterministic testing and Godot wiring.

## Features

- **Single Core Dispatcher:** All 9 capabilities live once in [`dispatch`](src/ai_audio_pipeline/core/dispatcher.py) and share typed Pydantic contracts across Python, CLI (`ai-audio`), and MCP (`lyria-mcp`).
- **Batch Music & Mood Conditioning:** `generate-music` supports `lyria-3.5` (`.wav` for `bgm` and `stinger`, auto-decoding `audio/mpeg` responses to 44.1 kHz 16-bit stereo PCM WAV via FFmpeg) and `lyria-3-clip-preview` (`.mp3` for `loop` <= 30s) on `v1alpha`, with optional mood-image conditioning (`--image-path`, up to 10 images).
- **FFmpeg Loop Crossfading:** Equal-power triangular `acrossfade` loop-point smoothing (`crossfade-loop` or `--crossfade-ms`) executed via `subprocess.run(..., shell=False)`.
- **Frame-Locked Stem Alignment:** `verify-sync` enforces stereo 16-bit PCM, exact sample rate (default `48000` Hz), and zero-frame drift across stem layers (`drums`, `bass`, `melody`, `ambient`).
- **Non-Destructive Godot 4 Wiring:** Generates and updates `.import` sidecars (preserving `uid://` and unknown keys), `default_bus_layout.tres` (`Music` bus), `autoload/audio_manager.gd` (`AudioStreamSynchronized`), optional `project.godot` autoload entry, and agent rules (`AGENTS.md` / `CLAUDE.md` / `.cursorrules`).
- **Strict Trust Boundaries & Secret Redaction:** Path confinement blocks traversal and symlink escapes outside `--project-root`; error messages and JSON envelopes redact `GEMINI_API_KEY` / `GOOGLE_API_KEY`.

## Architecture Preview

```text
+-------------------+     +------------------+     +-----------------------+
| ai-audio (CLI)    |     | lyria-mcp (MCP)  |     | Python Caller         |
+---------+---------+     +--------+---------+     +-----------+-----------+
          |                        |                           |
          +------------------------+---------------------------+
                                   |
                                   v
               +-------------------+-------------------+
               |  core/dispatcher.py (9 CommandModels) |
               +-------------------+-------------------+
                                   |
          +------------------------+------------------------+
          v                        v                        v
+---------+---------+    +---------+---------+    +---------+---------+
| backends/         |    | audio_fx.py       |    | godot/            |
| - google_genai.py |    | wav_utils.py      |    | - importer.py     |
| - mood.py         |    | (FFmpeg + wave)   |    | - bus_layout.py   |
| - fake.py         |    |                   |    | - wiring.py       |
+-------------------+    +-------------------+    +-------------------+
```

```mermaid
flowchart LR
    CLI["ai-audio CLI"] --> D["core/dispatcher.py"]
    MCP["lyria-mcp MCP"] --> D
    PY["Python API"] --> D
    D --> P["core/pipeline.py"]
    D --> G["godot/wiring.py"]
    P --> B["GoogleGenAILyriaBackend (v1alpha) / FakeLyriaBackend"]
    P --> FX["audio_fx.py (FFmpeg) & wav_utils.py"]
    P --> G
```

## Quickstart

On macOS with Homebrew, run `brew install uv ffmpeg` first. FFmpeg handles MP3 decoding
and crossfades. You can run the offline stem example below with just uv.
See [macOS setup](docs/running.md#macos-setup) for desktop MCP clients and test requirements.

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# Deterministic offline stem workflow + Godot wiring (--fake)
.venv/bin/ai-audio --fake --json export-stems \
  --project-root /path/to/godot_project \
  --track-id cyber_chase \
  --style-prompt "125 BPM dark synthwave" \
  --bpm 125 \
  --duration-seconds 30

# Live batch generation via lyria-3.5 (requires GEMINI_API_KEY / GOOGLE_API_KEY
# or ~/.config/audio-build/credentials.toml)
.venv/bin/ai-audio generate-music \
  --project-root /path/to/godot_project \
  --prompt "melancholic orchestral piano boss theme" \
  --name boss_arena
```

## CLI Reference (`ai-audio`)

Global options `--json` and `--fake` work before or after any subcommand.

| CLI Command | MCP Tool | Purpose | Live Status |
|---|---|---|---|
| `ai-audio generate-music` | `generate_music` | Generate `bgm`/`stinger` WAV (`lyria-3.5`) or `loop` MP3 (`lyria-3-clip-preview`) + `.import` | Active (`v1alpha`) |
| `ai-audio stream-realtime` | `stream_realtime_music` | Stream single 48 kHz stereo stem WAV + `.import` | Disabled (`--fake` only) |
| `ai-audio export-stems` | `export_stem_set` | Export aligned stem set, verify sync, and wire Godot 4 | Disabled (`--fake` only) |
| `ai-audio verify-sync` | `verify_stem_sync` | Verify sample rate, 16-bit stereo PCM, and exact frame count | Local |
| `ai-audio crossfade-loop` | `crossfade_loop` | Crossfade WAV loop boundaries via FFmpeg | Local (`ffmpeg`) |
| `ai-audio godot import-config` | `configure_godot_import` | Write/update Godot `.import` sidecar preserving `uid://` | Local |
| `ai-audio godot ensure-bus` | `ensure_music_bus` | Ensure named bus (default `Music`) in `default_bus_layout.tres` | Local |
| `ai-audio godot wire` | `wire_godot_project` | Wire `Music` bus, `autoload/audio_manager.gd`, `.import`, optional autoload | Local |
| `ai-audio godot export-rules` | `export_agent_rules` | Export `AGENTS.md`, `CLAUDE.md`, or `.cursorrules` to project root | Local |

See [Running & Reference](docs/running.md) for every flag, default, validation rule, exit code, and JSON error format.

## MCP Server (`google-lyria`)

Configure `lyria-mcp` (or the root shim `lyria_mcp.py`). Pass `"--fake"` in `"args"` or `"AI_AUDIO_BACKEND": "fake"` in `"env"` for offline/deterministic mode:

```json
{
  "mcpServers": {
    "google-lyria": {
      "command": "/path/to/ai-audio-pipeline/.venv/bin/lyria-mcp",
      "args": []
    }
  }
}
```

Using the root shim directly:

```json
{
  "mcpServers": {
    "google-lyria": {
      "command": "/path/to/ai-audio-pipeline/.venv/bin/python",
      "args": ["/path/to/ai-audio-pipeline/lyria_mcp.py", "--fake"]
    }
  }
}
```

## Verification Gates

```bash
scripts/verify.sh --quick
scripts/verify.sh
.venv/bin/pytest -q -rs --cov=ai_audio_pipeline --cov-branch --cov-fail-under=90 tests/
.venv/bin/ruff check .
.venv/bin/mypy src tests
```

## Documentation

Start at the [Documentation Hub](docs/README.md):

- **User:** [Running & Reference](docs/running.md) · [How-To Recipes & Troubleshooting](docs/how-to.md)
- **System:** [Purpose & Scope](docs/purpose.md) · [Architecture](docs/architecture.md) · [Godot 4 Integration](docs/godot-integration.md)
- **Developer:** [Developer Guide](docs/developer.md)
- **Diagrams:** [Architecture & Flow Diagrams](docs/diagrams/README.md)
