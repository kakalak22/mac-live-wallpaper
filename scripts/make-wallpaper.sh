#!/usr/bin/env bash
# Usage: [EFFECTS=snow,stars] scripts/make-wallpaper.sh "<concept>" <name> [extra crewai-workflow flags, e.g. --dry-run]
# EFFECTS (rain, snow, water, stars, surf) pins the animation; unset, Codex picks from the image.
# Codex (via crewai-workflow capture-only) generates an image and renders a 4K loop;
# on a PASSED review the mp4 is moved into the wallpaper library.
set -euo pipefail

concept=${1:-}; name=${2:-}
[[ -n "$concept" && "$name" =~ ^[a-z0-9][a-z0-9-]*$ ]] || {
  echo "usage: $0 \"<concept>\" <name>   (name: a-z, 0-9, -)" >&2; exit 2; }
shift 2
effects=${EFFECTS:-}
[[ -z "$effects" || "$effects" =~ ^(rain|snow|water|stars|surf)(,(rain|snow|water|stars|surf))*$ ]] || {
  echo "EFFECTS must be a comma list of: rain, snow, water, stars, surf" >&2; exit 2; }
if [[ -n "$effects" ]]; then
  effects_rule="Use exactly \`--effects $effects\`."
else
  effects_rule="Choose \`--effects\` (comma list) from what is actually in source.png: rain (wet/rainy scene), snow (winter), water (a visible water surface; also set horizon), stars (dark night sky only), surf (a sandy beach where waves meet the sand is clearly visible in the lower part; needs water-mask.png whose lower edge follows the waterline). Prefer 1-2 effects."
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
2. Look at source.png. $effects_rule
   Estimate \`--horizon\`: the fraction of image height (0.05-0.95) where sky meets ground/water.
   If you use \`water\` or \`surf\`: write \`water-mask.png\` (same size as source.png, grayscale): white over the visible
   water surface only, black over everything else (sky, land, beach, piers, boats, rocks, buildings).
   Build it with Python from source.png (e.g. color/region selection plus polygons you draw); it does not
   have to be pixel-perfect, but no solid object may be white.
3. From inside the capture directory (so its \`work/\` folder lands there), run:
   \`python3 <worktree>/scripts/render_wallpaper.py source.png $name.mp4 --preview --effects <list> --horizon <h>\`
   (add \`--water-mask water-mask.png\` when using water or surf), then look at \`work/water-mask-overlay.jpg\` (red = may ripple)
   and fix the mask until only water is red. With surf, the yellow line marks the detected shoreline and must sit on the
   water/sand edge; if it does not (or render_wallpaper reports no shoreline), fix the mask's lower edge or drop surf. Then run the same command without \`--preview\`.
4. Run \`ffprobe -v error -count_frames -show_entries stream=codec_name,width,height,r_frame_rate,nb_read_frames -of json $name.mp4\`
   and save its output as \`ffprobe.json\`.
5. Write \`manifest.json\` with absolute paths:
   \`{"source": ..., "video": ..., "contact_sheet": ..., "loop_validation": ..., "ffprobe": ...}\`,
   plus \`"water_mask"\` and \`"water_mask_overlay"\` when water or surf is used.

## Acceptance criteria (reviewer)

- \`video\` is 3840x2160, 30/1 fps, 600 frames, h264 (from ffprobe.json).
- \`work/loop-validation.json\` has \`"period_exact": true\`.
- The contact sheet matches the concept, has no text/watermark and no obvious artifacts.
- The effects in loop-validation.json suit the image (e.g. no water ripples on buildings or ground, no stars over a daytime sky).
- If water is used: loop-validation.json has a \`water_mask\`, and in water-mask-overlay.jpg the red area covers
  water only (no land, beach, pier, boats or buildings).
- If surf is used: in water-mask-overlay.jpg the yellow shoreline sits on the edge between water and beach sand,
  not out at sea or on a pier.
EOF

py="$workflow/.venv/bin/python"; [[ -x "$py" ]] || py=python3
status=0
(cd "$repo" && "$py" -m crewai_workflow.cli --task "wallpaper-tasks/$name.md" \
  --implementer codex-cli --max-iterations 1 --capture-output-directory "$capture" "$@") || status=$?

if (( status != 0 )); then
  echo "Workflow exit $status; nothing moved. Capture (if any): $capture" >&2; exit "$status"
fi
[[ -f "$capture/manifest.json" ]] || exit 0  # dry-run produces no capture

video=$("$py" -c 'import json,sys;print(json.load(open(sys.argv[1]))["video"])' "$capture/manifest.json")
[[ "$(cd "$(dirname "$video")" && pwd -P)" == "$(cd "$capture" && pwd -P)" && -f "$video" ]] || {
  echo "manifest video '$video' is not a file inside $capture" >&2; exit 1; }
mkdir -p "$library"
mv -n "$video" "$dest"
[[ -f "$dest" ]] || { echo "move failed; video left at $video" >&2; exit 1; }
echo "Added $dest"
