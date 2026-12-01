"""Geometric measurements on the recorded Newton state, in millimeters."""

import numpy as np
from scipy.spatial import cKDTree

from geometry import REGIONS, graft_center, graft_tangent, signed_volume, tangent_angle


def contour_area(points, triangles, center, normal):
    """Intersect the inner wall with a plane and measure its nearest closed loop."""
    xyz = points[triangles] - center
    distances = xyz @ normal
    crosses = (distances.min(axis=1) < 0) & (distances.max(axis=1) > 0)
    xyz, distances = xyz[crosses], distances[crosses]
    u = np.array([0, 1, 0])
    v = np.cross(normal, u)
    segments = [[] for _ in xyz]
    for first, second in ((0, 1), (1, 2), (2, 0)):
        hits = np.flatnonzero(distances[:, first] * distances[:, second] < 0)
        fraction = distances[hits, first] / (distances[hits, first] - distances[hits, second])
        vertices = xyz[hits, first] + fraction[:, None] * (xyz[hits, second] - xyz[hits, first])
        for index, point in zip(hits, vertices):
            segments[index].append(tuple(np.round([point @ u, point @ v], 6)))
    neighbors = {}
    for segment in segments:
        if len(segment) != 2:
            return None
        a, b = segment
        neighbors.setdefault(a, set()).add(b)
        neighbors.setdefault(b, set()).add(a)
    loops = []
    while neighbors:
        start = next(iter(neighbors))
        point, previous = start, None
        walk = []
        while point in neighbors:
            walk.append(point)
            edges = neighbors.pop(point)
            if len(edges) != 2:
                return None
            previous, point = point, next(n for n in edges if n != previous)
        if point != start or len(walk) < 3:
            return None
        x, y = np.array(walk).T
        area = abs(x @ np.roll(y, 1) - y @ np.roll(x, 1)) / 2
        loops.append((float(np.linalg.norm(np.mean(walk, axis=0))), float(area)))
    return min(loops)[1] if loops else None


def slices(target, graft, points):
    section = []
    offset = len(target.points)
    for x in (-5.07, -4.25, -3.51, 3.51, 4.25, 5.07):
        area = contour_area(points[:offset], target.inner_faces, [x, 0, 0], [1, 0, 0])
        section.append(dict(branch="target", station_mm=x, area_mm2=area))
    # Fixed cuts through intact graft wall just upstream of the seam. The
    # common opening itself is an open contour when cut through one wall.
    for distance in (3.72, 4.03, 4.32, 4.59, 5.21):
        area = contour_area(points[offset:], graft.inner_faces, graft_center(distance),
                            graft_tangent(distance))
        section.append(dict(branch="graft", station_mm=distance, area_mm2=area))
    return section


def containing_tet_count(probes, nodes, tetrahedra):
    """Count points strictly inside other-body tetrahedra, excluding grazing."""
    tetra = nodes[tetrahedra]
    centroids = tetra.mean(axis=1)
    radius = np.linalg.norm(tetra - centroids[:, None], axis=-1).max() + 1e-8
    tree = cKDTree(centroids)
    point_ids, tet_ids = [], []
    for i, hits in enumerate(tree.query_ball_point(probes, radius)):
        point_ids.extend([i] * len(hits))
        tet_ids.extend(hits)
    if not tet_ids:
        return 0
    cells = tetra[np.asarray(tet_ids)]
    matrix = (cells[:, 1:] - cells[:, :1]).transpose(0, 2, 1)
    regular = np.abs(np.linalg.det(matrix)) > 1e-10
    bary = np.linalg.solve(matrix[regular],
                           (probes[np.asarray(point_ids)[regular]] - cells[regular, 0])[..., None])
    bary = bary[..., 0]
    inside = (bary > 0.025).all(axis=1) & (bary.sum(axis=1) < 0.975)
    return len(np.unique(np.asarray(point_ids)[regular][inside]))


def overlap(target, graft, points):
    a, b = np.split(points, [len(target.points)])
    samples = lambda nodes, wall: np.concatenate([nodes, nodes[wall.faces].mean(axis=1)])
    return (containing_tet_count(samples(a, target), b, graft.tetrahedra) +
            containing_tet_count(samples(b, graft), a, target.tetrahedra))


def deformed_graft_tangent(graft, points):
    # Fit graft centroids along the collar and extrapolate the tangent to the
    # opening. The lip itself lies on the curved target wall.
    centers = points[graft.rings[:9]].mean(axis=1)
    parameter = np.linspace(0, 4, 13)[:9]
    return -np.polynomial.polynomial.polyfit(parameter, centers, 2)[1]


def geometry_summary(target, graft):
    volumes = [float(signed_volume(w.points, w.tetrahedra).min()) for w in (target, graft)]
    return dict(reference_angle_deg=float(tangent_angle(graft_tangent(0))),
                parallel_error_deg=float(tangent_angle(graft_tangent(20))),
                min_rest_tetra_volume_mm3=min(volumes),
                initial_overlap_probe_count=overlap(
                    target, graft, np.concatenate([target.points, graft.points])))


