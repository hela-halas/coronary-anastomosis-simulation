"""Record Newton VBD wall deformation for the four teaching presets."""

import argparse
import json
from pathlib import Path

import newton
import numpy as np
import warp as wp
from scipy.spatial.transform import Rotation

from clock_sequence import FRAMES, HOURS, START, STEP, activation, locations
from geometry import APPROACH, build
from measurements import geometry_summary, measurements, overlap, validate

PRESETS = ("nominal", "mismatch", "gap", "narrowing")
FPS = 30
PHASE_FRAMES = (0, 32, START, START + STEP)
CONTACT_RADIUS_MM = 0.055
GRAFT_PIVOT_MM = np.array([-7.0, 0.0, 4.0])
PREPARED_TILT_DEG = np.array([-15.0, -12.0])


@wp.kernel
def move_support(
    positions: wp.array(dtype=wp.vec3),
    rest: wp.array(dtype=wp.vec3),
    indices: wp.array(dtype=wp.int32),
    offset: wp.vec3,
    pivot: wp.vec3,
    rotation: wp.quat,
):
    i = indices[wp.tid()]
    positions[i] = pivot + wp.quat_rotate(rotation, rest[i] - pivot) + offset


def smooth(start, stop, frame):
    t = np.clip((frame - start) / (stop - start), 0.0, 1.0)
    return t**2 * (3.0 - 2.0 * t)


class Simulation:
    def __init__(self, preset, substeps):
        self.target, self.graft, self.regions = build(mismatch=preset == "mismatch", lifted_lip=preset == "gap")
        self.preset = preset
        self.substeps = substeps
        self.dt = 1 / (FPS * substeps)
        self.offset = len(self.target.points)
        self.rest = np.concatenate([self.target.points, self.graft.points])
        builder = newton.ModelBuilder(gravity=0)
        for wall in (self.target, self.graft):
            builder.add_soft_mesh(
                pos=wp.vec3(0), rot=wp.quat_identity(), scale=0.001, vel=wp.vec3(0),
                vertices=wall.points.tolist(), indices=wall.tetrahedra.ravel().tolist(),
                density=1000, k_mu=28000, k_lambda=70000, k_damp=0.0003,
                particle_radius=CONTACT_RADIUS_MM / 1000,
            )
        self.graft_fixed = self.graft.fixed + self.offset
        for index in np.concatenate([self.target.fixed, self.graft_fixed]):
            builder.particle_mass[int(index)] = 0.0
        for a, b in zip(self.target.rim, self.graft.rim + self.offset):
            builder.add_spring(int(a), int(b), 0, 0, 0)
        # Hidden, paired forces stage a localized pinch in one graft segment.
        if preset == "narrowing":
            for ring in self.graft.rings[9:12]:
                a, b = ring[[4, 20]] + self.offset
                builder.add_spring(int(a), int(b), 0, 0, 0)
        self.count = len(self.target.rim)
        self.clock_indices, self.clock_groups = locations(self.target.points[self.target.rim])
        self.omitted = ((self.regions[self.clock_indices] == 2) & (preset == "gap"))[self.clock_groups]
        self.rest_length = np.array(builder.spring_rest_length, dtype=np.float32)
        builder.color()
        self.model = builder.finalize(device="cuda:0")
        self.model.soft_contact_ke = 180
        self.model.soft_contact_kd = 0.00005
        self.model.soft_contact_mu = 0.12
        self.solver = newton.solvers.SolverVBD(
            self.model, iterations=12, particle_enable_self_contact=True,
            particle_self_contact_radius=CONTACT_RADIUS_MM / 1000,
            particle_self_contact_margin=0.18 / 1000,
            particle_rest_shape_contact_exclusion_radius=0.12 / 1000,
        )
        self.states = [self.model.state(), self.model.state()]
        self.prepared = self.rest.astype(np.float32)
        graft_rot = Rotation.from_euler("xy", PREPARED_TILT_DEG, degrees=True)
        self.prepared[self.offset:] = GRAFT_PIVOT_MM + graft_rot.apply(
            self.rest[self.offset:] - GRAFT_PIVOT_MM)
        for state in self.states:
            state.particle_q.assign(self.prepared / 1000)
        self.pivot = wp.vec3(*(GRAFT_PIVOT_MM / 1000))
        self.control = self.model.control()
        self.contacts = self.model.contacts()
        self.support = wp.array(self.graft_fixed, dtype=wp.int32, device=self.model.device)

    def schedule(self, frame):
        support_progress = smooth(5, 30, frame)
        # Leave a small clearance at the aligned pose so closing the gap is
        # visibly attributable to seam loading.
        offset = support_progress * (-APPROACH + [0, 0, 1.15])
        active = activation(frame, self.clock_groups, self.omitted)
        pinch = smooth(FRAMES - 29, FRAMES - 10, frame)
        springs = len(self.rest_length)
        stiffness = np.full(springs, 23 * pinch, dtype=np.float32)
        stiffness[:self.count] = 14 * active
        lengths = self.rest_length.copy()
        lengths[:self.count] = CONTACT_RADIUS_MM / 1000
        lengths[self.count:] *= 1 - 0.77 * pinch
        self.model.spring_stiffness.assign(stiffness)
        self.model.spring_damping.assign(stiffness * 0.00016)
        self.model.spring_rest_length.assign(lengths)
        rotation = Rotation.from_euler("xy", (1 - support_progress) * PREPARED_TILT_DEG, degrees=True)
        return wp.vec3(*(offset / 1000)), wp.quat(*rotation.as_quat()), active

    def record(self):
        # Two separate graph captures keep the state buffers fixed for each
        # exchange, so render cadence does not constrain solver substeps.
        graphs = []
        for first, second in (self.states, self.states[::-1]):
            with wp.ScopedCapture(device=self.model.device) as capture:
                first.clear_forces()
                self.solver.step(first, second, self.control, self.contacts, self.dt)
            graphs.append(capture.graph)
        parity = 0
        frames = [self.prepared]
        closures = [np.zeros(self.count, dtype=np.float32)]
        for frame in range(1, FRAMES):
            for step in range(self.substeps):
                offset, rotation, active = self.schedule(frame - 1 + (step + 1) / self.substeps)
                wp.launch(move_support, len(self.support), inputs=[
                    self.states[parity].particle_q, self.model.particle_q, self.support, offset, self.pivot, rotation,
                ], device=self.model.device)
                wp.capture_launch(graphs[parity])
                parity = 1 - parity
            points = self.states[parity].particle_q.numpy() * 1000
            if not np.isfinite(points).all():
                raise RuntimeError(f"{self.preset} diverged at frame {frame}")
            frames.append(points)
            closures.append(active.astype(np.float32))
        return np.stack(frames), np.stack(closures)


