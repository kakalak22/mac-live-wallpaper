# Surf Effect Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `surf` effect to `scripts/render_wallpaper.py`: waves running up the beach with foam, found automatically from the water mask's shoreline.

**Architecture:** Port the approved spike (`/private/tmp/claude-501/s/719039598537/scratchpad/spike_surf.py`, lines 19–87) into the same pattern `water_field`/`apply_water` already use: a precompute function plus a per-frame apply function. `renderer` applies surf after water and before fog. The CLI, the preview overlay and `make-wallpaper.sh` learn the new effect.

**Tech Stack:** Python 3, numpy, Pillow, ffmpeg (all already used).

**Spec:** `docs/superpowers/specs/2026-12-07-surf-effect-design.md`

## Global Constraints

- Only numpy and Pillow; no new dependencies.
- Video stays 3840x2160, 30 fps, 600 frames, h264. Frame N must equal frame 0.
- `surf` requires `--water-mask`. `surf` may run alone or together with `water`.
- 4 waves per 20 s loop (K = 4). Every size is a fraction of the image height H, so the effect works at any resolution.
- No shoreline found → raise an error with a clear message. Never silently render without waves.
- Work on branch `feat/surf-effect`. Commit as kakalak22. Do not push or merge.

## Review Focus

1. **Pier or rock columns where the water ends higher than the beach** should get no foam. Pinned by the pier column check in Task 1.
2. **An open-sea image whose mask reaches the bottom edge** should fail loudly, not render without waves. Pinned by `ValueError` in Task 1.
3. **Loop seam:** `apply_surf(index=0)` must equal `apply_surf(index=600)`. Pinned in Task 1.
4. **Sky and far-offshore water outside the band** must stay untouched. Pinned in Task 1.
5. **A conservative mask** that misplaces the shore is not caught by tests. The yellow shoreline in the preview overlay (Task 2) plus the reviewer criterion are the guard.

---

### Task 1: Shoreline detection and surf rendering

**Files:**
- Modify: `scripts/render_wallpaper.py` (add functions next to `apply_water`, wire them into `renderer`)
- Test: `scripts/test_render_wallpaper.py` (append; keep the single `print('OK')` at the end)

**Interfaces:**
- Produces:
  - `shoreline(mask: PIL.Image (L), size: tuple[int,int]) -> tuple[np.ndarray, np.ndarray]`: returns `(shore, valid)`, both of length `w`. `shore` is float y per column, from a RANSAC quadratic fit (400 tries, tolerance `0.008*h`, `np.random.default_rng(3)`). `valid` is a bool array: inlier columns, smoothed with a window of `max(3, w//47)` and kept where the smoothed value is > 0.6. Raises `ValueError('no shoreline found in water mask ...')` when fewer than 10% of columns are valid, or when no column has land below its last water row.
  - `surf_field(mask, horizon: float, size=(W,H))`: precomputes band rows, `d`, `scale`, `reach`, foam textures (`np.random.default_rng(7)`) and `valid` as float. Returns an opaque tuple.
  - `apply_surf(a: np.ndarray uint8 HxWx3, index: int, field) -> np.ndarray uint8`: returns a new array. Rows outside the band and columns where `valid` is 0 are unchanged byte-for-byte. Starts with `index %= N`.
  - `renderer(source, effects, horizon, water_mask=None)`: when `'surf' in effects`, it builds `surf_field` once from the mask, fitted like `prepare` fits it, and applies `apply_surf(np.asarray(out), index, field)` right after the water step.

- [ ] **Step 1: Write the failing tests** (append to `scripts/test_render_wallpaper.py`; import `shoreline, surf_field, apply_surf`)

```python
# Surf: water rows 90..119 everywhere, except a pier at x 200..215 where the water stops at row 100.
smask = Image.new('L', (w, h)); smask.paste(255, (0, 90, w, 120)); smask.paste(0, (200, 100, 216, 120))
shore, valid = shoreline(smask, (w, h))
assert valid[50] and abs(shore[50] - 119) < 2, 'beach shoreline found at the mask edge'
assert not valid[207], 'pier column is not shoreline'
sf = surf_field(smask, horizon, (w, h))
frames = [apply_surf(img, i, sf) for i in range(0, 600, 25)]
assert any(not np.array_equal(f[100:135, 40:60], img[100:135, 40:60]) for f in frames), 'surf changes the beach'
assert all(np.array_equal(f[:, 204:212], img[:, 204:212]) for f in frames), 'no surf on the pier'
assert all(np.array_equal(f[:95], img[:95]) for f in frames), 'nothing above the band changes'
assert np.array_equal(apply_surf(img, 0, sf), apply_surf(img, 600, sf)), 'surf loops exactly'
sea = Image.new('L', (w, h)); sea.paste(255, (0, 90, w, h))
try: shoreline(sea, (w, h)); assert False, 'open sea must raise'
except ValueError: pass
```

