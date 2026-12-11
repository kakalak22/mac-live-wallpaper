# Fireflies Effect Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `fireflies` effect: masked, wandering, blinking yellow-green lights in an exactly looping 4K wallpaper.

**Architecture:** This mirrors `petals` in `scripts/render_wallpaper.py`:
- `firefly_field(mask, size)` picks start points on white mask pixels.
- `draw_fireflies(img, index, flies)` draws glowing dots on a black layer and screen-blends it in.
- `renderer` calls it last.
- The CLI, the preview overlay, `make-wallpaper.sh` and the README follow the petal pattern line by line.

**Tech Stack:** Python 3, Pillow, NumPy; bash. Tests: `python3 scripts/test_render_wallpaper.py` (assert script, prints OK).

**Spec:** `docs/superpowers/specs/2026-12-11-fireflies-effect-design.md`

## Global Constraints
- W, H, FPS, N = 3840, 2160, 30, 600. Frame N must equal frame 0 exactly, so every period divides N.
- A firefly starts only on mask pixels > 127. An empty mask raises `ValueError('firefly mask has no white pixels')`.
- One colour for all fireflies: warm yellow-green, about (200,255,110) at full brightness. It is not taken from the image.
- Keep the file's existing compact style. Add no new dependency.

## Review Focus
- Mask at a different aspect ratio from the source: it is cropped with `ImageOps.fit`, the same as the other masks. That is accepted and needs no test.
- A firefly near the frame edge: drawing off-canvas must not crash. Covered by the edge-mask test in Task 1.
- An effect combined with `water` or `rain`: fireflies are drawn last, so they are not rippled. That is accepted.
- Blink must give real darkness. Covered by the "dark phase" test in Task 1.
- Codex picking `fireflies` for a daylight scene. Guarded by the workflow rule text in Task 2.

---

### Task 1: firefly_field + draw_fireflies + renderer hook

**Files:**
- Modify: `scripts/render_wallpaper.py` (docstring, `EFFECTS`, new functions after `draw_petals`, `renderer`)
- Test: `scripts/test_render_wallpaper.py`

**Interfaces:**
- Produces:
  - `firefly_field(mask: Image, size=(W,H)) -> list[dict]`. Each dict has the keys `x0,y0,p,life,on,near,ax,ay,kx,ky,phx,phy,r`.
  - `draw_fireflies(img: Image, index: int, flies: list[dict]) -> Image` (RGB).
  - `renderer(source, effects, horizon, water_mask=None, rain_mask=None, petal_mask=None, firefly_mask=None)`.

Values:
- 140 fireflies, seeded with `np.random.default_rng(13)`.
- Blink `life` is drawn from {100,150,200,300}. The lit fraction `on` is drawn from U(.3,.5), and `p` from U(0,1).
- `near` is drawn from U(.6,1.5).
- Wander amplitudes:
  - `ax` is U(.006,.018)·h·near;
  - `ay` is U(.004,.012)·h·near;
  - `kx` and `ky` are integers from 1 to 3 (cycles per loop);
  - the phases `phx` and `phy` are U(0,2π).
- Core radius `r` is U(.0011,.002)·h·near.

Algorithm, per frame (`index %= N`, `t=2π·index/N`):
- Position:
  - x = x0 + ax·(sin(kx·t+phx) − sin(phx))
  - y = y0 + ay·(sin(ky·t+phy) − sin(phy))
- Blink:
  - pr = (p + index/life) % 1
  - glow = sin(π·pr/on)² when pr < on, else 0
- Drawing, onto a black RGB layer:
  - a halo of 3 concentric ellipses at radii r·6, r·3.5, r·2, with brightness factor ·0.12, ·0.3, ·0.6;
  - then the core ellipse at radius r, at full brightness.
  - Each shape is coloured (200,255,110) · glow · min(1, .55+.35·near).
  - Overlapping shapes combine with `ImageChops.lighter`, or simply by drawing in order from largest to smallest.
- Return `ImageChops.screen(img, layer)`.

- [ ] **Step 1: Write the failing tests**

Add them to `scripts/test_render_wallpaper.py` and extend the import with `firefly_field, draw_fireflies`. Use the existing `w, h` and the 40..120 × 20..60 mask box (`pmask`). Make a dark still image, `dark = Image.new('RGB', (w, h), (10, 12, 20))`.

```python
ff = firefly_field(pmask, (w, h))
assert len(ff) == 140 and all(N % f['life'] == 0 for f in ff), '140 fireflies, blink periods divide N'
assert all(40 <= f['x0'] < 120 and 20 <= f['y0'] < 60 for f in ff), 'every firefly starts on the mask'
d0 = np.asarray(draw_fireflies(dark, 0, ff)); 
assert np.array_equal(d0, np.asarray(draw_fireflies(dark, 600, ff))), 'fireflies loop exactly'
base = np.asarray(dark)
reach = max(f['ax'] + f['r'] * 6 for f in ff) + 2; reach_y = max(f['ay'] + f['r'] * 6 for f in ff) + 2
for i in range(0, 600, 25):
    fr = np.asarray(draw_fireflies(dark, i, ff))
    assert np.array_equal(fr[:int(20 - reach_y)], base[:int(20 - reach_y)]), 'nothing far above the mask'
    assert np.array_equal(fr[:, int(120 + reach):], base[:, int(120 + reach):]), 'nothing far right of the mask'
assert any(not np.array_equal(np.asarray(draw_fireflies(dark, i, ff)), base) for i in range(0, 600, 25)), 'fireflies light up'
lit = np.asarray(draw_fireflies(dark, 0, ff)).astype(int) - base
assert (lit[..., 1] >= lit[..., 2]).all(), 'yellow-green, not blue'
# Dark phase: one firefly with pr inside its dark part changes nothing.
one = [dict(ff[0], p=.9, on=.4, life=100)]
assert np.array_equal(np.asarray(draw_fireflies(dark, 0, one)), base), 'a firefly is dark for part of its blink'
# Edge: a mask touching the frame corner draws without error.
edge = Image.new('L', (w, h)); ImageDraw.Draw(edge).rectangle((0, 0, 3, 3), fill=255)
draw_fireflies(dark, 7, firefly_field(edge, (w, h)))
try: firefly_field(Image.new('L', (w, h)), (w, h)); assert False, 'empty mask must raise'
except ValueError: pass
```

