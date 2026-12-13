# ai-audio-build specifcation

Here is the complete, copy-pasteable build specification formatted as a drop-in project rules file (CLAUDE.md / .cursorrules / AGENTS.md) for Godot 4, incorporating automated stem-export workflows via lyria_mcp.py.

1. Copy-Pasteable Agent Build Specification (AGENTS.md / CLAUDE.md / .cursorrules)

Save this Markdown block directly into your Godot project root as CLAUDE.md, .cursorrules, or AGENTS.md (supported across Claude Code, Cursor, Antigravity, and Grok Build):
markdown
# AI Game Audio Automation Specification (Godot 4 + Google Lyria)

## 1. Agent Role & Objective
You are the **Game Audio & Adaptive Music Engineer** for this Godot 4 project. Your job is to generate, organize, stem-split, and wire adaptive audio assets into Godot scenes using the `google-lyria` MCP server (`generate_music` and `stream_realtime_music`).

---

## 2. Directory & Naming Conventions
Save all generated audio assets inside `res://assets/audio/` using strict `snake_case`:
* **Full Narrative / Cutscene Tracks:** `res://assets/audio/music/bgm_<scene>_full.wav`
* **30s Placeholder / Ambient Loops:** `res://assets/audio/music/loop_<zone>.mp3`
* **Interactive Stem Sets:** `res://assets/audio/stems/<track_id>/<track_id>_<layer>.wav`
  * Standard layer suffixes: `_drums.wav`, `_bass.wav`, `_melody.wav`, `_ambient.wav`

---

## 3. Model & Format Routing Rules
1. **Master Tracks & Concept Art Scoring (`generate_music`):**
   * Always use `model="lyria-3.5"` and `audio_format="wav"` (uncompressed 44.1 kHz 16-bit stereo PCM) so Godot's importer handles Ogg Vorbis/IMA ADPCM compression cleanly without double-encoding artifacts.
   * When level screenshots, sprites, or tilemaps exist in the project, pass them via `image_paths` (up to 10 images) to match the scene's visual palette and mood.
2. **Rapid 30s Loops (`generate_music`):**
   * Use `model="lyria-3-clip-preview"` (outputs `.mp3`) only for quick prototyping or ambient background beds.
3. **Interactive Stems & Adaptive State Prototyping (`stream_realtime_music`):**
   * Use `models/lyria-realtime-exp` (48 kHz 16-bit stereo `.wav`) when generating multi-layer interactive music stems or testing combat/exploration transitions. Set `play_live=False` during batch stem exports unless the user explicitly asks to audition live.

---

## 4. Automated Stem-Export Workflow
Because `lyria-realtime-exp` supports real-time stem muting (`mute_drums`, `mute_bass`) and prompt isolation, whenever the user requests **interactive stems** or **adaptive layers** for a zone/encounter, execute the following multi-pass export using identical `bpm` and harmonic key/style prompts:

1. **Pass 1 — Percussion Stem (`<track_id>_drums.wav`):**
   * Call `stream_realtime_music` with `prompt="<genre/tempo> percussion and drum groove only, isolated drums"`, `mute_drums=False`, `mute_bass=True`, `bpm=<target_bpm>`.
2. **Pass 2 — Bass Stem (`<track_id>_bass.wav`):**
   * Call `stream_realtime_music` with `prompt="<genre/key> isolated bassline only, no melody, no drums"`, `mute_drums=True`, `mute_bass=False`, `bpm=<target_bpm>`.
3. **Pass 3 — Melodic / Harmonic Stem (`<track_id>_melody.wav`):**
   * Call `stream_realtime_music` with `prompt="<genre/key> lead melody and harmonic chords only, atmospheric"`, `mute_drums=True`, `mute_bass=True`, `bpm=<target_bpm>`.
4. **Sync Verification:** Ensure all three stems share the exact same `duration_seconds` and `bpm` so they align frame-accurately inside Godot's `AudioStreamSynchronized` resource.

---