Band check: the band starts at `shore - 0.09*h` (≈ 103 here) and is clamped to at least the horizon row, so rows `< 95` lie outside it.

- [ ] **Step 2: Run to verify it fails**

Run: `python3 scripts/test_render_wallpaper.py`
Expected: `ImportError: cannot import name 'shoreline'`

- [ ] **Step 3: Implement `shoreline`, `surf_field`, `apply_surf` and the `renderer` hook in `scripts/render_wallpaper.py`**

Port the spike's lines 19–87 into these functions. Replace globals with `size` and module `N`, and draw every random number from local seeded generators so the frames are deterministic. Keep the spike's constants:
- band from −0.09H to +0.07H;
- reach 0.035H, scaled by `shore/H`;
- surge for t < 0.3, then cos² backwash;
- wet −28%;
- water sheet blend 0.25 toward (90,120,150);
- foam 0.85 toward 235;
- offshore breaking line during t ∈ [0.75, 1);
- along-beach offset 0.12·x/W.

Also add `surf` to `EFFECTS` and to the module docstring.

- [ ] **Step 4: Run to verify it passes**

Run: `python3 scripts/test_render_wallpaper.py`
Expected: `OK`

- [ ] **Step 5: Commit**

```bash
git add scripts/render_wallpaper.py scripts/test_render_wallpaper.py
git commit -m "feat: surf effect, waves and foam along the shoreline found in the water mask"
```

### Task 2: CLI, preview shoreline and workflow script

**Files:**
- Modify: `scripts/render_wallpaper.py` (`main`)
- Modify: `scripts/make-wallpaper.sh`
- Modify: `README.md` (only if it lists the effects)
- Test: `scripts/test_render_wallpaper.py`

**Interfaces:**
- Consumes: `shoreline(mask, size)` from Task 1.

- [ ] **Step 1: Write the failing test** (append; run the CLI as a subprocess)

```python
import subprocess
script = str(Path(__file__).parent / 'render_wallpaper.py')
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'surf'], capture_output=True, text=True)
assert r.returncode == 2 and 'surf needs --water-mask' in r.stderr, r.stderr
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 scripts/test_render_wallpaper.py`
Expected: AssertionError, because `surf` is accepted but no mask error is raised (or it fails later on the missing file).

- [ ] **Step 3: Implement in `main`**

- Add `ap.error('surf needs --water-mask')` when `'surf' in effects` and there is no mask.
- Relax the existing check to `'--water-mask needs the water or surf effect'`.
- In `--preview`, when `'surf' in effects`, draw the `valid` part of `shoreline` (at 1920x1080) as a 3 px yellow (255,220,0) line onto `water-mask-overlay.jpg`.
- Add `"surf_shoreline_columns": int(valid.sum())` to loop-validation.json.

- [ ] **Step 4: Update `scripts/make-wallpaper.sh`**

- Change the EFFECTS regex and the error text to include `surf`.
- In the effects rule, add: `surf (a sandy beach where waves meet the sand is clearly visible in the lower part; needs water-mask.png whose lower edge follows the waterline)`.
- Change step 2's "If you use `water`" to "If you use `water` or `surf`".
- In step 3, add that the yellow line in the overlay marks the detected shoreline and must sit on the water/sand edge.
- In the manifest rule, add the mask keys when water or surf is used.
- Add an acceptance line: `If surf is used: in water-mask-overlay.jpg the yellow shoreline sits on the edge between water and beach sand, not out at sea or on a pier.`

- [ ] **Step 5: Verify**

Run: `python3 scripts/test_render_wallpaper.py && bash -n scripts/make-wallpaper.sh && EFFECTS=surf,water bash -c 'source <(sed -n "12,14p" scripts/make-wallpaper.sh) && echo regex-ok'`
Expected: `OK` then `regex-ok`

- [ ] **Step 6: Commit**

```bash
git add scripts/render_wallpaper.py scripts/make-wallpaper.sh scripts/test_render_wallpaper.py README.md
git commit -m "feat: surf in the CLI, preview shoreline overlay and wallpaper workflow"
```

### Task 3: 4K check on the real pier scene (no commit)

- [ ] **Step 1: Preview.** Run from a scratch directory: `python3 <repo>/scripts/render_wallpaper.py /private/tmp/livewallpaper-anime-sea-night-pier-20261207145256/source.png out.mp4 --preview --effects water,stars,surf --horizon 0.542 --water-mask /private/tmp/livewallpaper-anime-sea-night-pier-20261207145256/water-mask.png`. Expected: no assertion error. Look at `work/water-mask-overlay.jpg` to confirm the yellow line is on the beach edge and not on the pier.
- [ ] **Step 2: Full render, timed.** Run the same command without `--preview`, output to `~/Movies/LiveWallpaper/anime-sea-night-pier-surf.mp4`. Record the wall time. Expected: ffprobe reports 3840x2160, 600 frames. If it takes much longer than ~15 min, profile `apply_surf` before finishing.
