"""Render the actual Newton frames to a portable geometric evidence preview."""
import argparse
from pathlib import Path

import imageio.v2 as imageio
import matplotlib
matplotlib.use("Agg")
from matplotlib.artist import Artist
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np

from clock_sequence import HOURS
from replay import (ANSWERS, CLOCK_COLORS, LABELS, PRESETS, Recording, clock_overlays,
                    clock_status, feedback, marks, unit)

figure = Figure(figsize=(10, 6), dpi=100, facecolor="#171e29")
canvas = FigureCanvasAgg(figure)
axis = figure.add_axes([0.05, 0.075, 0.90, 0.87])
axis.set_aspect("equal")
light = np.array([-0.2, -0.43, 0.88])
colors = np.array([[0.72, 0.25, 0.24], [0.79, 0.31, 0.27]])


class ShadedTriangles(Artist):
    """Draw back-to-front triangles with smoothly interpolated vertex colors."""

    def __init__(self, points, colors):
        super().__init__()
        self.points = points
        self.colors = colors

    def draw(self, renderer):
        context = renderer.new_gc()
        context.set_clip_rectangle(self.axes.bbox)
        renderer.draw_gouraud_triangles(context, self.points, self.colors, self.axes.transData)
        context.restore()


def render(clip, case, frame, cut, response, show_guides=False, closeup=False, graft_mouth=False, clock=False):
    elevation = 0.19 if frame == 0 and closeup else 0.42
    look = unit(np.array([0.22, -0.70, -0.67] if graft_mouth else [-0.10, -0.92, elevation]))
    right = unit(np.cross([0, 0, 1], look))
    projection = np.stack([right, np.cross(look, right)], axis=1)
    axis.clear()
    if graft_mouth:
        axis.set(xlim=(-6.7, 4.7), ylim=(-1, 7))
    elif closeup:
        axis.set(xlim=(-6, 5.5), ylim=(-2.8, 7.8))
    else:
        axis.set(xlim=(-17, 11), ylim=(-4.2, 9))
    axis.axis("off")
    points = clip.frames[frame]
    faces = clip.cutaway if cut else clip.faces
    if graft_mouth:
        faces = [faces[0][:0], faces[1]]
    indices = np.concatenate(faces)
    triangles = points[indices]
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    vertex_normals = np.zeros_like(points)
    for corner in indices.T:
        np.add.at(vertex_normals, corner, normal)
    illumination = 0.42 + 0.54 * abs(unit(vertex_normals) @ light) ** 0.85
    base = np.repeat(colors, [len(faces[0]), len(faces[1])], axis=0)
    rgb = base[:, None] * illumination[indices, None]
    stitches, *overlays = marks(clip, case, frame, response, show_guides)
    if stitches:
        start = np.concatenate([line[:-1] for line in stitches])
        end = np.concatenate([line[1:] for line in stitches])
        width = 0.022 * unit(np.cross(end - start, look))
        a, b, c, d = start - width, start + width, end + width, end - width
        ribbons = np.concatenate([np.stack([a, b, c], axis=1), np.stack([a, c, d], axis=1)])
        triangles = np.concatenate([triangles, ribbons])
        rgb = np.concatenate([rgb, np.tile([0.07, 0.045, 0.045], (len(ribbons), 3, 1))])
    order = np.argsort(triangles.mean(axis=1) @ look)
    rgba = np.concatenate([rgb, np.ones_like(rgb[..., :1])], axis=2)
    axis.add_artist(ShadedTriangles(triangles[order] @ projection, rgba[order]))
    target_clock, graft_clock, needle = clock_overlays(clip, frame, labels=clock)
    for lines, color in zip((*overlays, target_clock, graft_clock, needle),
                            ("#55cfff", "#ffcf47", *CLOCK_COLORS)):
        if len(lines):
            axis.add_collection(LineCollection([line @ projection for line in lines],
                                               colors=color, linewidths=1.2))
    figtitle = ("Prepared graft mouth" if graft_mouth else
                f"{LABELS[case]}  /  {'Cutaway' if cut else 'Exterior'}")
    axis.text(0.0, 0.99, figtitle, transform=axis.transAxes,
              color="#f3f5f8", fontsize=19, weight="bold", va="top")
    caption = clock_status(clip, frame) if clock else "Newton mesh replay"
    axis.text(0.0, 0.025, f"{caption} · {frame / clip.fps:.2f} s",
              transform=axis.transAxes, color="#abb7c7", fontsize=11)
    canvas.draw()
    return np.asarray(canvas.buffer_rgba())[..., :3].copy()



