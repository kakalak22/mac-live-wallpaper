# crewAI wallpaper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use `- [ ]`.

**Goal:** `scripts/make-wallpaper.sh "<concept>" <name>` → reviewed 4K loop in `~/Movies/LiveWallpaper/<name>.mp4`.
**Architecture:** Shell wrapper writes a capture-only task, runs crewai-workflow with Codex implementer, moves the mp4 on exit 0.
**Tech Stack:** bash, crewai-workflow (`python -m crewai_workflow.cli`), Codex CLI image_gen, Python numpy/PIL + ffmpeg.
**Spec:** `docs/superpowers/specs/2026-12-06-crewai-wallpaper-design.md`

## Global Constraints
- Output 3840×2160, 30 fps, 600 frames, seamless loop (unchanged `render_wallpaper.py`).
- Capture dir must be absent and under `/private/tmp`.
- Never overwrite an existing `~/Movies/LiveWallpaper/<name>.mp4`.

## Review Focus
- Name with `/`, spaces or `..` → rejected before anything runs.
- Name already in library → rejected before spending quota.
- Workflow exit ≠ 0 → nothing moved, capture path printed.
- Repo dirty (e.g. untracked fixtures, `.agent-worktrees/`) → would block every run; ignore/commit.
- Manifest missing the mp4 → nothing moved.

---

### Task 1: Repo prep
**Files:** Create `scripts/render_wallpaper.py` (verbatim copy), `.crewai-workflow.toml`; Modify `.gitignore` (+`wallpaper-tasks/`, `.agent-worktrees/`, `.agent-runs/`); commit `Sources/SelfCheck/Fixtures/`.
- [ ] `swift run SelfCheck` passes; `git status --porcelain` empty after commit.

### Task 2: `scripts/make-wallpaper.sh`
**Interfaces:** `make-wallpaper.sh "<concept>" <name>`; env `CREWAI_WORKFLOW_DIR` (default `../crewai-workflow`), `LIBRARY_DIR` (default `~/Movies/LiveWallpaper`).
Task requires manifest `manifest.json` with key `"video"` = absolute mp4 path inside capture dir.
- [ ] Self-check: `scripts/make-wallpaper.sh "x" ../bad` exits 2; existing name exits 2; `--dry-run` passes through to the workflow and succeeds.
- [ ] One real run produces a playable mp4 in the library.
- [ ] Commit.
