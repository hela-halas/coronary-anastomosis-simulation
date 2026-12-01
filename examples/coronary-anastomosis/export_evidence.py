"""Render the actual Newton frames to a portable geometric evidence preview."""
import argparse
from pathlib import Path

import imageio.v2 as imageio
import matplotlib
matplotlib.use("Agg")
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np

from replay import ANSWERS, LABELS, PRESETS, Recording, feedback, marks

figure = Figure(figsize=(10, 6), dpi=100, facecolor="#171e29")
canvas = FigureCanvasAgg(figure)
axis = figure.add_axes([0.05, 0.075, 0.90, 0.87])
axis.set_aspect("equal")
look = np.array([-0.17, -0.88, 0.49])
look /= np.linalg.norm(look)
right = np.cross([0, 0, 1], look)
right /= np.linalg.norm(right)
up = np.cross(look, right)
projection = np.stack([right, up], axis=1)
light = np.array([-0.2, -0.43, 0.88])
colors = np.array([[0.75, 0.23, 0.27], [0.90, 0.41, 0.27]])


def render(clip, case, frame, cut, response, show_guides=False):
    axis.clear()
    axis.set(xlim=(-17, 11), ylim=(-4.2, 9))
    axis.axis("off")
    points = clip.frames[frame]
    faces = clip.cutaway if cut else clip.faces
    triangles = points[np.concatenate(faces)]
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-6)
    illumination = 0.5 + 0.48 * abs(normal @ light) ** 0.8
    rgb = np.repeat(colors, [len(faces[0]), len(faces[1])], axis=0) * illumination[:, None]
    order = np.argsort(triangles.mean(axis=1) @ look)
    axis.add_collection(PolyCollection(triangles[order] @ projection, facecolors=rgb[order],
                                       edgecolors=rgb[order], linewidths=0.25))
    for lines, color in zip(marks(clip, case, frame, response, show_guides),
                            ("#161920", "#55cfff", "#ffcf47")):
        if len(lines):
            axis.add_collection(LineCollection([line @ projection for line in lines],
                                               colors=color, linewidths=1.2))
    figtitle = f"{LABELS[case]}  /  {'Cutaway' if cut else 'Exterior'}"
    axis.text(-17, 8.85, figtitle, color="#f3f5f8", fontsize=19, weight="bold", va="top")
    axis.text(-17, -3.9, f"Newton mesh replay · {frame / clip.fps:.2f} s",
              color="#abb7c7", fontsize=11)
    canvas.draw()
    return np.asarray(canvas.buffer_rgba())[..., :3].copy()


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
    imageio.imwrite(out / "nominal-angle.png", render(clip, 0, len(clip.frames) - 1, False, False, True))
    with imageio.get_writer(out / "nominal-replay.mp4", fps=15, codec="libx264", macro_block_size=2) as writer:
        for frame in range(0, len(clip.frames), 2):
            writer.append_data(render(clip, 0, frame, False, False))


if __name__ == "__main__":
    main()
