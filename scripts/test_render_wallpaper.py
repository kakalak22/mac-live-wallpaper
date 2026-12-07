"""Run: python3 scripts/test_render_wallpaper.py  (prints OK). Checks water only moves masked water and surf only hits the beach."""
import math, sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from render_wallpaper import water_field, apply_water, shoreline, surf_field, apply_surf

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

narrow = Image.new('L', (1920, 1080)); narrow.paste(255, (0, 540, 1920, 800)); narrow.paste(0, (900, 600, 912, 800))
assert not shoreline(narrow, (1920, 1080))[1][900:912].any(), 'a narrow pier is not shoreline'
short_sea = Image.new('L', (3840, 2160)); short_sea.paste(255, (0, 1100, 3840, 2150))
try: shoreline(short_sea, (3840, 2160)); assert False, 'water ending a few px above the bottom edge is open sea'
except ValueError: pass

import subprocess
script = str(Path(__file__).parent / 'render_wallpaper.py')
r = subprocess.run([sys.executable, script, 'x.png', 'y.mp4', '--effects', 'surf'], capture_output=True, text=True)
assert r.returncode == 2 and 'surf needs --water-mask' in r.stderr, r.stderr
print('OK')
