"""Procedural, finite-thickness vessel meshes. All geometry here is in mm."""

from dataclasses import dataclass

import numpy as np

EDGE_STEPS = 8
THICKNESS = 0.3
RADIUS = 1.5
GRAFT_RADIUS = 1.18
OPENING = np.array([2.8, 1.25])
APPROACH = np.array([-0.6, 0.0, 2.2])
REGIONS = ("heel", "toe", "near side", "far side")


@dataclass
class Wall:
    points: np.ndarray
    tetrahedra: np.ndarray
    faces: np.ndarray
    inner_faces: np.ndarray
    rim: np.ndarray
    fixed: np.ndarray
    rings: np.ndarray
    stitch_support: np.ndarray | None = None


def signed_volume(points, tetrahedra):
    simplex = points[tetrahedra]
    return np.linalg.det(simplex[:, 1:] - simplex[:, :1]) / 6


def triangulate(grid, quads, mapping, rim, fixed, rings=()):
    """Split each triangular prism consistently across shared edges."""
    inner = np.array([mapping(param, 0) for param in grid])
    outer = np.array([mapping(param, THICKNESS) for param in grid])
    count = len(inner)
    points = np.concatenate([inner, outer])
    triangles = np.array([(a, b, c) for a, b, c, d in quads] +
                         [(a, c, d) for a, b, c, d in quads])
    a, b, c = np.sort(triangles, axis=1).T
    tets = np.array([
        [a, b, c, c + count],
        [a, b, b + count, c + count],
        [a, a + count, b + count, c + count],
    ]).transpose(0, 2, 1).reshape(-1, 4)
    flip = signed_volume(points, tets) < 0
    tets[flip] = tets[flip][:, [0, 2, 1, 3]]
    # The positively oriented tetrahedra supply outward boundary faces.
    candidates = tets[:, [[1, 2, 3], [0, 3, 2], [0, 1, 3], [0, 2, 1]]].reshape(-1, 3)
    _, indices, frequency = np.unique(np.sort(candidates, axis=1), axis=0,
                                      return_index=True, return_counts=True)
    faces = candidates[indices[frequency == 1]]
    return Wall(points, tets, faces, faces[(faces < count).all(axis=1)], np.asarray(rim),
                np.concatenate([fixed, np.asarray(fixed) + count]), np.asarray(rings))


def wrapped_cylinder(param, thickness):
    x, angle = param
    return np.array([x, (RADIUS + thickness) * np.sin(angle),
                     (RADIUS + thickness) * np.cos(angle)])


def target_wall(opening):
    x_box, theta_box = 3.4, 1.2
    edge = np.linspace(-1, 1, EDGE_STEPS + 1)
    # Begin at the lower-left corner in the unwrapped cylinder chart.
    square = np.concatenate([
        np.column_stack((edge[:-1], -np.ones(EDGE_STEPS))),
        np.column_stack((np.ones(EDGE_STEPS), edge[:-1])),
        np.column_stack((edge[:0:-1], np.ones(EDGE_STEPS))),
        np.column_stack((-np.ones(EDGE_STEPS), edge[:0:-1])),
    ])
    polar = np.arctan2(square[:, 1], square[:, 0])
    oval = np.column_stack((opening[0] * np.cos(polar), opening[1] * np.sin(polar) / RADIUS))
    box = square * (x_box, theta_box)
    grid, quads, lookup = [], [], {}

    def vertex(x, theta):
        key = (round(x, 9), round((theta + np.pi) % (2 * np.pi) - np.pi, 9))
        if key not in lookup:
            lookup[key] = len(grid)
            grid.append(key)
        return lookup[key]

    xs = np.concatenate((np.linspace(-9, -x_box, 9)[:-1], edge * x_box,
                         np.linspace(x_box, 9, 9)[1:]))
    angles = np.concatenate((np.linspace(-np.pi, -theta_box, 8)[:-1], edge * theta_box,
                             np.linspace(theta_box, np.pi, 8)[1:]))
    for left, right in zip(xs[:-1], xs[1:]):
        for bottom, top in zip(angles[:-1], angles[1:]):
            if left >= -x_box and right <= x_box and bottom >= -theta_box and top <= theta_box:
                continue
            quads.append((vertex(left, bottom), vertex(right, bottom),
                          vertex(right, top), vertex(left, top)))

    ring_ids = [[vertex(*param) for param in (1 - alpha) * oval + alpha * box]
                for alpha in np.linspace(0, 1, 4)]
    columns = range(len(oval))
    for first, second in zip(ring_ids[:-1], ring_ids[1:]):
        quads.extend((first[i - 1], first[i], second[i], second[i - 1]) for i in columns)

    fixed = np.flatnonzero(np.isclose(np.abs(np.asarray(grid)[:, 0]), 9))
    wall = triangulate(grid, quads, wrapped_cylinder, ring_ids[0], fixed)
    # Join the graft's inner lip to the exposed outer edge of the side opening.
    wall.rim += len(grid)
    wall.stitch_support = np.asarray(ring_ids[1]) + len(grid)
    return wall, polar


