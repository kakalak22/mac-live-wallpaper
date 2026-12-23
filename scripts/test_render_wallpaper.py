"""Run: python3 scripts/test_render_wallpaper.py  (prints OK). Checks the water effect only moves masked water and rain only shows inside its mask, petals fall from their canopy, fireflies blink over their mask, cloud layers drift only behind the sky mask."""
import math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, str(Path(__file__).parent))
from render_wallpaper import water_field, apply_water, mask_layer, petal_field, draw_petals, firefly_field, draw_fireflies, key_clouds, sky_matte, cloud_layers, draw_clouds, render_args, N, CLOUD_N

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

# Clouds: sheets on the flat blue backdrop, a plain sky over green ground, and a dark pole standing in the sky.
BLUE = (20, 100, 220)
def sheet(boxes, col=(245, 245, 250)):
    s = Image.new('RGB', (640, 360), BLUE)
    for box in boxes: ImageDraw.Draw(s).ellipse(box, fill=col)
    return s
plate_a, plate_b = sheet([(20, 60, 340, 200), (300, 120, 620, 330)]), sheet([(20, 180, 380, 330), (330, 40, 610, 210)])
keyed = key_clouds(plate_a)
assert abs(keyed.shape[1] - 600) < 8 and abs(keyed.shape[0] - 270) < 8, f'trimmed to the clouds: {keyed.shape}'
mid = keyed[70, 160]
assert mid[3] == 255 and mid[:3].min() > 235, f'cloud body is opaque and keeps its colour: {mid}'
assert (keyed[..., :3] <= keyed[..., 3:]).all(), 'premultiplied, so no blue rim'
shade = key_clouds(sheet([(100, 60, 500, 300)], (150, 170, 205)))
assert shade[shade.shape[0] // 2, shade.shape[1] // 2, 3] > 250, 'grey-blue shade inside a cloud is not see-through'
for gold in ((250, 215, 180), (205, 150, 130)):   # soft-edged sunset clouds, bright and shaded
    puff = key_clouds(sheet([(100, 80, 500, 280)], gold).filter(ImageFilter.GaussianBlur(5))).astype(float)
    rim = (puff[..., 3] > 25) & (puff[..., 3] < 230); own = puff[rim][:, :3] / puff[rim][:, 3:] * 255
    assert rim.sum() > 500 and (np.abs(own - gold) < 14).all(), f'the rim keeps the cloud colour, no blue fringe: {np.abs(own - gold).max()}'
glow = np.asarray(plate_a).astype(int); glow[60:-60, 60:-60] += 15
assert key_clouds(Image.fromarray(np.uint8(glow.clip(0, 255))))[-20, 60, 3] == 0, 'a slightly uneven backdrop is not a veil of cloud'
for empty in (BLUE, (90, 90, 90)):
    try: key_clouds(Image.new('RGB', (640, 360), empty)); assert False, 'a sheet without clouds or without the blue backdrop must raise'
    except ValueError: pass

scene = Image.new('RGB', (w, h), (90, 140, 200)); scene.paste((60, 120, 40), (0, h // 2, w, h)); scene.paste((40, 30, 30), (200, 30, 206, h // 2))
cmask = Image.new('L', (w, h)); cmask.paste(255, (0, 0, w, h // 2))   # rough: the pole is inside the white area
matte = sky_matte(scene, cmask, (w, h))[0]
assert matte[20:60, 20:180].min() > .95 and matte[40:80, 202:204].max() < .05, 'sky shows clouds, the pole in front of it does not'
bushy = scene.copy(); bushy.paste((20, 90, 60), (120, 40, 160, 80))   # foliage wrongly left white in the rough mask
assert sky_matte(bushy, cmask, (w, h))[0][45:75, 125:155].max() < .05, 'a clump of leaves is not sky, even deep inside it'
warm = Image.fromarray(np.repeat(np.linspace((120, 90, 160), (255, 170, 90), h // 2).round().astype(np.uint8)[:, None], w, 1))
assert sky_matte(warm.resize((w, h)), Image.new('L', (w, h), 255), (w, h))[0][5:-5].min() > .8, 'a sunset gradient is still sky'
layers = cloud_layers(scene, cmask, plate_a, plate_b, .5, (w, h))
sc = np.asarray(scene); at = lambda i: np.asarray(draw_clouds(scene, i, layers))
assert CLOUD_N % N == 0, 'the other effects still loop inside the longer cloud loop'
assert np.array_equal(at(0), at(CLOUD_N)) and not np.array_equal(at(0), at(N)), 'clouds loop exactly, once per CLOUD_N'
alpha = layers[0][..., 3]
assert alpha.shape[1] == CLOUD_N and .3 < (alpha > 128).mean() < .9, 'a full sky of cloud with blue showing through'
assert (alpha.max(0) > 128).mean() > .97, 'plates overlap: no empty column between them, also where the strip wraps'
# A half-transparent leaf edge keeps its leaf half; the blue half becomes cloud, so no blue halo around trees.
leaf, blue_sky = np.array([60, 120, 40]), np.array([90, 140, 200])
edge = scene.copy(); edge.paste(tuple(int(v) for v in (leaf + blue_sky) // 2), (100, 20, 103, 80))
strip, m, under = cloud_layers(edge, cmask, plate_a, plate_b, .5, (w, h))
white = np.full_like(strip, 255)
got = np.asarray(draw_clouds(edge, 0, (white, m, under)))[50, 101].astype(int)
assert (np.abs(got - (leaf + 255) / 2) < 28).all(), f'leaf edge over a white cloud should be half leaf, half white: {got}'
seen = False
for i in range(0, CLOUD_N, 180):
    f = at(i); seen |= not np.array_equal(f[:80], sc[:80])
    assert np.array_equal(f[h // 2 + 5:], sc[h // 2 + 5:]), 'ground must not change'
    assert (np.abs(f[40:80, 202:204].astype(int) - sc[40:80, 202:204]) < 12).all(), 'clouds pass behind the pole'
assert seen, 'clouds cross the sky'
jump = lambda i: np.abs(at(i).astype(int) - at(i + 1)).mean()
assert jump(CLOUD_N - 1) <= 2 * max(jump(i) for i in range(0, 40)) + .01, 'no jump where the loop closes'
try: sky_matte(scene, Image.new('L', (w, h)), (w, h)); assert False, 'empty mask must raise'
except ValueError: pass
assert render_args(dict(source='a', output='b', preview=True, effects='clouds', horizon=.5, cloud_mask='m.png', rain_mask=None)) == \
    ['--effects', 'clouds', '--horizon', '0.5', '--cloud-mask', 'm.png'], 'the full render repeats the previewed options'

import subprocess
script = str(Path(__file__).parent / 'render_wallpaper.py')
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'petals'], capture_output=True, text=True)
assert r.returncode == 2 and 'petals needs --petal-mask' in r.stderr, r.stderr
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'fireflies'], capture_output=True, text=True)
assert r.returncode == 2 and 'fireflies needs --firefly-mask' in r.stderr, r.stderr
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'clouds'], capture_output=True, text=True)
assert r.returncode == 2 and 'clouds needs --cloud-mask, --cloud-a and --cloud-b' in r.stderr, r.stderr
import tempfile
with tempfile.TemporaryDirectory() as d:   # a worker that cannot start must end the render, not hang it
    for name, im in dict(scene=scene, mask=cmask, b=plate_b, a=Image.new('RGB', (640, 360), (90, 90, 90))).items(): im.save(f'{d}/{name}.png')
    r = subprocess.run([sys.executable, script, 'scene.png', 'o.mp4', '--effects', 'clouds', '--cloud-mask', 'mask.png', '--cloud-a', 'a.png', '--cloud-b', 'b.png'],
                       cwd=d, capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and 'blue backdrop' in r.stderr, r.stderr[-500:]
print('OK')
