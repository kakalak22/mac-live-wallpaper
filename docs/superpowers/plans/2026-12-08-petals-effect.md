# Petals Effect Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `petals` effect to `scripts/render_wallpaper.py`. Petals fall from blossom canopies marked by `--petal-mask`, in the colour of those blossoms.

**Architecture:** Port the approved spike (`/private/tmp/claude-501/s/719039598537/scratchpad/spike_petals.py`, lines 24–55) into the module, following the `water_field`/`apply_water` pattern: `petal_field` precomputes the petals once and `draw_petals` draws one frame. `renderer` draws petals last, after the screen overlay. The CLI, the preview overlay and `make-wallpaper.sh` learn the new effect and mask.

**Tech Stack:** Python 3, numpy, Pillow, ffmpeg (all already used).

**Spec:** `docs/superpowers/specs/2026-12-08-petals-effect-design.md`

## Global Constraints

- Only numpy and Pillow; no new dependencies.
- Video stays 3840x2160, 30 fps, 600 frames, h264. Frame N must equal frame 0.
- `petals` requires `--petal-mask` (white = blossom canopy). `--petal-mask` requires `petals`.
- 260 petals. Every life is in {200, 300, 600}, so it divides N = 600.
- Sizes are fractions of the image height. The spike's 1080p pixel values ÷ 1080 give:
  - flutter 0.0074–0.02 H, size 0.002–0.0033 H;
  - drift 0.25–0.55 W, fall 0.25–0.5 H, both × near × life/600;
  - near 0.5–1.6.
- Work on branch `feat/petals-effect`. Commit as kakalak22. Do not push or merge.

## Review Focus

1. **Petals spawning outside the canopy** (lanterns, roofs). Pinned by the "every petal starts on a white mask pixel" test in Task 1.
2. **Petals drawn above the canopy.** They fall and must never appear more than a petal length above the top of the mask. Pinned in Task 1.
3. **Loop seam.** Pinned by `draw_petals(img, 0, f) == draw_petals(img, 600, f)` in Task 1.
4. **Wrong colour on non-pink blossoms.** A white blossom mask must give near-white petals. Pinned in Task 1.
5. **Empty or all-black mask** must raise a clear `ValueError`, not crash in `rng.integers(0)`. Pinned in Task 1.

---

### Task 1: Petal field and drawing

**Files:**
- Modify: `scripts/render_wallpaper.py`. Add the functions after `mask_layer`, then wire them into `renderer`, `EFFECTS` and the docstring.
- Test: `scripts/test_render_wallpaper.py`. Append; keep the single `print('OK')` at the end.

**Interfaces:**
- Produces:
  - `petal_field(source: PIL.Image (RGB), mask: PIL.Image (L), size: tuple[int,int]) -> list[dict]`:
    - Both images are fitted to `size` with `ImageOps.fit`.
    - Spawn points are pixels where `mask > 127`. Raise `ValueError('petal mask has no white (blossom) pixels')` when there are none.
    - Base colour is the per-channel median of the brighter half (by luma) of source pixels under the mask. Each petal multiplies it by `rng.uniform(.9, 1.1)` and clips to 255.
    - Use `np.random.default_rng(11)`.
    - Each dict has the spike's keys: `x0 y0 p life near drift fall flut fk ph spin size col`. Scale `drift`, `fall`, `flut` and `size` per Global Constraints.
  - `draw_petals(img: PIL.Image (RGB), index: int, petals: list[dict]) -> PIL.Image (RGB)`:
    - Spike's `draw_petals` body, with `index %= N` first.
    - Alpha 230 × fade; fade = `min(1, pr/.08, (1-pr)/.25)`.
  - `renderer(source, effects, horizon, water_mask=None, rain_mask=None, petal_mask=None)`: when `'petals' in effects`, build the field once and return `draw_petals(ImageChops.screen(out, overlay), index, field)`.

- [ ] **Step 1: Write the failing tests** (append; import `petal_field, draw_petals`)

```python
# Petals: canopy = white block at x 40..120, y 20..60 in a 320x180 image.
canopy = Image.new('RGB', (w, h), (20, 20, 40)); canopy.paste((250, 160, 200), (40, 20, 120, 60))
pmask = Image.new('L', (w, h)); pmask.paste(255, (40, 20, 120, 60))
pf = petal_field(canopy, pmask, (w, h))
assert len(pf) == 260 and all(N % q['life'] == 0 for q in pf), '260 petals, lives divide N'
assert all(40 <= q['x0'] < 120 and 20 <= q['y0'] < 60 for q in pf), 'every petal starts on a white mask pixel'
r_, g_, b_ = np.median([q['col'] for q in pf], axis=0)
assert r_ > g_ + 40 and b_ > g_, 'pink blossoms give pink petals'
still = Image.fromarray(img)
assert np.array_equal(np.asarray(draw_petals(still, 0, pf)), np.asarray(draw_petals(still, 600, pf))), 'petals loop exactly'
for i in range(0, 600, 20):
    assert np.array_equal(np.asarray(draw_petals(still, i, pf))[:12], img[:12]), 'no petal above the canopy'
assert any(not np.array_equal(np.asarray(draw_petals(still, i, pf))[60:], img[60:]) for i in range(0, 600, 20)), 'petals fall below the canopy'
white = Image.new('RGB', (w, h), (20, 20, 40)); white.paste((245, 245, 240), (40, 20, 120, 60))
assert min(np.median([q['col'] for q in petal_field(white, pmask, (w, h))], axis=0)) > 200, 'white blossoms give white petals'
try: petal_field(canopy, Image.new('L', (w, h)), (w, h)); assert False, 'empty mask must raise'
except ValueError: pass
```

