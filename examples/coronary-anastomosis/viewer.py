"""Review and diagnose the recorded vessel simulations in Isaac Sim."""

import argparse
import asyncio
import json
import sys
import time
import traceback
from pathlib import Path

import numpy as np
from isaacsim import SimulationApp

from replay import (ANSWERS, CLOCK_COLORS, DEFECTS, LABELS, LOCATIONS, PHASES, PRESETS,
                    Recording, clock_overlays, clock_status, feedback, marks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/output"))
    parser.add_argument("--capture", action="store_true",
                        help="exercise the viewer and export screenshots and an MP4, then exit")
    parser.add_argument("--offscreen", action="store_true", help="capture without an X11 window")
    args = parser.parse_args()
    if args.offscreen and not args.capture:
        parser.error("--offscreen requires --capture")
    recordings = [Recording(args.output, preset) for preset in PRESETS]
    # Kit re-parses sys.argv for its own settings.
    sys.argv[1:] = []
    app = SimulationApp({"headless": args.offscreen, "width": 1100, "height": 720,
                         "window_width": 1240, "window_height": 800,
                         "renderer": "RayTracedLighting", "anti_aliasing": 0,
                         "fast_shutdown": False})
    try:
        show(app, recordings, args.output, args.capture)
    except Exception:
        traceback.print_exc()
        raise
    finally:
        app.close()


def show(app, recordings, output, capture):
    import omni.kit.app
    import omni.ui as ui
    import omni.usd
    from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport
    from pxr import Gf, UsdGeom, UsdLux, Vt

    context = omni.usd.get_context()
    context.new_stage()
    stage = context.get_stage()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    for name, intensity, rotation in (("Key", 2600, (35, -26, -20)),
                                      ("Fill", 850, (-35, 65, 110))):
        light = UsdLux.DistantLight.Define(stage, f"/World/{name}")
        light.CreateIntensityAttr(intensity)
        UsdGeom.Xformable(light).AddRotateXYZOp().Set(Gf.Vec3f(*rotation))
    ambient = UsdLux.DomeLight.Define(stage, "/World/Ambient")
    ambient.CreateIntensityAttr(325)

    camera = UsdGeom.Camera.Define(stage, "/World/JunctionCamera")
    camera.CreateClippingRangeAttr(Gf.Vec2f(0.00025, 5))
    camera.CreateFocalLengthAttr(26)
    eye = Gf.Vec3d(-0.005, -0.024, 0.014)
    look = Gf.Vec3d(-0.002, 0, 0.0025)
    matrix = Gf.Matrix4d().SetLookAt(eye, look, Gf.Vec3d(0, 0, 1)).GetInverse()
    UsdGeom.Xformable(camera).AddTransformOp().Set(matrix)
    viewport = get_active_viewport()
    viewport.camera_path = camera.GetPath()
    viewport.resolution = (1100, 720)

    meshes = []
    for name, color in (("Target", (0.61, 0.13, 0.12)), ("Graft", (0.75, 0.22, 0.17))):
        mesh = UsdGeom.Mesh.Define(stage, f"/World/{name}")
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        mesh.CreateDoubleSidedAttr(True)
        mesh.CreateDisplayColorAttr([Gf.Vec3f(*color)])
        meshes.append(mesh)

    def overlay(name, color):
        mesh = UsdGeom.Mesh.Define(stage, f"/World/{name}")
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        mesh.CreateDoubleSidedAttr(True)
        mesh.CreateDisplayColorAttr([Gf.Vec3f(*color)])
        return mesh

    stitches = overlay("Stitches", (0.022, 0.024, 0.031))
    guides = overlay("AngleGuides", (0.17, 0.65, 0.94))
    highlight = overlay("Feedback", (0.99, 0.78, 0.17))
    clock_meshes = [overlay(name, color) for name, color in
                    zip(("TargetClock", "GraftClock", "Needle"), CLOCK_COLORS)]

    def points_array(points):
        return Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(points * 0.001, dtype=np.float32))

    def draw_lines(prim, segments, width):
        """Camera-facing ribbons avoid driver-dependent curve rendering."""
        if not len(segments):
            prim.MakeInvisible()
            return
        start = np.concatenate([line[:-1] for line in segments])
        end = np.concatenate([line[1:] for line in segments])
        side = np.cross(end - start, np.array([0, -1, 0.6]))
        length = np.linalg.norm(side, axis=1)
        visible = length > 1e-9
        if not visible.any():
            prim.MakeInvisible()
            return
        start, end = start[visible], end[visible]
        side = side[visible] * (width / 2 / length[visible, None])
        points = np.stack((start - side, start + side, end + side, end - side), axis=1)
        base = 4 * np.arange(len(points))[:, None]
        faces = (base + np.array([0, 1, 2, 0, 2, 3])).ravel()
        prim.GetFaceVertexCountsAttr().Set(Vt.IntArray([3] * (len(faces) // 3)))
        prim.GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(faces.astype(np.int32)))
        prim.GetPointsAttr().Set(points_array(points.reshape(-1, 3)))
        prim.MakeVisible()

    class Controls:
        def __init__(self):
            self.case = 0
            self.cut = False
            self.guided = False
            self.clock_labels = True
            self.revealed = False
            self.running = False
            self.topology = None
            self.t = 0
            self.frame = 0
            self.slider = ui.SimpleIntModel(0)
            self.window = ui.Window("Anastomosis teaching controls", width=390, height=395,
                                    dockPreference=ui.DockPreference.RIGHT_TOP)
            with self.window.frame:
                with ui.VStack(spacing=7, style={"margin": 12}):
                    ui.Label("Distal end-to-side anastomosis", height=25,
                             style={"font_size": 20})
                    case = ui.ComboBox(0, *LABELS, height=25)
                    case.model.add_item_changed_fn(
                        lambda model, _: self.select(model.get_item_value_model().as_int))
                    with ui.HStack(height=29, spacing=5):
                        ui.Button("Play", clicked_fn=self.play)
                        ui.Button("Pause", clicked_fn=self.pause)
                        ui.Button("Reset", clicked_fn=self.reset)
                    with ui.HStack(height=24, spacing=4):
                        for index, name in enumerate(PHASES):
                            ui.Button(name, clicked_fn=lambda phase=index: self.jump(phase))
                    ui.IntSlider(self.slider, min=0, max=len(recordings[0].frames) - 1, height=21)
                    self.slider.add_value_changed_fn(lambda model: self.seek(model.as_int))
                    self.phase_label = ui.Label("", height=24)
                    with ui.HStack(height=26, spacing=5):
                        ui.Button("Exterior", clicked_fn=lambda: self.set_cut(False))
                        ui.Button("Cutaway", clicked_fn=lambda: self.set_cut(True))
                        ui.Button("Angle guides", clicked_fn=self.toggle_guides)
                    ui.Button("Toggle clock labels", height=24, clicked_fn=self.toggle_clock)
                    ui.Label("Blue target · Gold conduit · 12 proximal · 6 distal", height=20)
                    ui.Spacer(height=6)
                    self.defect = ui.ComboBox(0, *DEFECTS, height=24).model.get_item_value_model()
                    self.region = ui.ComboBox(0, *LOCATIONS, height=24).model.get_item_value_model()
                    ui.Button("Reveal feedback", height=26, clicked_fn=self.reveal)
                    self.feedback_label = ui.Label("", height=92, word_wrap=True)
            self.seek(0)

        @property
        def clip(self):
            return recordings[self.case]

        def select(self, case):
            self.case = case
            self.defect.set_value(0)
            self.region.set_value(0)
            self.reset()

        def play(self):
            if self.frame == len(self.clip.frames) - 1:
                self.seek(0)
            self.t = time.monotonic() - self.frame / self.clip.fps
            self.running = True

        def pause(self):
            self.running = False

        def reset(self):
            self.pause()
            self.revealed = False
            self.feedback_label.text = ""
            self.seek(0)

        def jump(self, phase):
            self.pause()
            self.seek(int(self.clip.phases[phase]))

        def toggle_clock(self):
            self.clock_labels = not self.clock_labels
            self.render()

        def set_cut(self, value):
            self.cut = value
            self.render()

        def toggle_guides(self):
            self.guided = not self.guided
            self.render()

        def reveal(self):
            if not self.defect.as_int or not self.region.as_int:
                self.feedback_label.text = "Select a finding and location before revealing the feedback."
                return
            self.pause()
            self.revealed = True
            self.feedback_label.text, frame = feedback(
                self.clip, self.case, self.defect.as_int, self.region.as_int)
            if self.case in (0, 3):
                self.cut = True
            self.seek(frame)

        def seek(self, frame):
            self.frame = frame
            if self.slider.as_int != frame:
                self.slider.set_value(frame)
                return
            self.render()

        def render(self):
            clip = self.clip
            points = clip.frames[self.frame]
            if self.topology != (self.case, self.cut):
                for mesh, faces in zip(meshes, clip.cutaway if self.cut else clip.faces):
                    mesh.GetFaceVertexCountsAttr().Set([3] * len(faces))
                    mesh.GetFaceVertexIndicesAttr().Set(faces.ravel().tolist())
                self.topology = (self.case, self.cut)
            for mesh in meshes:
                mesh.GetPointsAttr().Set(points_array(points))
            overlays = marks(clip, self.case, self.frame, self.revealed, self.guided)
            for prim, segments, width in zip((stitches, guides, highlight), overlays, (0.07, 0.06, 0.11)):
                draw_lines(prim, segments, width)
            for prim, segments in zip(clock_meshes, clock_overlays(clip, self.frame, self.clock_labels)):
                draw_lines(prim, segments, 0.036)
            phase = np.searchsorted(clip.phases, self.frame, side="right") - 1
            self.phase_label.text = f"{PHASES[phase]}  ·  {self.frame / clip.fps:.2f} s  ·  {clock_status(clip, self.frame)}"

        def step(self):
            if self.running:
                last = len(self.clip.frames) - 1
                self.seek(min(last, int((time.monotonic() - self.t) * self.clip.fps)))
                if self.frame == last:
                    self.pause()

    controls = Controls()
    print("ANASTOMOSIS VIEWER READY", flush=True)

    async def screenshot(path):
        from PIL import Image, UnidentifiedImageError

        path.unlink(missing_ok=True)
        for _ in range(3):
            await omni.kit.app.get_app().next_update_async()
        capture_op = capture_viewport_to_file(viewport, file_path=str(path))
        await asyncio.wait_for(capture_op.wait_for_result(), timeout=25)
        # Kit resolves the viewport future before its image writer has
        # necessarily finished writing to disk.
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            try:
                with Image.open(path) as image:
                    image.verify()
                path.chmod(0o644)
                return
            except (OSError, UnidentifiedImageError, SyntaxError):
                await omni.kit.app.get_app().next_update_async()
        raise RuntimeError(f"Viewport capture missing or incomplete: {path}")

    async def capture_evidence():
        import imageio.v2 as imageio

        evidence = output / "evidence"
        evidence.mkdir(exist_ok=True)
        controls.play()
        assert controls.running
        controls.pause()
        assert not controls.running
        controls.jump(3)
        controls.seek(18)
        assert controls.frame == 18
        controls.reset()
        assert controls.frame == 0
        controls.toggle_guides()
        for case, preset in enumerate(PRESETS):
            controls.select(case)
            controls.set_cut(False)
            controls.seek(len(controls.clip.frames) - 1)
            await screenshot(evidence / f"{preset}-exterior.png")
            controls.defect.set_value(ANSWERS[case][0])
            controls.region.set_value(ANSWERS[case][1])
            controls.reveal()
            assert controls.revealed and controls.feedback_label.text.startswith("Correct.")
            await screenshot(evidence / f"{preset}-feedback.png")
        controls.select(0)
        controls.set_cut(False)
        temp = evidence / "video-frame.png"
        with imageio.get_writer(evidence / "nominal-replay.mp4", fps=15,
                                codec="libx264", macro_block_size=2) as writer:
            for index in range(0, len(controls.clip.frames), 2):
                controls.seek(index)
                await screenshot(temp)
                writer.append_data(imageio.imread(temp)[..., :3])
        temp.unlink()
        (evidence / "viewer-check.json").write_text(json.dumps(
            dict(renderer="Isaac Sim", pause=True, reset=True, backward_scrub=True, cutaway=True,
                 feedback_all_presets=True, replay=True), indent=2) + "\n")

    task = asyncio.ensure_future(capture_evidence()) if capture else None
    while app.is_running() and (task is None or not task.done()):
        controls.step()
        app.update()
    if task is not None:
        task.result()


if __name__ == "__main__":
    main()