def graft_center(distance):
    """Reference centreline evaluated upstream from the junction."""
    length = 12.0
    distance = np.asarray(distance)
    bend = np.minimum(distance, length)
    height = bend - bend**2 / length + bend**3 / (3 * length**2)
    return np.stack((-distance / np.sqrt(2), np.zeros_like(distance),
                     RADIUS + THICKNESS + height / np.sqrt(2)), axis=-1)


def graft_tangent(distance):
    gradient = max(0.0, 1 - distance / 12.0)**2
    vector = np.array([1.0, 0.0, -gradient])
    return vector / np.linalg.norm(vector)


def graft_wall(polar, lifted_lip):
    stations = np.concatenate((np.linspace(0, 4, 13), np.linspace(4, 20, 21)[1:]))
    n = len(polar)
    rings = np.arange(len(stations) * n).reshape(-1, n)
    grid = [(distance, theta) for distance in stations for theta in polar]
    quads = [(a[i - 1], a[i], b[i], b[i - 1]) for a, b in zip(rings[:-1], rings[1:])
             for i in range(n)]

    def mapping(param, thickness):
        distance, theta = param
        tangent = graft_tangent(distance)
        axial = np.array([-tangent[2], 0, tangent[0]])
        circum = np.array([0, 1, 0])
        regular = (GRAFT_RADIUS + thickness) * (np.cos(theta) * axial + np.sin(theta) * circum)
        center = graft_center(distance)
        ellipse_angle = OPENING[1] * np.sin(theta) / RADIUS
        tip = wrapped_cylinder((OPENING[0] * np.cos(theta), ellipse_angle), THICKNESS)
        tip += thickness * np.array([np.cos(theta), np.sin(theta), 0.0])
        blend = min(1.0, distance / 4.8)
        blend = blend * blend * (3 - 2 * blend)
        # The lip follows the target surface and the transition returns to the
        # circular sweep. Clearance is enforced against the target at rest.
        tip_offset = tip - graft_center(0)
        point = center + (1 - blend) * tip_offset + blend * regular
        if lifted_lip:
            t = min(1.0, distance / 2.5)
            point[2] += 0.65 * max(-np.sin(theta), 0.0)**6 * (1 - t*t*(3 - 2*t))
        return point + APPROACH

    wall = triangulate(grid, quads, mapping, rings[0], rings[-2:].ravel(), rings)
    wall.stitch_support = rings[:2] + len(grid)
    return wall


def build(mismatch=False, lifted_lip=False):
    dimensions = OPENING * [0.68 if mismatch else 1.0, 1.0]
    target, polar = target_wall(dimensions)
    graft = graft_wall(polar, lifted_lip)
    regions = np.select([np.cos(polar) < -0.7, np.cos(polar) > 0.7, np.sin(polar) < 0],
                        [0, 1, 2], default=3)
    return target, graft, regions


def tangent_angle(tangent):
    return np.degrees(np.arctan2(np.linalg.norm(tangent[1:]), tangent[0]))
