# Fireflies effect — design (short)

Approved 2026-12-11.

## Intent
A new `fireflies` effect for `scripts/render_wallpaper.py`: small yellow-green lights that wander slowly and blink over grass, bushes and water edges in night or dusk scenes. It is a drawn-on-top particle effect like `petals`, because pixel warps of the painted image looked like noise (willow wind spike).

## Goals
- Fireflies start on the white pixels of a required `--firefly-mask` (grass, bushes, stream banks). Without a mask they would cover the sky and buildings.
- About 140 fireflies. Nearer ones (random depth factor) are bigger and brighter.
- Motion: each one wanders around its start point on smooth sine paths. There is no falling. Every period divides N=600 frames, so frame 600 equals frame 0 exactly.
- Light: a bright core with a soft halo in warm yellow-green, added with screen blending. Each one blinks on its own rhythm: it glows up, fades, and stays dark for part of its cycle. It does not shine steadily.
- Preview writes `work/firefly-mask-overlay.jpg` (lime = fireflies fly here). `loop-validation.json` gets a `firefly_mask` entry.
- Workflow:
  - `make-wallpaper.sh` accepts `fireflies` in `EFFECTS`.
  - Codex only picks it for night/dusk scenes with grass or bushes, and writes `firefly-mask.png`.
  - The reviewer checks the overlay.
- README lists the effect.

## Non-goals
- No brightness that adapts to the scene.
- No reflections on water.
- No avoiding objects.
- No colour picked from the image (fireflies have one colour).

## Anti-goals
- Fireflies flying over sky, roofs or lanterns far from the mask.
- A visible jump at the loop point.
- Steady dots that read as stars or noise.

## Approaches
1. **Particles drawn on top with a mask (chosen).** Same shape as `petals`: a field function plus a per-frame draw function. It is proven, testable, and loops exactly.
2. Reuse `stars` with a mask. Rejected: stars only twinkle in place, so they do not wander and have no halo.
3. Warp or brighten the source image. Rejected: pixel warps read as noise.

## Left to the builder
Exact counts, sizes, wander amplitudes, blink timing and halo drawing, within the goals above.
