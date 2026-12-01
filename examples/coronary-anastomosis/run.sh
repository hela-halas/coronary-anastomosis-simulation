#!/usr/bin/env bash
set -euo pipefail

example_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
action="${1:-help}"
case "$action" in
  record|validate|view|view-native|capture|export) shift ;;
  help|-h|--help)
    cat <<'USAGE'
Usage: run.sh {record|validate|view|view-native|capture|export} [options]

record     Generate vessel meshes, Newton recordings and measurement JSON
validate   Record all cases plus three nominal checks and evaluate acceptance
view       Open the interactive Isaac Sim viewer using existing recordings
view-native  Open the same exercise in the Newton OpenGL viewer
capture    Test viewer controls and export viewport screenshots and replay
           Pass --offscreen to capture without X11.
export     Render geometric previews and an MP4 without Kit or X11.

I4H_ANASTOMOSIS_OUTPUT selects an output folder (default: runs/latest).
I4H_DOCKER_IMAGE selects the installed image (default: i4h-workflows:full).
Pass --preset nominal|mismatch|gap|narrowing to record one case.
USAGE
    exit 0 ;;
  *) printf 'Unknown action %s\n' "$action" >&2; exit 2 ;;
esac

image="${I4H_DOCKER_IMAGE:-i4h-workflows:full}"
output="${I4H_ANASTOMOSIS_OUTPUT:-$example_dir/runs/latest}"
mkdir -p -- "$output" "$example_dir/runs/warp-cache"
output="$(cd -- "$output" && pwd)"
arena="/opt/i4h-full/venvs/arena"
image_id="$(docker image inspect "$image" --format '{{.Id}}')"
image_key="${image_id#sha256:}"
options=(
  --rm --pull=never --runtime=nvidia --ipc host
  --mount "type=bind,source=$example_dir,target=/demo,readonly"
  --mount "type=bind,source=$output,target=/output"
  --mount "type=bind,source=$example_dir/runs/warp-cache,target=/root/.cache/warp"
  --workdir /demo --entrypoint "$arena/bin/python"
)
arguments=(simulation.py)
case "$action" in
  validate) arguments+=(--validate) ;;
  export) arguments=(export_evidence.py) ;;
  view|view-native|capture)
    for preset in nominal mismatch gap narrowing; do
      if [[ ! -s "$output/$preset.npz" ]]; then
        printf 'Missing %s. Run record in the same output folder first.\n' "$preset.npz" >&2
        exit 1
      fi
    done
    kit_cache="${I4H_KIT_CACHE_VOLUME:-i4h-kit-cache-${image_key:0:16}}"
    privacy="$example_dir/runs/privacy.toml"
    if [[ ! -e "$privacy" ]]; then
      printf '[privacy]\nperformance = false\npersonalization = false\nusage = false\n' > "$privacy"
    fi
    options+=(
      --network host
      --mount "type=volume,source=${I4H_STATE_VOLUME:-i4h-state},target=/opt/i4h-state"
      --mount "type=bind,source=$privacy,target=/root/.nvidia-omniverse/config/privacy.toml,readonly"
      --mount "type=volume,source=$kit_cache,target=$arena/lib/python3.12/site-packages/isaacsim/kit/cache"
      -e OPTIX_CACHE_PATH=/opt/i4h-state/isaac/cache/optix
      -e "OMNI_KIT_ACCEPT_EULA=${OMNI_KIT_ACCEPT_EULA:-YES}"
    )
    offscreen=false
    if [[ "$action" == capture ]]; then
      for argument in "$@"; do
        if [[ "$argument" == --offscreen ]]; then
          offscreen=true
        fi
      done
    fi
    if [[ "$offscreen" == false ]]; then
      : "${DISPLAY:?Run the viewer from an X11 desktop terminal.}"
      authority="${XAUTHORITY:-$HOME/.Xauthority}"
      if [[ ! -r "$authority" ]]; then
        printf 'Cannot read X11 authorization file %s\n' "$authority" >&2
        exit 1
      fi
      options+=(
        --mount "type=bind,source=$authority,target=/root/.Xauthority,readonly"
        --mount type=bind,source=/tmp/.X11-unix,target=/tmp/.X11-unix,readonly
        -e DISPLAY -e XAUTHORITY=/root/.Xauthority
      )
    fi
    case "$action" in
      view) arguments=(viewer.py) ;;
      view-native) arguments=(native_viewer.py) ;;
      capture) arguments=(viewer.py --capture) ;;
    esac
    ;;
esac

exec docker run "${options[@]}" "$image" -u -B "${arguments[@]}" "$@"
