"""Run: python3 scripts/test_render_wallpaper.py  (prints OK). Checks the water effect only moves masked water and rain only shows inside its mask."""
import math, sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from render_wallpaper import water_field, apply_water, mask_layer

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
print('OK')
