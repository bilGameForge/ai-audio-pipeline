# Godot 4 Integration

The [`godot`](../src/ai_audio_pipeline/godot/__init__.py) package emits and updates Godot 4 project configuration, `.import` sidecars, audio bus layouts, GDScript adaptive stem controllers, and agent rule files. All filesystem reads and writes resolve through [`resolve_project_path`](../src/ai_audio_pipeline/paths.py#L31-L62) and [`atomic_write_text`](../src/ai_audio_pipeline/paths.py#L152-L154).

## Subsystem Modules

| Module | Entrypoint | Target File in `project_root` |
|---|---|---|
| [`importer.py`](../src/ai_audio_pipeline/godot/importer.py) | `configure_godot_import` | `<audio_path>.import` |
| [`bus_layout.py`](../src/ai_audio_pipeline/godot/bus_layout.py) | `ensure_music_bus` | `default_bus_layout.tres` |
| [`templates.py`](../src/ai_audio_pipeline/godot/templates.py) | `export_agent_rules`, `render_audio_manager_gd`, `render_agent_rules_md` | `autoload/audio_manager.gd`, `AGENTS.md` / `CLAUDE.md` / `.cursorrules` |
| [`wiring.py`](../src/ai_audio_pipeline/godot/wiring.py) | `wire_godot_project` | Orchestrates bus, manager script, `.import` files, and `project.godot` |

## `.import` Sidecar Emitter (`importer.py`)

`configure_godot_import(GodotImportRequest)` creates or non-destructively updates `<resolved_audio>.import` for `.wav`, `.mp3`, and `.ogg` assets (other extensions raise `ValidationError`).

- **Importer & Resource Type Mapping (`_IMPORTER_CONFIG`):**
  - `.wav` -> `importer="wav"`, `type="AudioStreamWAV"`
  - `.mp3` -> `importer="mp3"`, `type="AudioStreamMP3"`
  - `.ogg` -> `importer="oggvorbisstr"`, `type="AudioStreamOggVorbis"`
- **Section Parsing & Key Preservation:** `_parse_import_sections` parses `[remap]`, `[deps]`, `[params]`, and any extra sections while preserving comments (`;` / `#`), unkeyed lines, and unknown keys. `_upsert_section_keys` updates managed keys in place and appends missing keys.
- **UID Preservation:** `_extract_uid` reads `uid="..."` from `[remap]` if already assigned by Godot and returns it as `GodotImportResult.preserved_uid` without removing or overwriting it.
- **Loop & Format Parameters:**
  - `[deps]` sets `source_file="<res://...>"` via `to_res_path`.
  - For `.wav`, `[params]` sets `force/8_bit=false`, `force/mono=false`, `compress/mode=0`, `edit/loop_mode=1` (when `loop_enabled=True`) or `0` (when `loop_enabled=False`), `edit/loop_begin=0`, `edit/loop_end=-1`.
  - For `.mp3` and `.ogg`, `[params]` sets `loop=true` or `false` and `loop_offset=0`.
- **No-Op Avoidance:** Canonical section order places `remap`, `deps`, `params` first, followed by any custom sections. Disk write is skipped when an existing `.import` already matches the rendered text byte-for-byte.

## Audio Bus Manager (`bus_layout.py`)

`ensure_music_bus(EnsureMusicBusRequest)` idempotently ensures `bus_name` (default `"Music"`) exists in `default_bus_layout.tres`.

- **Bus Name Validation:** `_validate_bus_name` rejects empty/whitespace-only names or names containing `'`, `"`, `\n`, `\r`, or `\x00` with `ValidationError`.
- **Fresh File Creation:** When `default_bus_layout.tres` does not exist, writes a Godot 4 `[gd_resource type="AudioBusLayout" format=3]` file containing `[resource]` with bus `0` (`"Master"`, `send=""`) and, if `bus_name != "Master"`, bus `1` (`bus_name`, `send="Master"`). Returns `created_file=True, added_bus=True`.
- **Existing File Update:** Scans `[resource]` for `bus/<n>/` indices and `bus/<n>/name = &"<name>"` (or unprefixed `"<name>"`):
  - Raises `GodotIntegrationError` if `[resource]` is missing.
  - If `bus_name` already exists, leaves the file untouched and returns `created_file=False, added_bus=False` with the existing `bus_index`.
  - Otherwise appends a 6-line block (`name`, `solo=false`, `mute=false`, `bypass_fx=false`, `volume_db=0.0`, `send=&"Master"`) using index `0` (if `bus_name == "Master"` and `0` is unused) or `max(all_indices, default=0) + 1`, inserting before trailing blank lines of `[resource]`.

## GDScript & Agent Rules Templates (`templates.py`)

- **`render_audio_manager_gd()` (`autoload/audio_manager.gd`):**
  - Creates an `AudioStreamPlayer` child routed to `music_player.bus = &"Music"` in `_ready()`.
  - `load_stem_track(track_id: String, duration_fade: float = 1.0)` loads `res://assets/audio/stems/<track_id>/<track_id>_{melody,bass,drums}.wav` into an `AudioStreamSynchronized` (`stream_count = 3`) initialized to exploration state (`0: 0.0 dB`, `1: -60.0 dB`, `2: -60.0 dB`). Logs `push_error` and returns early if any stem fails to load; kills any prior `_active_tween`; optionally fades `music_player.volume_db` from `-60.0` to `0.0`.
  - `set_combat_intensity(level: int, fade_time: float = 1.2)` clamps `level` to `[0, 2]` (`0` = melody only, `1` = melody + bass, `2` = melody + bass + drums) and tweens each sync stream volume via `set_sync_stream_volume(i, db)` in parallel (or sets immediately when `fade_time <= 0.0`).
- **`export_agent_rules(ExportAgentRulesRequest)`:**
  - Writes `render_agent_rules_md()` (matching [the build spec](../spec/01-build-spec.md)) to `AGENTS.md`, `CLAUDE.md`, or `.cursorrules` inside `project_root`.
  - Raises `ValidationError` if the target file exists and `overwrite=False`.

## High-Level Project Wiring (`wiring.py`)

`wire_godot_project(WireGodotProjectRequest)` composes the Godot helpers in a fixed sequence:

1. **Ensure Music Bus:** Calls `ensure_music_bus` for `"Music"` on `project_root`.
2. **Write `autoload/audio_manager.gd`:** Writes `render_audio_manager_gd()` unless `autoload/audio_manager.gd` already exists and `req.overwrite_manager` is `False` (reported via `audio_manager_written`).
3. **Configure `.import` Sidecars:** `_collect_audio_paths` resolves explicit `req.audio_paths` and, if `req.track_id` is provided, globs existing `assets/audio/stems/<track_id>/<track_id>_*.wav` files (deduplicated in order). Each file gets `configure_godot_import(..., loop_enabled = not audio_file.name.startswith("stinger_"))`.
4. **Register Autoload (`project.godot`):** Only runs when `req.register_autoload=True` **and** `project.godot` already exists (`_ensure_project_autoload` returns `False` if `project.godot` is absent; it does not fabricate a `project.godot`).
   - If `[autoload]` is absent, appends `[autoload]` and `AudioManager="*res://autoload/audio_manager.gd"`.
   - If `AudioManager = ...` already exists inside `[autoload]`, replaces it in place only if the value differs.
   - Otherwise inserts `AudioManager="*res://autoload/audio_manager.gd"` at the end of `[autoload]` while preserving all other sections and keys.
