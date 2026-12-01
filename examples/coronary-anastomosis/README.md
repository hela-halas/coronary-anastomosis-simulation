# Distal end-to-side coronary anastomosis

This teaching scene joins the end of a graft to an opening on the side of a target artery. The straight vessel runs are parallel. The graft curves into the junction with a **45° local centerline angle**. The synthetic vessels have 3 mm lumens and 0.3 mm walls. Newton VBD deforms two separate tetrahedral walls and compliant springs approximate seam closure.

The learner compares four recorded scenarios and diagnoses the location of each problem in Isaac Sim. The [implementation plan](../../coronary-anastomosis-plan.md) explains the geometry, educational scope, and acceptance criteria.

## Run from the course repository root

```bash
examples/coronary-anastomosis/run.sh record
examples/coronary-anastomosis/run.sh view-native
```

Use the installed `i4h-workflows:full` Docker image with the NVIDIA runtime. Recording runs without a desktop. Open the viewer from the course machine’s X11 session with `DISPLAY` and `XAUTHORITY` set. The command above uses Newton’s OpenGL viewer. The `view` command opens the same exercise in Isaac Sim and uses the image-specific Kit cache. Kit startup and capture stalled intermittently during verification on the course laptop. Each invocation starts a disposable container with a read-only source mount.

Use the Reference dropdown to switch between the nominal case and Cases A–C. Play the recorded Newton simulation, jump to a phase, or drag the slider to scrub. Switch to **Cutaway** to inspect the lumen. Select a finding and a region, then use **Reveal feedback** to inspect the relevant frame and measurement. Blue guides show the parallel runs and local reference angle. The cutaway hides front-facing portions of the rendered vessel walls while retaining the full simulation geometry.

## Validate and export

```bash
examples/coronary-anastomosis/run.sh validate
examples/coronary-anastomosis/run.sh export
```

By default, results go to `examples/coronary-anastomosis/runs/latest/`. Set `I4H_ANASTOMOSIS_OUTPUT` to use a different directory. Run `record --preset nominal` to rerun just the nominal case. The other presets are `mismatch`, `gap`, and `narrowing`. Geometry constants are in `geometry.py` and recording regenerates the selected vessels.

- `*-vessels.npz` contains separate rest meshes, tetrahedra, inner and outer boundary data, rim IDs, and support IDs. Positions are in millimeters.
- The per-case `.npz` clips store simulated wall positions and active seam constraints for exact replay. Per-case JSON reports include solver settings, gap and area measurements, and a volume and overlap audit.
- `validation.json` reports acceptance across all four scenarios, three nominal repetitions, and one nominal run at half the timestep.
- `geometry-preview/` contains software-rendered views of the recorded meshes and a nominal replay MP4.
- `capture` exports the Isaac Sim viewport and checks its controls. Use `capture --offscreen` to run this without X11.
- `view-native --check` runs the desktop OpenGL interaction smoke check and writes `native-viewer-check.json`.

The residual-gap case combines missing near-side constraints with a small preformed lip lift so the gap stays visible during closure. The narrowing case uses paired inward loads to preserve the exterior seam while changing the lumen.

The reported lumen area is the minimum over the same sampled planes in intact wall segments near the junction. The seam opening is measured separately using the distance between paired rim vertices. The overlap audit samples wall vertices and face centroids, and the far-wall clearance is a nearest-node distance. These are geometric diagnostics. The demo uses illustrative material settings, scripted attachment and constriction, and no modeled pressure, cutting, needle passage, or thread handling.

## References

- [TSDA Cardiac Surgery Simulation Curriculum and Vessel Anastomosis Assessment Tool](https://tsda.org/education/tsda-cardiac-surgery-simulation-curriculum/)
- [Takahashi et al., examples of external and internal review of a practice joint](https://pmc.ncbi.nlm.nih.gov/articles/PMC8379004/#fig3)
- [Cheng et al., figure used as a geometry reference for the flared mouth and shallow junction](https://link.springer.com/article/10.1186/s13018-024-04597-z#Fig1)
