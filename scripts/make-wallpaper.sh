#!/usr/bin/env bash
# Usage: [EFFECTS=snow,stars] scripts/make-wallpaper.sh "<concept>" <name> [extra crewai-workflow flags, e.g. --dry-run]
# EFFECTS (rain, snow, water, stars, petals, fireflies, clouds) pins the animation; unset, Codex picks from the image.
# Codex (via crewai-workflow capture-only) generates an image and renders a 4K loop;
# when the reviewer verdict is PASS the mp4 is moved into the wallpaper library.
# With clouds the loop is 3 minutes, too long for the Codex time limit: the review covers the preview and this script renders after PASS.
set -euo pipefail

concept=${1:-}; name=${2:-}
[[ -n "$concept" && "$name" =~ ^[a-z0-9][a-z0-9-]*$ ]] || {
  echo "usage: $0 \"<concept>\" <name>   (name: a-z, 0-9, -)" >&2; exit 2; }
shift 2
effects=${EFFECTS:-}
[[ -z "$effects" || "$effects" =~ ^(rain|snow|water|stars|petals|fireflies|clouds)(,(rain|snow|water|stars|petals|fireflies|clouds))*$ ]] || {
  echo "EFFECTS must be a comma list of: rain, snow, water, stars, petals, fireflies, clouds" >&2; exit 2; }
if [[ -n "$effects" ]]; then
  effects_rule="Use exactly \`--effects $effects\`."
  clouds_rule="This task uses \`--effects $effects\`."
else
  effects_rule="Choose \`--effects\` (comma list) from what is actually in source.png: rain (wet/rainy scene), snow (winter), water (a visible water surface; also set horizon), stars (dark night sky only), petals (blossoming trees such as cherry/peach/plum are clearly visible; needs petal-mask.png), fireflies (night or dusk scene with visible grass, bushes or stream banks; never daylight; needs firefly-mask.png), clouds (a daytime or sunset scene with a large open sky; not with stars; follow the cloud steps below). Prefer 1-2 effects."
  clouds_rule="Before drawing, decide from the concept whether to use the \`clouds\` effect (daytime or sunset, large open sky). If not, do not pick it in step 2."
fi

repo=$(cd "$(dirname "$0")/.." && pwd)
workflow=${CREWAI_WORKFLOW_DIR:-$repo/../crewai-workflow}
library=${LIBRARY_DIR:-$HOME/Movies/LiveWallpaper}
dest="$library/$name.mp4"
[[ ! -e "$dest" ]] || { echo "$dest already exists" >&2; exit 2; }

capture="/private/tmp/livewallpaper-$name-$(date +%Y%m%d%H%M%S)"
task="$repo/wallpaper-tasks/$name.md"
mkdir -p "$repo/wallpaper-tasks"
cat > "$task" <<EOF
<!-- crewai-workflow: capture-only -->
# Task: Generate live wallpaper "$name"

## Concept

$concept

## Steps

Work only inside the capture output directory. Do not modify repository files.