def clock_diagram(clip, path):
    """Show both rims in the same top-view orientation for unambiguous pairing."""
    chart = Figure(figsize=(8, 5), dpi=120, facecolor="#171e29")
    FigureCanvasAgg(chart)
    for panel, (rim, color, title) in enumerate(zip(
            clip.rims, CLOCK_COLORS, ("Target opening", "Conduit opening")), 1):
        diagram = chart.add_subplot(1, 2, panel)
        diagram.set(xlim=(-2.4, 2.4), ylim=(-3.8, 3.8), aspect="equal")
        diagram.axis("off")
        # The recording's prepared conduit is tilted. Use the common nominal
        # opening chart to show correspondence as viewed from above the target.
        coords = clip.frames[0, clip.rims[0]][:, :2]
        outline = np.c_[coords[:, 1], -coords[:, 0]]
        loop = np.r_[np.arange(len(rim)), 0]
        diagram.plot(*outline[loop].T, color=color, linewidth=2)
        for hour, anchor in zip(HOURS, outline[clip.clock_indices]):
            label = anchor + 0.43 * unit(anchor)
            diagram.scatter(*anchor, s=15, color=color)
            diagram.text(*label, str(hour), color=color, ha="center", va="center", fontsize=13,
                         weight="bold")
        diagram.set_title(title, color="#f3f5f8", fontsize=15)
    chart.text(0.5, 0.06, "12 proximal  ·  6 distal  ·  Sequence 12 → 1 → … → 11",
               ha="center", color="#b8c7dc")
    chart.savefig(path, facecolor=chart.get_facecolor())

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/output"))
    args = parser.parse_args()
    root = args.output
    out = root / "geometry-preview"
    out.mkdir(exist_ok=True)
    for case, preset in enumerate(PRESETS):
        clip = Recording(root, preset)
        imageio.imwrite(out / f"{preset}-exterior.png", render(clip, case, len(clip.frames) - 1, False, False))
        finding, region, _ = ANSWERS[case]
        _, frame = feedback(clip, case, finding, region)
        imageio.imwrite(out / f"{preset}-feedback.png", render(clip, case, frame, case in (0, 3), True))
    clip = Recording(root, "nominal")
    imageio.imwrite(out / "nominal-prepared.png", render(clip, 0, 0, False, False, closeup=True))
    imageio.imwrite(out / "nominal-seam-closeup.png",
                    render(clip, 0, len(clip.frames) - 1, False, False, closeup=True))
    imageio.imwrite(out / "nominal-graft-mouth.png",
                    render(clip, 0, 0, False, False, graft_mouth=True))
    clock_diagram(clip, out / "stitch-clock.png")
    if clip.clock_start is not None:
        imageio.imwrite(out / "clock-alignment.png",
                        render(clip, 0, int(clip.phases[1]), False, False, closeup=True, clock=True))
    imageio.imwrite(out / "nominal-angle.png", render(clip, 0, len(clip.frames) - 1, False, False, True))
    with imageio.get_writer(out / "nominal-replay.mp4", fps=8, codec="libx264", macro_block_size=2) as writer:
        for frame in range(0, len(clip.frames), 2):
            writer.append_data(render(clip, 0, frame, False, False, closeup=True, clock=True))


if __name__ == "__main__":
    main()