def diagnostic_frame(preset, target, graft, regions, frames, gap, phases, minimum):
    end = len(frames) - 1
    if preset == "mismatch":
        return phases[1], None
    if preset == "gap":
        start = phases[3]
        near = regions == 2
        for index in range(start, len(frames)):
            open_gap = gap[index, near].mean()
            if gap[index, ~near].mean() <= 0.115 and open_gap >= 0.20:
                return index, float(open_gap)
        return end, float(gap[end, near].mean())
    if preset == "narrowing" and minimum:
        baseline = next((item["area_mm2"] for item in slices(target, graft, frames[phases[1]])
                         if item["branch"] == minimum["branch"]
                         and item["station_mm"] == minimum["station_mm"]), None)
        if baseline is not None:
            for index in range(phases[3], len(frames)):
                section = next(item for item in slices(target, graft, frames[index])
                               if item["branch"] == minimum["branch"]
                               and item["station_mm"] == minimum["station_mm"])
                area = section["area_mm2"]
                if area is not None and area <= 0.75 * baseline and gap[index].mean() <= 0.11:
                    return index, area
    return end, minimum.get("area_mm2")


def measurements(target, graft, regions, frames, phases, preset):
    offset = len(target.points)
    delta = frames[:, target.rim] - frames[:, graft.rim + offset]
    gap = np.linalg.norm(delta, axis=-1)
    # Baseline geometry is measured with the pair aligned before spring
    # activation. The fixed planes are defined in the target frame.
    base_sections = slices(target, graft, frames[phases[1]])
    final_sections = slices(target, graft, frames[-1])
    usable_base = [item["area_mm2"] for item in base_sections if item["area_mm2"] is not None]
    usable_final = [item for item in final_sections if item["area_mm2"] is not None]
    minimum = min(usable_final, key=lambda item: item["area_mm2"], default={})
    a, b = np.split(frames[-1], [offset])
    far_wall = a[(target.points[:, 2] < -0.9) & (np.abs(target.points[:, 0]) < 4)]
    clearance = cKDTree(far_wall).query(b)[0].min()
    volume_ratio = min(float(np.min(signed_volume(
        frame, wall.tetrahedra) /
        signed_volume(wall.points, wall.tetrahedra)))
        for wall, view in ((target, frames[:, :offset]), (graft, frames[:, offset:]))
        for frame in view)
    feedback_frame, feedback_value = diagnostic_frame(
        preset, target, graft, regions, frames, gap, phases, minimum)
    return dict(
        feedback_frame=int(feedback_frame),
        feedback_measurement=feedback_value,
        alignment_gap_mm=float(gap[phases[1]].mean()),
        final_gap_mm=float(gap[-1].mean()),
        gap_reduction=float(1 - gap[-1].mean() / gap[phases[1]].mean()),
        near_side_gap_mm=float(gap[-1, regions == 2].mean()),
        regional_gap_mm={name: float(gap[-1, regions == index].mean())
                         for index, name in enumerate(REGIONS)},
        opening_axial_mismatch_mm=float(abs(np.ptp(target.points[target.rim, 0]) -
                                            np.ptp(graft.points[graft.rim, 0]))),
        baseline_lumen_min_mm2=min(usable_base, default=None),
        lumen_min_mm2=minimum.get("area_mm2"),
        lumen_min_location=minimum,
        baseline_slices=base_sections,
        final_slices=final_sections,
        invalid_slices=sum(item["area_mm2"] is None for item in base_sections + final_sections),
        settled_angle_deg=float(tangent_angle(deformed_graft_tangent(graft, b))),
        min_deformed_volume_ratio=volume_ratio,
        overlap_probe_count=overlap(target, graft, frames[-1]),
        target_far_wall_clearance_mm=float(clearance),
    )


def validate(reports):
    nominal, mismatch, gap, narrowing = (reports[key] for key in
                                         ("nominal", "mismatch", "gap", "narrowing"))
    area = nominal["lumen_min_mm2"]
    nominal_runs = [report for key, report in reports.items() if key.startswith("nominal")]

    def retained_lumen(report):
        final = report["lumen_min_mm2"]
        initial = report["baseline_lumen_min_mm2"]
        return final is not None and initial is not None and final >= 0.70 * initial

    return {
        "rest_geometry": all(
            report["initial_overlap_probe_count"] == 0
            and report["min_rest_tetra_volume_mm3"] > 0
            and abs(report["reference_angle_deg"] - 45) <= 1
            and report["parallel_error_deg"] <= 1 for report in reports.values()),
        "nominal_seam_gap_reduction": all(item["gap_reduction"] >= 0.80 for item in nominal_runs),
        "nominal_lumen_retention": all(retained_lumen(item) for item in nominal_runs),
        "nominal_settled_angle": all(abs(item["settled_angle_deg"] - 45) <= 5 for item in nominal_runs),
        "nominal_no_inverted_tetrahedra": all(item["min_deformed_volume_ratio"] > 0 for item in nominal_runs),
        "nominal_far_wall_clear": all(item["target_far_wall_clearance_mm"] >= 0.5
                                      and item["overlap_probe_count"] == 0 for item in nominal_runs),
        "all_presets_positive_tetrahedra": all(
            item["min_deformed_volume_ratio"] > 0 for item in reports.values()),
        "nominal_repeatability": all(reports[key]["max_delta_from_nominal_mm"] <= 0.02
                                     for key in ("nominal-repeat-2", "nominal-repeat-3")),
        "opening_mismatch": mismatch["opening_axial_mismatch_mm"] > 1.0,
        "residual_gap": gap["near_side_gap_mm"] >= 2 * nominal["near_side_gap_mm"],
        "lumen_narrowing": area is not None and narrowing["lumen_min_mm2"] is not None
        and narrowing["lumen_min_mm2"] <= 0.75 * area
        and abs(narrowing["final_gap_mm"] - nominal["final_gap_mm"]) <= 0.10,
        "closed_slice_contours": all(item["invalid_slices"] == 0 for item in reports.values()),
    }
