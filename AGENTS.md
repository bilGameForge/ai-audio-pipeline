# AGENTS.md

> **Bootstrap first.** Before using Game Factory tools in any game, read the [Game Factory Handbook](https://github.com/bilGameForge/game-factory-handbook#readme) and its [agent instructions](https://github.com/bilGameForge/game-factory-handbook/blob/main/AGENTS.md). Use its catalog to select tools, then follow the local setup instructions.

## Engineering skills
This repo uses `swe-skills-2` (`~/.agents/skills` / `.agents/skills`, 85 skills). Start with `using-swe-skills` (`/eng <task>`) to pick 1–3 relevant skills (`planning-with-contracts`, `designing-exhaustive-test-cases`, `layered-verification-gates`, `running-agents-in-cvm`, `using-local-tool-registry`).

## Local Tool Registry & `build-tooling` Discovery
Always discover existing local VMs, sandboxes, and cross-platform build tooling before writing throwaway harnesses:

```bash
# Local tool registry (swe-skills-2)
python3 ~/src/swe-skills-2/scripts/tool-registry.py recommend --task "<task>"
python3 ~/src/swe-skills-2/scripts/tool-registry.py show cvm
python3 ~/src/swe-skills-2/scripts/tool-registry.py show build-tooling
python3 ~/src/swe-skills-2/scripts/tool-registry.py update

# Cross-platform build host & checkout locator
build-tooling probe
build-tooling targets
build-tooling where cvm          # fallback: ~/src/tools/build-tooling/bin/build-tooling
```
- `build-tooling` checkout: `~/src/tools/build-tooling` (`git@github.com:bsommers/build-tooling.git`, `https://github.com/bsommers/build-tooling`)

## `cvm` Sandbox Runner (Local & Remote)
- **Local checkout:** `~/src/ai/projects/cvm` (entrypoint: `~/src/ai/projects/cvm/cvm`)
- **Remote:** `git@github.com:bsommers/cvm.git` (`https://github.com/bsommers/cvm`)
- **If missing locally:** `git clone git@github.com:bsommers/cvm.git ~/src/ai/projects/cvm`
- **Refresh only when clean:** check `git -C ~/src/ai/projects/cvm status -sb` before `pull --ff-only`.
- **Headless sandbox runs:** follow `running-agents-in-cvm` — pass `--dir <project> --out <new-dir> --network <policy>` (and `--budget` for Claude); never point `--out` at the source tree or expose secrets.

## Credentials & Security
- Live Google GenAI/Lyria keys resolve lazily from `GEMINI_API_KEY` / `GOOGLE_API_KEY` env vars, then `AI_AUDIO_CREDENTIALS_FILE`, `$XDG_CONFIG_HOME/audio-build/credentials.toml`, or `~/.config/audio-build/credentials.toml`.
- Never print, log, or commit API keys; never pass `--dir` containing secrets to `cvm`.
- Ask before push, tag, publish, delete, or writes outside this repo.

## Gate Commands
```bash
# fast gate (lint + mypy + smoke + unit)
scripts/verify.sh --quick

# full 8-tier gate (lint, smoke, unit, integration, system, perf, stress, torture, security)
scripts/verify.sh

# coverage, lint & typecheck
.venv/bin/pytest -q -rs --cov=ai_audio_pipeline --cov-branch --cov-fail-under=90 tests/
.venv/bin/ruff check .
.venv/bin/mypy src tests
```