(`N` comes from `render_wallpaper`; import it too. Row 12 sits 8 px above the canopy top, more than the largest petal half-length at h = 180.)

- [ ] **Step 2: Run to verify it fails**

Run: `python3 scripts/test_render_wallpaper.py`
Expected: `ImportError: cannot import name 'petal_field'`

- [ ] **Step 3: Implement `petal_field`, `draw_petals` and the `renderer` hook.** Add `petals` to `EFFECTS`. Add a docstring line: "Petals fall from the blossom canopies marked by --petal-mask (white), in the blossoms' own colour."

- [ ] **Step 4: Run to verify it passes**

Run: `python3 scripts/test_render_wallpaper.py`
Expected: `OK`

- [ ] **Step 5: Commit**

```bash
git add scripts/render_wallpaper.py scripts/test_render_wallpaper.py
git commit -m "feat: petals effect, blossoms fall from the canopy marked by the petal mask"
```

### Task 2: CLI, preview overlay, workflow script

**Files:**
- Modify: `scripts/render_wallpaper.py` (`main`)
- Modify: `scripts/make-wallpaper.sh`
- Modify: `README.md` (the "Hiệu ứng" line)
- Test: `scripts/test_render_wallpaper.py`

**Interfaces:**
- Consumes: `renderer(..., petal_mask=...)` from Task 1.

- [ ] **Step 1: Write the failing test** (append; run the CLI as a subprocess)

```python
import subprocess
script = str(Path(__file__).parent / 'render_wallpaper.py')
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'petals'], capture_output=True, text=True)
assert r.returncode == 2 and 'petals needs --petal-mask' in r.stderr, r.stderr
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 scripts/test_render_wallpaper.py`
Expected: AssertionError (the CLI fails later, on the missing source file).

- [ ] **Step 3: Implement in `main`**

- Add `--petal-mask` with help `PNG same framing as source; white = blossom canopy where petals start`.
- Add these errors:
  - `petals needs --petal-mask`;
  - `--petal-mask needs the petals effect`;
  - `no such file: ...`.
- Pass `petal_mask` to `renderer`.
- In `--preview`, write `work/petal-mask-overlay.jpg` the same way as the rain overlay, tinted (255,80,170).
- Add `'petal_mask': args.petal_mask` to loop-validation.json.

- [ ] **Step 4: Update `scripts/make-wallpaper.sh`**

- Add `petals` to the EFFECTS regex (both groups), the error text and the header comment.
- Effects rule: add `petals (blossoming trees such as cherry/peach/plum are clearly visible; needs petal-mask.png)`.
- Step 2: add `If you use \`petals\`: write \`petal-mask.png\` the same way, white over the blossom canopies only (not lanterns, roofs, sky or tiny far-away trees).`
- Step 3: add `--petal-mask petal-mask.png` and `check \`work/petal-mask-overlay.jpg\` (pink = petals start here): only blossom canopies may be pink`.
- Manifest: add `"petal_mask"` and `"petal_mask_overlay"` when petals are used.
- Acceptance: `If petals are used: loop-validation.json has a \`petal_mask\`, and in petal-mask-overlay.jpg the pink area covers blossom canopies only.`
- README: add `petals` to the effects line, as `` `petals` (cánh hoa rơi từ cây đang nở hoa, cần mask tán hoa) ``.

- [ ] **Step 5: Verify**

Run: `python3 scripts/test_render_wallpaper.py && bash -n scripts/make-wallpaper.sh && grep -c petals scripts/make-wallpaper.sh`
Expected: `OK`, then a count ≥ 6.

- [ ] **Step 6: Commit**

```bash
git add scripts/render_wallpaper.py scripts/make-wallpaper.sh scripts/test_render_wallpaper.py README.md
git commit -m "feat: petals in the CLI, preview mask overlay and wallpaper workflow"
```

### Task 3: 4K lantern-river-night with petals (no commit)

- [ ] **Step 1: Petal mask.** Write `petal-mask.png` into a scratch directory from `/private/tmp/livewallpaper-lantern-river-night-20261208110230/source.png`, using the spike's pink and density rule (spike lines 17–20) at the source size.
- [ ] **Step 2: Preview** from the scratch directory, adding the lantern capture's water mask:

  `python3 <repo>/scripts/render_wallpaper.py <C>/source.png lantern-river-night.mp4 --preview --effects water,petals --horizon 0.6 --water-mask <C>/water-mask.png --petal-mask petal-mask.png`

  Expected: no assertion error. `work/petal-mask-overlay.jpg` shows pink on the two cherry trees only.
- [ ] **Step 3: Full render** with the same command minus `--preview`. Expected: ffprobe reports h264 3840x2160, 600 frames. Move the old `~/Movies/LiveWallpaper/lantern-river-night.mp4` to `~/.Trash/lantern-river-night-nopetals.mp4`, then move the new file into the library.
