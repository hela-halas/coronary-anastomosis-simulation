"""CPU tests for the generated geometry and section measurements."""

import unittest
from types import SimpleNamespace

import numpy as np

from clock_sequence import HOURS, START, STEP, activation, locations
from geometry import APPROACH, RADIUS, build, graft_tangent, tangent_angle
from measurements import contour_area, geometry_summary
from replay import render_stitches, stitch_samples


class VesselGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target, cls.graft, cls.regions = build()

    def test_angles_and_separate_volume_meshes(self):
        summary = geometry_summary(self.target, self.graft)
        self.assertAlmostEqual(summary["reference_angle_deg"], 45)
        self.assertAlmostEqual(summary["parallel_error_deg"], 0)
        self.assertGreater(summary["min_rest_tetra_volume_mm3"], 0)
        self.assertEqual(summary["initial_overlap_probe_count"], 0)
        self.assertAlmostEqual(tangent_angle(graft_tangent(19)), 0)
        for wall in (self.target, self.graft):
            edges = wall.faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
            _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
            self.assertTrue(np.all(counts == 2), "Wall boundary has nonmanifold edges")

    def test_rims_and_mismatch(self):
        np.testing.assert_allclose(self.target.points[self.target.rim],
                                   self.graft.points[self.graft.rim] - APPROACH, atol=1e-8)
        self.assertEqual(set(self.regions), {0, 1, 2, 3})
        target, graft, _ = build(mismatch=True)
        np.testing.assert_allclose(graft.points, self.graft.points)
        self.assertAlmostEqual(np.ptp(target.points[target.rim, 0]), 3.808)

    def test_rendered_stitches_use_paired_wall_anchors(self):
        count = len(self.target.rim)
        graft_offset = len(self.target.points)
        target_rim = self.target.points[self.target.rim]
        sample = stitch_samples(target_rim)
        self.assertIn(np.argmin(target_rim[:, 0]), sample)
        self.assertIn(np.argmax(target_rim[:, 0]), sample)
        geometry = np.concatenate([self.target.points, self.graft.points - APPROACH])
        recording = SimpleNamespace(
            frames=[geometry], active=np.ones((1, count)), stitch_indices=sample,
            rims=(self.target.rim, self.graft.rim + graft_offset),
            target_stitch_support=self.target.stitch_support,
            graft_stitch_support=self.graft.stitch_support + graft_offset,
        )
        paths = render_stitches(recording, 0)
        self.assertEqual(len(paths), 2 * len(sample))
        self.assertTrue(all(np.isfinite(path).all() for path in paths))
        for dst, path in zip(sample, paths):
            target_span = geometry[self.target.stitch_support[dst]] - target_rim[dst]
            target_anchor = target_rim[dst] + 0.64 * target_span
            graft_edge, graft_support = geometry[recording.graft_stitch_support[:, dst]]
            graft_anchor = graft_edge + 0.62 * (graft_support - graft_edge)
            self.assertAlmostEqual(np.linalg.norm(path[0] - target_anchor), 0.038)
            self.assertAlmostEqual(np.linalg.norm(path[-1] - graft_anchor), 0.04)
        recording.active[0] = 0
        self.assertEqual(render_stitches(recording, 0), [])

    def test_clock_pairs_and_activation_order(self):
        rim = self.target.points[self.target.rim]
        anchors, groups = locations(rim)
        self.assertEqual(len(np.unique(anchors)), len(HOURS))
        self.assertEqual(anchors[0], np.argmin(rim[:, 0]))
        self.assertEqual(anchors[6], np.argmax(rim[:, 0]))
        self.assertGreater(rim[anchors[3], 1], 0)
        self.assertLess(rim[anchors[9], 1], 0)
        np.testing.assert_array_equal(groups[anchors], np.arange(12))
        omitted = np.zeros(len(rim), dtype=bool)
        for index in range(12):
            state = activation(START + index * STEP + 10, groups, omitted)[anchors]
            np.testing.assert_allclose(state, np.arange(12) <= index)
        omitted[groups == 9] = True
        self.assertEqual(activation(START + 12 * STEP, groups, omitted)[anchors[9]], 0)

    def test_lumen_contour(self):
        area = contour_area(self.target.points, self.target.inner_faces, [3.51, 0, 0], [1, 0, 0])
        self.assertIsNotNone(area)
        self.assertAlmostEqual(area, np.pi * RADIUS**2, delta=0.15)
        self.assertIsNone(contour_area(
            self.target.points, self.target.inner_faces, [0.001, 0, 0], [1, 0, 0]))


if __name__ == "__main__":
    unittest.main()