(If `ImageDraw` is not imported in the test file yet, add it to the PIL import.)

- [ ] **Step 2: Run, expect FAIL**

Run: `python3 scripts/test_render_wallpaper.py`
Expected: ImportError, `cannot import name 'firefly_field'`.

- [ ] **Step 3: Implement**

Write `firefly_field` and `draw_fireflies` with the values above. Then:
- add `'fireflies'` to `EFFECTS`;
- add a docstring line: "Fireflies wander and blink over the grass/bushes marked by --firefly-mask (white).";
- in `renderer`, add the `firefly_mask` parameter, build `flies` when `'fireflies' in effects`, and apply `draw_fireflies` to the frame after petals.

- [ ] **Step 4: Run, expect PASS**

Run: `python3 scripts/test_render_wallpaper.py`
Expected: `OK`.

- [ ] **Step 5: Commit**

```bash
git add scripts/render_wallpaper.py scripts/test_render_wallpaper.py
git commit -m "feat: fireflies effect, glowing lights wander and blink over the firefly mask"
```

### Task 2: CLI, preview overlay, workflow, README

**Files:**
- Modify: `scripts/render_wallpaper.py` (`main`)
- Modify: `scripts/make-wallpaper.sh`
- Modify: `README.md:38`
- Test: `scripts/test_render_wallpaper.py`

**Interfaces:**
- Consumes: the `renderer(..., firefly_mask=...)` signature from Task 1.

- [ ] **Step 1: Write the failing test**

Add it next to the petals CLI test:

```python
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'fireflies'], capture_output=True, text=True)
assert r.returncode == 2 and 'fireflies needs --firefly-mask' in r.stderr, r.stderr
```

- [ ] **Step 2: Run, expect FAIL**

Run: `python3 scripts/test_render_wallpaper.py`
Expected: AssertionError. The renderer gets further than argument parsing and fails on the missing source instead.

- [ ] **Step 3: Implement**

`main`:
- Add `--firefly-mask` with help "PNG same framing as source; white = grass/bushes where fireflies fly".
- Add the errors `'fireflies needs --firefly-mask'`, `'--firefly-mask needs the fireflies effect'` and `f'no such file: {args.firefly_mask}'`.
- Pass the mask to `renderer`.
- In preview, write `work/firefly-mask-overlay.jpg` blended with lime (180,255,0), using the same code shape as the petal overlay.
- Add `'firefly_mask': args.firefly_mask` to loop-validation.json.

`make-wallpaper.sh`, following each petals line:
- **EFFECTS regex and error text:** add `fireflies`.
- **Header comment:** add `fireflies`.
- **Choose rule:** add "fireflies (night or dusk scene with visible grass, bushes or stream banks; never daylight; needs firefly-mask.png)".
- **Step 2:** "If you use `fireflies`: write `firefly-mask.png` the same way, white over grass, bushes and bank vegetation near the viewer (not sky, roofs, lanterns or water)".
- **Step 3:** "With `--firefly-mask firefly-mask.png`, check `work/firefly-mask-overlay.jpg` (lime = fireflies fly here): only grass/bushes may be lime."
- **Manifest:** `"firefly_mask"` and `"firefly_mask_overlay"` when fireflies are used.
- **Acceptance:** "If fireflies are used: loop-validation.json has a `firefly_mask`, and in firefly-mask-overlay.jpg the lime area covers grass/bushes only."

README: add `fireflies` (đom đóm lập loè trên cỏ/bụi cây cảnh đêm, cần mask) to the effects line.

- [ ] **Step 4: Run, expect PASS**

Run: `python3 scripts/test_render_wallpaper.py && bash -n scripts/make-wallpaper.sh && EFFECTS=bogus scripts/make-wallpaper.sh x y; echo $?`
Expected:
- `OK`;
- no syntax error;
- `EFFECTS must be a comma list of: rain, snow, water, stars, petals, fireflies`;
- exit code `2`.

- [ ] **Step 5: Smoke render**

Use any library source image and a hand-made mask over its lower third, in the scratchpad. Run `--preview --effects fireflies --firefly-mask`. Then look at `work/preview-300.jpg` and the overlay.
Expected: `period_exact` is true, and glowing dots are visible over the masked area only.

- [ ] **Step 6: Commit**

```bash
git add scripts/render_wallpaper.py scripts/test_render_wallpaper.py scripts/make-wallpaper.sh README.md
git commit -m "feat: fireflies in the CLI, preview mask overlay and wallpaper workflow"
```
