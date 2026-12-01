"""Review recorded Newton frames without starting the Isaac Sim Kit renderer."""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import warp as wp
from newton import ModelBuilder
from newton.viewer import ViewerGL

from replay import (ANSWERS, CLOCK_COLORS, DEFECTS, LABELS, LOCATIONS, PHASES, PRESETS,
                    Recording, clock_overlays, clock_status, feedback, marks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/output"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    clips = [Recording(args.output, name) for name in PRESETS]
    viewer = ViewerGL(width=1180, height=760, vsync=True)
    try:
        run(viewer, clips, args)
    finally:
        viewer.close()


def run(viewer, clips, args):
    # Display magnification keeps the scaled geometry in the OpenGL camera's
    # clipping range. Replay and measurements still use millimeters.
    scale = 0.1
    viewer.set_model(ModelBuilder(gravity=0).finalize(device="cpu"))
    viewer.renderer.set_title("Coronary anastomosis | Newton")
    def focus_seam(enabled):
        eye, center = ((0.04, -1.22, 0.66), (0.0, 0.0, 0.24)) if enabled else (
            (-0.50, -2.60, 1.40), (-0.28, 0.0, 0.25))
        viewer.set_camera(wp.vec3(*eye), pitch=-25, yaw=82)
        viewer.camera.look_at(wp.vec3(*center))

    focus_seam(False)

    case, frame, finding, region = 0, 0, 0, 0
    cut, guides, reveal, playing = False, False, False, False
    clock_labels = True
    slow = True
    message, started = "", 0.0

    def seek(index):
        nonlocal frame, playing
        frame, playing = index, False

    def reset():
        nonlocal finding, region, reveal, message
        seek(0)
        finding, region, reveal, message = 0, 0, False, ""

    def reveal_answer():
        nonlocal reveal, message, cut
        if not finding or not region:
            message = "Select a finding and a location first."
            return
        message, index = feedback(clips[case], case, finding, region)
        seek(index)
        reveal, cut = True, case in (0, 3)

    def play():
        nonlocal started, playing
        clip = clips[case]
        if frame == len(clip.frames) - 1:
            seek(0)
        started = time.monotonic() - frame / (clip.fps * (0.5 if slow else 1.0))
        playing = True

    def pause():
        nonlocal playing
        playing = False

    def panel(ui):
        nonlocal case, cut, guides, finding, region, clock_labels, slow
        clip = clips[case]
        ui.text("Distal end-to-side anastomosis")
        changed, case = ui.combo("Case", case, LABELS)
        if changed:
            reset()
            clip = clips[case]
        if ui.button("Play"):
            play()
        ui.same_line()
        if ui.button("Pause"):
            pause()
        ui.same_line()
        if ui.button("Reset"):
            reset()
        for number, phase in enumerate(PHASES):
            if ui.button(phase):
                seek(int(clip.phases[number]))
            if number < len(PHASES) - 1:
                ui.same_line()
        changed, index = ui.slider_int("Frame", frame, 0, len(clip.frames) - 1)
        if changed:
            seek(index)
        ui.text(f"{frame / clip.fps:.2f} s  |  Reference angle: 45 deg")
        ui.text(clock_status(clip, frame))
        changed, slow = ui.checkbox("Half-speed replay", slow)
        if changed and playing:
            play()
        _, clock_labels = ui.checkbox("Clock labels", clock_labels)
        if clock_labels:
            ui.text_wrapped("Blue: target. Gold: conduit. 12 proximal, 6 distal.")
        _, cut = ui.checkbox("Cutaway", cut)
        ui.same_line()
        _, guides = ui.checkbox("Angle guides", guides)
        if ui.button("Seam close-up"):
            focus_seam(True)
        ui.same_line()
        if ui.button("Overview"):
            focus_seam(False)
        if ui.button("Clock view"):
            viewer.set_camera(wp.vec3(-0.06, -0.92, 1.40), pitch=-45, yaw=90)
            viewer.camera.look_at(wp.vec3(0, 0, 0.32))
        if clip.clock_start is not None:
            ui.same_line()
            if ui.button("Advance hour"):
                index = max(0, (frame - clip.clock_start) // clip.clock_step + 1)
                seek(min(len(clip.frames) - 1, clip.clock_start + index * clip.clock_step))
        ui.separator()
        _, finding = ui.combo("Finding", finding, DEFECTS)
        _, region = ui.combo("Location", region, LOCATIONS)
        if ui.button("Reveal feedback"):
            reveal_answer()
        ui.text_wrapped(message.replace("²", "^2"))

    def vectors(points):
        return wp.array(points * scale, dtype=wp.vec3, device=viewer.device)

    topology = {
        (i, sliced): [wp.array(faces.ravel(), dtype=wp.int32, device=viewer.device)
                      for faces in (clip.cutaway if sliced else clip.faces)]
        for i, clip in enumerate(clips) for sliced in (False, True)
    }
    previous_meshes = set()
    viewer.register_ui_callback(panel)

    def draw():
        clip = clips[case]
        viewer.begin_frame(frame / clip.fps)
        points = vectors(clip.frames[frame])
        active_meshes = set()
        for vessel, indices, color in zip(("target", "graft"), topology[case, cut],
                                          ((0.61, 0.13, 0.12), (0.75, 0.22, 0.17))):
            name = f"/{case}/{cut}/{vessel}"
            viewer.log_mesh(name, points, indices, color=color, backface_culling=False, roughness=0.63)
            active_meshes.add(name)
        for name in previous_meshes.difference(active_meshes):
            viewer.objects[name].hidden = True
        previous_meshes.clear()
        previous_meshes.update(active_meshes)
        overlays = (*marks(clip, case, frame, reveal, guides), *clock_overlays(clip, frame, clock_labels))
        for name, polylines, color in zip(
            ("/stitches", "/guides", "/feedback", "/target-clock", "/graft-clock", "/needle"),
            overlays, ((0.07, 0.07, 0.1), (0.18, 0.64, 0.98), (1, 0.79, 0.13), *CLOCK_COLORS),
        ):
            if len(polylines):
                starts = vectors(np.concatenate([line[:-1] for line in polylines]))
                ends = vectors(np.concatenate([line[1:] for line in polylines]))
                viewer.log_lines(name, starts, ends, color)
            else:
                viewer.log_lines(name, None, None, None)
        viewer.end_frame()

    print("ANASTOMOSIS VIEWER READY", flush=True)
    if args.check:
        focus_seam(True)
        focus_seam(False)
        play()
        assert playing
        pause()
        assert not playing
        for case in range(len(clips)):
            reset()
            cut = False
            seek(len(clips[case].frames) - 1)
            draw()
            seek(18)
            assert frame == 18
            finding, region, _ = ANSWERS[case]
            reveal_answer()
            assert message.startswith("Correct.")
            draw()
        reset()
        assert frame == 0 and not playing and not reveal
        (args.output / "native-viewer-check.json").write_text(json.dumps(
            dict(renderer="Newton OpenGL", feedback_all_presets=True, reset=True,
                 topology_switch=True, backward_scrub=True, play=True, pause=True, camera_presets=True), indent=2) + "\n")
    else:
        while viewer.is_running():
            if playing:
                last = len(clips[case].frames) - 1
                frame = min(last, int((time.monotonic() - started) * clips[case].fps * (0.5 if slow else 1.0)))
                playing = frame != last
            draw()


if __name__ == "__main__":
    main()
