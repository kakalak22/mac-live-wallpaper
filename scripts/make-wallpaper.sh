#!/usr/bin/env bash
# Usage: scripts/make-wallpaper.sh "<concept>" <name> [extra crewai-workflow flags, e.g. --dry-run]
# Codex (via crewai-workflow capture-only) generates an image and renders a 4K loop;
# on a PASSED review the mp4 is moved into the wallpaper library.
set -euo pipefail

concept=${1:-}; name=${2:-}
[[ -n "$concept" && "$name" =~ ^[a-z0-9][a-z0-9-]*$ ]] || {
  echo "usage: $0 \"<concept>\" <name>   (name: a-z, 0-9, -)" >&2; exit 2; }
shift 2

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
2. From inside the capture directory (so its \`work/\` folder lands there), run:
   \`python3 <worktree>/scripts/render_wallpaper.py source.png $name.mp4 --preview\`
   then the same command without \`--preview\`.
3. Run \`ffprobe -v error -count_frames -show_entries stream=codec_name,width,height,r_frame_rate,nb_read_frames -of json $name.mp4\`
   and save its output as \`ffprobe.json\`.
4. Write \`manifest.json\` with absolute paths:
   \`{"source": ..., "video": ..., "contact_sheet": ..., "loop_validation": ..., "ffprobe": ...}\`.

## Acceptance criteria (reviewer)

- \`video\` is 3840x2160, 30/1 fps, 600 frames, h264 (from ffprobe.json).
- \`work/loop-validation.json\` has \`"period_exact": true\`.
- The contact sheet matches the concept, has no text/watermark and no obvious artifacts.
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