def run(output, preset, substeps, name):
    sim = Simulation(preset, substeps)
    frames, active = sim.record()
    report = measurements(sim.target, sim.graft, sim.regions, frames, PHASE_FRAMES, preset)
    report.update(geometry_summary(sim.target, sim.graft))
    report["initial_overlap_probe_count"] = max(report["initial_overlap_probe_count"],
                                                overlap(sim.target, sim.graft, frames[0]))
    report["clock_order"] = list(HOURS)
    report["stitched_hours"] = [hour for hour, node in zip(HOURS, sim.clock_indices)
                                if active[-1, node] > 0.1]
    report["prepared_graft_roll_pitch_deg"] = PREPARED_TILT_DEG.tolist()
    report.update(preset=preset, solver="Newton SolverVBD", newton_version=newton.__version__,
                  timestep_s=sim.dt, fps=FPS, iterations=12, substeps=substeps,
                  particle_contact_radius_mm=CONTACT_RADIUS_MM, seam_stiffness_n_per_m=14,
                  seam_rest_length_mm=CONTACT_RADIUS_MM)
    if name == preset:
        np.savez_compressed(
            output / f"{preset}-vessels.npz",
            target_points_mm=sim.target.points, graft_points_mm=sim.graft.points,
            target_tetrahedra=sim.target.tetrahedra, graft_tetrahedra=sim.graft.tetrahedra,
            target_faces=sim.target.faces, graft_faces=sim.graft.faces,
            target_inner_faces=sim.target.inner_faces, graft_inner_faces=sim.graft.inner_faces,
            target_rim=sim.target.rim, graft_rim=sim.graft.rim, regions=sim.regions,
            target_support=sim.target.fixed, graft_support=sim.graft.fixed,
        )
    np.savez_compressed(output / f"{name}.npz", frames=frames, active=active, fps=FPS,
                        phases=PHASE_FRAMES, target_faces=sim.target.faces,
                        target_stitch_support=sim.target.stitch_support,
                        graft_stitch_support=sim.graft.stitch_support + sim.offset,
                        clock_indices=sim.clock_indices, clock_start=START, clock_step=STEP,
                        graft_faces=sim.graft.faces + sim.offset, target_rim=sim.target.rim,
                        graft_rim=sim.graft.rim + sim.offset, regions=sim.regions)
    (output / f"{name}.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: report[key] for key in (
        "preset", "final_gap_mm", "near_side_gap_mm", "lumen_min_mm2", "baseline_lumen_min_mm2",
        "settled_angle_deg", "min_deformed_volume_ratio", "overlap_probe_count",
        "target_far_wall_clearance_mm",
    )}), flush=True)
    return frames, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/output"))
    parser.add_argument("--preset", choices=PRESETS)
    parser.add_argument("--substeps", type=int, default=16)
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()
    if args.substeps < 1:
        parser.error("--substeps must be positive")
    if args.preset and args.validate:
        parser.error("--validate runs all presets")
    args.output.mkdir(parents=True, exist_ok=True)
    wp.init()
    reports = {}
    for preset in ([args.preset] if args.preset else PRESETS):
        _, reports[preset] = run(args.output, preset, args.substeps, preset)
    if args.validate:
        with np.load(args.output / "nominal.npz") as archive:
            nominal = archive["frames"]
        for name, substeps in (("nominal-repeat-2", args.substeps),
                               ("nominal-repeat-3", args.substeps),
                               ("nominal-half-step", 2 * args.substeps)):
            frames, report = run(args.output, "nominal", substeps, name)
            report["max_delta_from_nominal_mm"] = float(np.abs(frames - nominal).max())
            reports[name] = report
        result = validate(reports)
        (args.output / "validation.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2), flush=True)
        if not all(result.values()):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