## 5. Godot 4 Engine Integration Rules
When wiring generated audio into Godot 4 (`.tscn` or `.gd` scripts):

1. **Import Configuration (`.import` files):**
   * For looping BGM and stems (`bgm_*`, `loop_*`, `*_drums.wav`, `*_bass.wav`, `*_melody.wav`), ensure loop mode is enabled (`edit/loop_mode=1` for WAV forward loop, or `loop=true` for Ogg/MP3).
   * Keep one-shot stingers/fanfares set to `edit/loop_mode=0` (Disabled).
2. **Interactive Stem Playback (`AudioStreamSynchronized`):**
   * In Godot 4.3+, wire exported stems into an `AudioStreamPlayer` using an `AudioStreamSynchronized` stream (`stream_count = 3`).
   * Assign `_melody.wav` to Stream `0` (`0.0 dB`), `_bass.wav` to Stream `1` (`-60.0 dB` initial), and `_drums.wav` to Stream `2` (`-60.0 dB` initial).
   * Provide a GDScript helper (`AudioManager.gd`) using `create_tween()` to crossfade individual stream volumes (`set_sync_stream_volume(index, db)`) smoothly when game intensity changes (e.g., Exploration -> Alert -> Combat).
3. **Audio Bus Routing:**
   * Route all music and stem `AudioStreamPlayer` nodes to the `"Music"` bus (never `"Master"`), creating a `default_bus_layout.tres` entry if missing.
Use code with caution.

2. Drop-In Godot 4 GDScript Adaptive Stem Controller (AudioManager.gd)

Your coding agent can drop this script into res://autoload/audio_manager.gd to drive the exported Lyria stems in real time:
gdscript
extends Node

@onready var music_player: AudioStreamPlayer = AudioStreamPlayer.new()
var sync_stream: AudioStreamSynchronized

func _ready() -> void:
	music_player.bus = &"Music"
	add_child(music_player)

func load_stem_track(track_id: String, duration_fade: float = 1.0) -> void:
	var base_path := "res://assets/audio/stems/%s/%s" % [track_id, track_id]
	sync_stream = AudioStreamSynchronized.new()
	sync_stream.stream_count = 3

	sync_stream.set_sync_stream(0, load(base_path + "_melody.wav"))
	sync_stream.set_sync_stream(1, load(base_path + "_bass.wav"))
	sync_stream.set_sync_stream(2, load(base_path + "_drums.wav"))

	# Start in Exploration state (melody audible, bass & drums muted)
	sync_stream.set_sync_stream_volume(0, 0.0)
	sync_stream.set_sync_stream_volume(1, -60.0)
	sync_stream.set_sync_stream_volume(2, -60.0)

	music_player.stream = sync_stream
	music_player.play()

func set_combat_intensity(level: int, fade_time: float = 1.2) -> void:
	if not sync_stream:
		return
	# level 0: Exploration (melody) | level 1: Tension (+bass) | level 2: Combat (+drums)
	var target_volumes := [
		0.0,
		0.0 if level >= 1 else -60.0,
		0.0 if level >= 2 else -60.0
	]
	var tween := create_tween().set_parallel(true)
	for i in range(3):
		var current_db := sync_stream.get_sync_stream_volume(i)
		tween.tween_method(
			func(db: float) -> void: sync_stream.set_sync_stream_volume(i, db),
			current_db,
			target_volumes[i],
			fade_time
		)
Use code with caution.

3. Example Prompt to Run in Your IDE

Once you save the specification file in your Godot repo root, run a single prompt in Cursor, Claude Code, Antigravity, or Grok Build:
"Follow our AGENTS.md audio spec to generate a 30-second 125 BPM dark synthwave stem set (cyber_chase) in res://assets/audio/stems/cyber_chase/ using res://assets/art/level_01_concept.png for mood reference, and wire it into AudioManager.gd."
Would you like to add a batch stem-export tool directly inside lyria_mcp.py so the agent can generate all three stems in a single tool call, or add FFmpeg loop-point crossfading so exported WAVs loop seamlessly in Godot without clicks?

