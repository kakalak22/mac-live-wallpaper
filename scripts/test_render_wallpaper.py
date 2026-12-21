"""Run: python3 scripts/test_render_wallpaper.py  (prints OK). Checks the water effect only moves masked water and rain only shows inside its mask, petals fall from their canopy, fireflies blink over their mask, painted clouds drift only in the sky."""
import math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
from render_wallpaper import water_field, apply_water, mask_layer, petal_field, draw_petals, firefly_field, draw_fireflies, cloud_field, drift_clouds, N

w, h, horizon = 320, 180, .5
img = np.zeros((h, w, 3), np.uint8)
img[:, :, 2] = 200                                               # blue sea
img[(np.arange(h) % 6 < 3)] = (0, 90, 255)                      # stripes so ripples change pixels
img[:, w // 2:] = (210, 180, 120)                               # sand on the right half
img[(np.arange(h) % 6 < 3), w // 2:] = (180, 150, 90)         # striped sand, so moving it would show
mask = Image.new('L', (w, h)); mask.paste(255, (0, h // 2, w // 2, h))  # water = left half below horizon

field = water_field(horizon, mask, (w, h))
moved = apply_water(img, 2 * math.pi * 37 / 600, field)
yh = int(horizon * h)
water, sand = (slice(yh + 10, h), slice(0, w // 2 - 20)), (slice(yh, h), slice(w // 2 + 20, w))
assert not np.array_equal(moved[water], img[water]), 'water should ripple'
assert np.array_equal(moved[sand], img[sand]), 'sand outside the mask must not move'
assert np.array_equal(moved[:yh], img[:yh]), 'sky must not move'
no_mask = apply_water(img, 2 * math.pi * 37 / 600, water_field(horizon, None, (w, h)))
assert not np.array_equal(no_mask[sand], img[sand]), 'without a mask everything below the horizon ripples (old behaviour)'

rain = Image.new('RGB', (w, h), (200, 200, 255))
rmask = Image.new('L', (w, h)); rmask.paste(255, (w // 2, 0, w, h))   # rain only on the right half (the window)
shown = np.asarray(mask_layer(rain, rmask))
assert not shown[:, :w // 2 - 10].any(), 'no rain outside the mask'
assert (shown[:, w // 2 + 10:] == (200, 200, 255)).all(), 'rain unchanged inside the mask'
assert mask_layer(rain, None) is rain, 'no mask: rain everywhere (old behaviour)'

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

# A petal shows up at its branch, not off to the side: big flutter, no drift, seen when it is fully faded in (pr = .08).
one = [dict(x0=160, y0=40, p=.08, life=600, near=1, drift=0, fall=30, flut=40, fk=1, ph=math.pi / 2, spin=2, size=2, col=(255, 255, 255))]
cols = np.nonzero(np.abs(np.asarray(draw_petals(still, 0, one)).astype(int) - img).sum(axis=(0, 2)))[0]
assert len(cols) and abs(cols.mean() - 160) < 8, f'petal appears beside its branch: {cols}'

# Fireflies: same mask box, on a dark still image.
dark = Image.new('RGB', (w, h), (10, 12, 20)); base = np.asarray(dark)
ff = firefly_field(pmask, (w, h))
assert len(ff) == 140 and all(N % f['life'] == 0 for f in ff), '140 fireflies, blink periods divide N'
assert all(40 <= f['x0'] < 120 and 20 <= f['y0'] < 60 for f in ff), 'every firefly starts on the mask'
assert np.array_equal(np.asarray(draw_fireflies(dark, 0, ff)), np.asarray(draw_fireflies(dark, 600, ff))), 'fireflies loop exactly'
reach = max(f['ax'] + f['r'] * 6 for f in ff) + 2; reach_y = max(f['ay'] + f['r'] * 6 for f in ff) + 2
for i in range(0, 600, 25):
    fr = np.asarray(draw_fireflies(dark, i, ff))
    assert np.array_equal(fr[:int(20 - reach_y)], base[:int(20 - reach_y)]), 'nothing far above the mask'
    assert np.array_equal(fr[:, int(120 + reach):], base[:, int(120 + reach):]), 'nothing far right of the mask'
assert any(not np.array_equal(np.asarray(draw_fireflies(dark, i, ff)), base) for i in range(0, 600, 25)), 'fireflies light up'
lit = np.asarray(draw_fireflies(dark, 0, ff)).astype(int) - base
assert (lit[..., 1] >= lit[..., 2]).all(), 'yellow-green, not blue'
dim = [dict(ff[0], p=.9, on=.4, life=100)]   # pr = .9 is past its lit part
assert np.array_equal(np.asarray(draw_fireflies(dark, 0, dim)), base), 'a firefly is dark for part of its blink'
edge = Image.new('L', (w, h)); ImageDraw.Draw(edge).rectangle((0, 0, 3, 3), fill=255)
draw_fireflies(dark, 7, firefly_field(edge, (w, h)))   # off-canvas glow must not crash
# A barely-lit neighbour drawn after a bright firefly must not black out its core.
fly = lambda x, p: dict(x0=x, y0=90, p=p, life=100, on=.4, near=1, ax=0, ay=0, kx=1, ky=1, phx=0, phy=0, r=3)
alone = np.asarray(draw_fireflies(dark, 0, [fly(160, .2)]))[90, 160]
assert np.array_equal(np.asarray(draw_fireflies(dark, 0, [fly(160, .2), fly(170, .01)]))[90, 160], alone), 'neighbour halo hides a lit core'
try: firefly_field(Image.new('L', (w, h)), (w, h)); assert False, 'empty mask must raise'
except ValueError: pass

# Clouds: vertical stripes so a sideways drift changes pixels; sky = top half.
striped = np.zeros((h, w, 3), np.uint8); striped[:, np.arange(w) % 10 < 5] = (230, 230, 240)
skyimg = Image.fromarray(striped)
cmask = Image.new('L', (w, h)); cmask.paste(255, (0, 0, w, h // 2))
cm = cloud_field(cmask, (w, h))
assert np.array_equal(np.asarray(drift_clouds(skyimg, 0, cm)), np.asarray(drift_clouds(skyimg, N, cm))), 'clouds loop exactly'
for i in (0, 150, 300, 450):
    assert np.array_equal(np.asarray(drift_clouds(skyimg, i, cm))[h // 2 + 20:], striped[h // 2 + 20:]), 'ground outside the sky mask must not move'
assert not np.array_equal(np.asarray(drift_clouds(skyimg, 0, cm))[:h // 2 - 20], np.asarray(drift_clouds(skyimg, 150, cm))[:h // 2 - 20]), 'sky drifts'
flat = Image.new('RGB', (w, h), (90, 140, 200))
assert (np.abs(np.asarray(drift_clouds(flat, 77, cm)).astype(int) - (90, 140, 200)) <= 1).all(), 'a plain sky keeps its colour (crossfade weights sum to 1)'
try: cloud_field(Image.new('L', (w, h)), (w, h)); assert False, 'empty mask must raise'
except ValueError: pass

import subprocess
script = str(Path(__file__).parent / 'render_wallpaper.py')
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'petals'], capture_output=True, text=True)
assert r.returncode == 2 and 'petals needs --petal-mask' in r.stderr, r.stderr
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'fireflies'], capture_output=True, text=True)
assert r.returncode == 2 and 'fireflies needs --firefly-mask' in r.stderr, r.stderr
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'clouds'], capture_output=True, text=True)
assert r.returncode == 2 and 'clouds needs --cloud-mask' in r.stderr, r.stderr
print('OK')
