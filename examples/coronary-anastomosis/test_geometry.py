"""CPU tests for the generated geometry and section measurements."""

import unittest

import numpy as np

from geometry import APPROACH, RADIUS, build, graft_tangent, tangent_angle
from measurements import contour_area, geometry_summary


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
        self.assertAlmostEqual(np.ptp(target.points[target.rim, 0]), 3.4)

    def test_lumen_contour(self):
        area = contour_area(self.target.points, self.target.inner_faces, [3.51, 0, 0], [1, 0, 0])
        self.assertIsNotNone(area)
        self.assertAlmostEqual(area, np.pi * RADIUS**2, delta=0.15)
        self.assertIsNone(contour_area(
            self.target.points, self.target.inner_faces, [0.001, 0, 0], [1, 0, 0]))


if __name__ == "__main__":
    unittest.main()