1. Use the built-in image generation tool (image_gen) to create ONE cinematic 16:9
   landscape desktop wallpaper matching the concept. Locked camera, no text, no logos,
   no watermark. Copy the generated PNG to \`<capture dir>/source.png\`.
   $clouds_rule
   With \`clouds\`, the clouds are separate images, so source.png must show a completely EMPTY sky: a smooth gradient with
   no clouds, haze streaks, birds or sun disk, even though the concept mentions clouds. Then generate two more images (only with \`clouds\`):
   \`cloud-a.png\` and \`cloud-b.png\`, two different cloudscapes in the same light and scale. Match the structure and painting style of
   ONE example, \`<worktree>/scripts/cloud-refs/day.jpg\` for a blue daytime sky or \`sunset.jpg\` for a warm one (do not open the other,
   its colours would leak in), but draw new arrangements:
   - ONE connected sky, never separate evenly spaced puffs: one or two dominant masses merging with their neighbours, ragged holes where
     the sky shows, thin brushed bridges and shreds between them, small flat rows toward the bottom (perspective to the horizon).
   - It spans nearly the full width and height, thins out to shreds at the left and right ends, and touches no border.
   - Same hand as source.png: painted anime film background, 3-4 clear tones, crisp billowing lit edges, broad soft shadows,
     wispy tails. Not a photograph, no cotton balls, no outlines.
   - Lit like source.png, same sun side. Daytime: pure white lit faces, pale blue-lavender shadows, no pink or cream.
     Sunset: cream and peach with rose shadows, no blue. Shadows stay light.
   - 16:9 on a perfectly flat uniform blue #1464DC backdrop, also inside the holes; no gradient, horizon, sun or text.
2. Look at source.png. $effects_rule
   Estimate \`--horizon\`: the fraction of image height (0.05-0.95) where sky meets ground/water.
   If you use \`water\`: write \`water-mask.png\` (same size as source.png, grayscale): white over the visible
   water surface only, black over everything else (sky, land, beach, piers, boats, rocks, buildings).
   Build it with Python from source.png (e.g. color/region selection plus polygons you draw); it does not
   have to be pixel-perfect, but no solid object may be white.
   If you use \`rain\` in an indoor scene (rain seen through windows): write \`rain-mask.png\` the same way, white over
   window glass / outdoor areas where rain may show, black over the room (walls, furniture, curtains, people).
   Outdoor scenes need no rain mask.
   If you use \`petals\`: write \`petal-mask.png\` the same way, white over the blossom canopies only (not lanterns, roofs, sky
   or tiny far-away trees).
   If you use \`fireflies\`: write \`firefly-mask.png\` the same way, white over grass, bushes and bank vegetation near the
   viewer (not sky, roofs, lanterns or water).
   If you use \`clouds\`: write \`cloud-mask.png\` the same way, white over the open sky right down to the skyline, black over
   everything else. It may be rough around leaves, hair and grass tips: the renderer removes what is not sky-coloured, so let white
   overlap those edges by a few pixels (a black margin leaves a blue halo). Keep blue or pale things, like clothes, fully black.
3. From inside the capture directory (so its \`work/\` folder lands there), run:
   \`python3 <worktree>/scripts/render_wallpaper.py source.png $name.mp4 --preview --effects <list> --horizon <h>\`
   (add \`--water-mask water-mask.png\` when using water), then look at \`work/water-mask-overlay.jpg\` (red = may ripple)
   and fix the mask until only water is red. With \`--rain-mask rain-mask.png\`, check \`work/rain-mask-overlay.jpg\`
   (blue = rain may show) the same way: only window glass / outdoors may be blue. With \`--petal-mask petal-mask.png\`, check
   \`work/petal-mask-overlay.jpg\` (pink = petals start here): only blossom canopies may be pink. With \`--firefly-mask firefly-mask.png\`, check
   \`work/firefly-mask-overlay.jpg\` (lime = fireflies fly here): only grass/bushes may be lime. With \`--cloud-mask cloud-mask.png\`, check
   \`work/cloud-mask-overlay.jpg\` (cyan = where clouds show): all open sky and nothing else may be cyan. Clouds also need
   \`--cloud-a cloud-a.png --cloud-b cloud-b.png\`; if they look like scattered puffs, cut off or badly lit in
   \`work/contact-sheet.jpg\`, redraw that image once. Then run the same command without \`--preview\`.
   With \`clouds\`, do NOT run it without \`--preview\` and skip step 4: the 3-minute video is rendered after the review.
4. Run \`ffprobe -v error -count_frames -show_entries stream=codec_name,width,height,r_frame_rate,nb_read_frames -of json $name.mp4\`
   and save its output as \`ffprobe.json\`.
5. Write \`manifest.json\` with absolute paths:
   \`{"source": ..., "video": ..., "contact_sheet": ..., "loop_validation": ..., "ffprobe": ...}\`,
   plus \`"water_mask"\` and \`"water_mask_overlay"\` when water is used, and \`"rain_mask"\` and
   \`"rain_mask_overlay"\` when a rain mask is used, and \`"petal_mask"\` and \`"petal_mask_overlay"\` when petals are used,
   and \`"firefly_mask"\` and \`"firefly_mask_overlay"\` when fireflies are used, and \`"cloud_mask"\`,
   \`"cloud_mask_overlay"\`, \`"cloud_a"\` and \`"cloud_b"\` when clouds are used (then leave out \`"video"\` and \`"ffprobe"\`).

## Acceptance criteria (reviewer)

- \`video\` is 3840x2160, 30/1 fps, 600 frames, h264 (from ffprobe.json). Only when loop-validation.json lists \`clouds\`: there is
  no video or ffprobe.json yet, which is correct; \`"frames"\` in loop-validation.json is 5400 instead.
- \`work/loop-validation.json\` has \`"period_exact": true\`.
- The contact sheet matches the concept, has no text/watermark and no obvious artifacts.
- The effects in loop-validation.json suit the image (e.g. no water ripples on buildings or ground, no stars over a daytime sky).
- If water is used: loop-validation.json has a \`water_mask\`, and in water-mask-overlay.jpg the red area covers
  water only (no land, beach, pier, boats or buildings).
- If rain is used in an indoor scene: loop-validation.json has a \`rain_mask\`, and in rain-mask-overlay.jpg the blue
  area covers only window glass / outdoors (no walls, furniture or curtains).
- If petals are used: loop-validation.json has a \`petal_mask\`, and in petal-mask-overlay.jpg the pink area covers
  blossom canopies only.
- If fireflies are used: loop-validation.json has a \`firefly_mask\`, and in firefly-mask-overlay.jpg the lime area covers
  grass/bushes only.
- If clouds are used: loop-validation.json has a \`cloud_mask\`, and in cloud-mask-overlay.jpg the cyan area covers
  open sky only (no trees, mountains, roofs, wires, sun or moon). source.png has no clouds of its own. In the contact sheet the
  clouds form one connected sky painted in the scene's own style and light, with no blue rims.
  Clouds drift, so in the contact sheet they normally run out of the frame at the top and sides; that is not a defect.
  Only cloud-a.png and cloud-b.png themselves must have plain backdrop along all four borders.
EOF

py="$workflow/.venv/bin/python"; [[ -x "$py" ]] || py=python3
status=0; log=$(mktemp "${TMPDIR:-/tmp}/make-wallpaper.XXXXXX")
(cd "$repo" && "$py" -m crewai_workflow.cli --task "wallpaper-tasks/$name.md" \
  --implementer codex-cli --max-iterations 1 --capture-output-directory "$capture" "$@") 2>&1 | tee "$log" || status=$?

if (( status != 0 )); then
  echo "Workflow exit $status; nothing moved. Capture (if any): $capture" >&2; exit "$status"
fi
[[ -f "$capture/manifest.json" ]] || exit 0  # dry-run produces no capture
# The workflow exits 0 even when the reviewer says FAIL, so only a PASS verdict lets the video in.
grep -q '^Review Verdict: PASS' "$log" || {
  echo "Review did not PASS; nothing moved. Capture: $capture  Log: $log" >&2; exit 1; }

checks="$capture/work/loop-validation.json"
if "$py" -c 'import json,sys;sys.exit("clouds" not in json.load(open(sys.argv[1]))["effects"])' "$checks"; then
  video="$capture/$name.mp4"
  echo "Review passed; rendering the 3-minute loop (about 15 minutes)..."
  # Repeats exactly the options the reviewed preview was made with.
  (cd "$capture" && python3 - "$repo/scripts/render_wallpaper.py" "$video" "$checks" <<'PY'
import json, subprocess, sys
script, video, checks = sys.argv[1:]
sys.exit(subprocess.run([sys.executable, script, 'source.png', video, *json.load(open(checks))['render_args']]).returncode)
PY
  ) || { echo "Render failed; nothing moved. Capture: $capture" >&2; exit 1; }
  got=$(ffprobe -v error -count_packets -select_streams v -show_entries stream=codec_name,width,height,r_frame_rate,nb_read_packets -of csv=p=0 "$video")
  [[ "$got" == "h264,3840,2160,30/1,5400" ]] || { echo "Unexpected video format '$got'; left at $video" >&2; exit 1; }
else
  video=$("$py" -c 'import json,sys;print(json.load(open(sys.argv[1]))["video"])' "$capture/manifest.json")
  [[ "$(cd "$(dirname "$video")" && pwd -P)" == "$(cd "$capture" && pwd -P)" && -f "$video" ]] || {
    echo "manifest video '$video' is not a file inside $capture" >&2; exit 1; }
fi
mkdir -p "$library"
mv -n "$video" "$dest"
[[ -f "$dest" ]] || { echo "move failed; video left at $video" >&2; exit 1; }
echo "Added $dest"
