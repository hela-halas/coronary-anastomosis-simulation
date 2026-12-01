# Interactive 45° end-to-side coronary anastomosis demo

## Goal and deliverables

Build a resettable Isaac Sim teaching demo with two separate deformable vessels. The target artery is straight. The graft runs parallel to it away from the junction, then curves toward it so the local angle between the two centerlines at the junction is 45°. Learners watch the seam close, inspect the joint from outside and inside, and diagnose three defects against a nominal case.

Deliver a runnable example, generated vessel assets, four scenario presets, an interactive viewer, a headless validation command, and a README. Use the [reference figure](https://link.springer.com/article/10.1186/s13018-024-04597-z#Fig1) for the oval side opening, flared graft mouth, and shallow approach. Use the [TSDA coronary assessment rubric](https://www.tsda.org/wp-content/uploads/2016/01/Cardiac-Surgery-Simulation-Curriculum-TSDA.pdf#page=163) for teaching terminology and [Takahashi et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC8379004/#fig3) for examples of exterior and interior inspection. The closure sequence is a teaching abstraction. This release covers geometry, tissue deformation, and error recognition. Needle handling, cutting, thread and knot mechanics, and blood flow are outside its scope.

## Geometry and simulation

- Package the project under `examples/coronary-anastomosis/`. Run a standalone Isaac Sim scene with Newton in the installed `i4h-workflows:full` image. Bind-mount the example and use a separate writable output directory. Use the installed APIs and Lab B VBD configuration as references. Start by loading two deformable walls, moving one support, and reading back the simulated vertices.
- Place the target centerline along +X. Put the graft's straight upstream run above it, also along +X. Use a smooth bend whose terminal tangent points along (1, 0, −1) / √2. Measure the junction angle between that tangent and the target axis. Display both tangents and show parallel guides along the straight runs.
- Use synthetic defaults of 3.0 mm lumen diameter and 0.3 mm wall thickness for both vessels. Start with a 5.0 × 2.5 mm side opening in the target surface's axial and circumferential coordinates. Generate the oval opening and flared graft mouth with matching ordered rim samples. Identify heel, toe, near side, and far side. Build finite-thickness tetrahedral walls with identifiable inner and outer surfaces. Author dimensions in millimeters and convert to meters at runtime.
- Support the target at both ends and move the graft by a scripted upstream support. Let Newton VBD solve deformation and contact. Activate compliant distance constraints between paired rim points, starting at the heel and toe and progressing around the seam. Apply loads to both vessels. Draw stitch markers from simulated attachment positions. Record the solver, timestep, substeps, and constraint parameters.
- Compute gap from the simulated rim pairs by region. Compute minimum open cross-sectional area from simulated inner surfaces at fixed slices normal to the reference centerlines, using the same slices for every preset. Report the minimum's branch and position. Flag invalid contours. Treat gap and lumen area as separate geometric measurements.

## Teaching experience

Provide Play, Pause, Reset, phase scrubbing, exterior and cutaway views, and a feedback reveal. Use four phases: prepared vessels, alignment, initial attachment, and progressive closure. Scrub recorded simulations so moving backward returns to the same state. Default to the exterior view. Cut away rendering surfaces only.

| Scenario | Behavior | Learning objective |
|---|---|---|
| Nominal | Align the rims and distribute closure evenly. | Recognize an aligned seam and open lumen. |
| Mismatched opening | Shorten the target opening axially and retain the graft mouth shape. | Identify the mismatch before closure. |
| Residual seam gap | Omit a contiguous group of near-side constraints. | Locate the gap in an otherwise closed seam. |
| Lumen narrowing | Stage a local inward wall load near the far side while preserving exterior closure. | Use the cutaway to detect narrowing and identify its location. |

Let learners select the defect and affected region before revealing the answer. Show the frame where the defect first becomes visible and the distinguishing measurement. Use the same controls and camera framing for all cases.

## Implementation order and acceptance

1. Generate geometry and verify finite positions, positive tetrahedron volumes, open lumens, ordered rim pairs, and zero initial wall overlap. Verify straight-run parallelism within 1° and local junction angle of 45° ± 1°. Review side and cutaway screenshots.
2. Run three nominal episodes and one at half the timestep. Require stable states, at least 80% mean seam gap reduction from initial attachment, and at least 70% of the pre-closure minimum lumen area on the same slices. Reconstruct centerline samples from the deformed mesh and require the settled junction angle to be 45° ± 5°. Inspect seam intersections and check clearance to the target far wall.
3. Verify opening mismatch at alignment. Require at least twice the nominal mean near-side gap in the residual-gap case. Require at least 25% less minimum lumen area than nominal with the mean exterior gap within 0.10 mm of nominal in the narrowing case. These thresholds apply only to this teaching prototype.
4. Verify all cases from a fresh container launch. Exercise pause, reset, backward scrub, cutaway, reveal, and repeatability. Save JSON measurements, screenshots, and a short replay. Document launch commands, asset regeneration, presets, and measurement interpretation. If the installed solver fails the nominal criteria, report the measurements and retain the geometry inspection demo.
