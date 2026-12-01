# Distal end-to-side coronary anastomosis

An interactive teaching demo for inspecting how a graft joins the side of a target coronary artery. The vessels run **parallel away from the join**. Near the seam, the graft curves toward the target at a **45° local centerline angle**. The demo replays Newton simulations of two deformable vessel walls and lets learners compare a nominal closure with three staged defects.

[Implementation plan](../../coronary-anastomosis-plan.md)

Regenerate the previews with `run.sh export`. The output directory contains a close-up of the completed seam, a view into the prepared graft mouth, and the nominal replay video.

## Walk through the exercise

1. Select **Reference** and click **Play**. The two rims have matching clock labels. At each hour, a curved needle animation crosses the paired site and a rendered stitch follows as the simulated wall constraints tighten.
2. Use **Prepared**, **Aligned**, **First stitch**, and **Next stitch** to jump to specific phases. Use the **Frame** slider for closer inspection. **Pause** holds the current frame, and **Reset** returns to the start.
3. In the Newton viewer, use **Clock view** to see the rims from above and **Advance hour** to pause at the start of the next stitch. Turn **Half-speed replay** off for normal playback speed. Use **Seam close-up** to inspect the stitches and **Overview** to return to the full vessels. Toggle **Angle guides** to see the parallel runs and the local junction angle. Switch to **Cutaway** to look inside. The cutaway hides rendered faces only. The replay data and measurements come from the complete simulated walls.
4. Compare **Cases A–C** with the reference. Inspect the exterior first, then the cutaway. Select a **Finding** and **Location** before clicking **Reveal feedback**. The viewer jumps to a diagnostic frame and highlights the affected region or sampled cross-section.

### Clock orientation

Blue numerals mark the **target**, and gold numerals mark the **conduit**. Look down on the target opening with the proximal end at the top. **12 is proximal**, **6 is distal**, and matching numbers on the two rims identify each pair. The reference replay visits **12 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11**, with one visible stitch per hour. The near-side gap case intentionally skips 8, 9, and 10. Toggle **Clock labels** for an unobstructed seam view. Use `run.sh export` to generate a side-by-side clock diagram and a labeled replay.

> **Instructor prompt.** Ask which case looks closed from outside but has a smaller opening inside. Have the learner explain what changed and which view or measurement supports their answer.

<details>
<summary>Case guide and expected findings</summary>

| Case | What to look for | How the simulation stages it |
| --- | --- | --- |
| **Reference** | The heel and toe align, the seam closes progressively, and the sampled lumen stays open. | The oval target opening and graft rim have matching landmarks. Closure constraints are distributed around the seam. |
| **A · Opening mismatch** | At alignment, the target opening is shorter than the graft mouth. Inspect the heel and toe. | The target opening is shortened by **1.79 mm** along the vessel axis. The graft mesh stays the same. |
| **B · Residual seam gap** | A localized gap remains along the near side after neighboring regions close. | Near-side constraints are omitted, and a small lift is built into the graft lip to keep the defect visible. |
| **C · Lumen narrowing** | The exterior seam looks nearly closed. The cutaway and section measurement reveal narrowing in the graft near the junction. | Paired inward loads pinch a short graft segment while the exterior attachment remains close to the reference. |

</details>

## Run the demo

Use a Linux host with Docker, the NVIDIA container runtime, and the locally installed `i4h-workflows:full` course image. The launcher uses the Python environment baked into that image. Desktop viewing requires a working X11 session with `DISPLAY` set and a readable `XAUTHORITY` file. The launcher uses `~/.Xauthority` if `XAUTHORITY` is unset.

Run commands from the root of either repository. In the **course checkout**, the viewer uses recordings in `examples/coronary-anastomosis/runs/latest/`. If the directory already has all four recordings, start with the viewer command. Otherwise generate them first.

```bash
examples/coronary-anastomosis/run.sh record
examples/coronary-anastomosis/run.sh view-native
```

In the **standalone GitHub checkout**, point the viewer at the bundled recordings.

```bash
I4H_ANASTOMOSIS_OUTPUT="$PWD/evidence" examples/coronary-anastomosis/run.sh view-native
```

Use `view-native` for the verified Newton OpenGL desktop path. The same exercise is available in Isaac Sim through `view`. Kit startup and viewport capture stalled intermittently during testing on the course laptop.

## How the simulation works

- **Geometry.** The target wall follows a straight cylinder with a preformed oval side opening. The graft wall follows a smooth centerline from a parallel upstream run into a flared mouth. Each vessel starts with a synthetic **0.3 mm wall thickness**. The target lumen is **3.0 mm** across and the graft shaft lumen is **2.36 mm** across. The nominal opening is **5.6 mm axially × 2.5 mm circumferentially** in the target surface coordinates. The two rims have matching ordered samples, grouped into heel, toe, near side, and far side.
- **Deformation and closure.** Both walls have tetrahedral volume meshes. Newton VBD computes deformation and wall contact. The target is supported at its ends. The graft starts with its mouth tilted and unrolls as a scripted upstream support brings the walls together. Compliant springs at neighboring rim nodes activate in groups assigned to the closest numbered site. Each visible stitch spans two points on the moving exterior surfaces, with one stitch per active hour and small knot tails at the target-side bites. The curved needle follows a scripted path through the paired positions. The runtime uses SI units internally and writes replay positions in millimeters.
- **Replay.** The solver records wall positions and active seam constraints. Playback and scrubbing read saved frames, so revisiting a frame shows the same geometry. The blue angle guides show the designed reference angle. The reported settled angle comes from the deformed graft geometry relative to the target axis.
- **Scope.** This is a synthetic geometry and error-recognition exercise. It uses illustrative material settings, preformed openings, scripted closure, and a staged constriction. Blood flow, leakage under pressure, cutting, needle puncture, and thread or knot mechanics are outside the model.

## Measurements and verified results

| Case | Final mean seam gap | Final near-side mean gap | Minimum sampled lumen area |
| --- | ---: | ---: | ---: |
| Reference | 0.062 mm | 0.062 mm | 4.35 mm² |
| A · Opening mismatch | 0.089 mm | 0.078 mm | 4.36 mm² |
| B · Residual seam gap | 0.146 mm | 0.422 mm | 4.35 mm² |
| C · Lumen narrowing | 0.064 mm | 0.063 mm | 3.19 mm² |

The nominal mean seam gap decreased by **94%** from alignment, and the settled junction angle was **46.0°**. Case C reduced the minimum sampled area by about **27%** compared with the reference while changing the exterior mean seam gap by about **0.0021 mm**. The half-timestep run is recorded separately in `nominal-half-step.json`.

**Seam gap** is the distance between paired rim vertices, averaged across the full seam or within one region. **Lumen area** is the area enclosed by a closed section of the simulated inner wall. The reported minimum is taken over the same set of planes in intact wall segments near the seam. Open or invalid contours are flagged. A small seam gap describes geometric closure. It cannot establish leak-tightness or blood flow.

All **12 headless acceptance checks** passed across the four presets, three nominal runs, and one nominal run at half the timestep. The checks cover rest geometry, seam closure, lumen retention, settled angle, tetrahedron volumes, sampled overlap and far-wall clearance, repeatability, and separation of the teaching cases. The overlap audit samples vertices and face centroids. Far-wall clearance is a nearest-node distance. The separate Newton OpenGL smoke test exercised play, pause, reset, backward scrubbing, topology switching, camera presets, and feedback for all four cases.

## Regenerate, validate, and export

| Command after `examples/coronary-anastomosis/run.sh` | Purpose |
| --- | --- |
| `record` | Generate rest meshes, recordings, and measurements for all four cases. |
| `record --preset nominal` | Regenerate one case. The other preset IDs are `mismatch`, `gap`, and `narrowing`. |
| `validate` | Regenerate all cases, run nominal repeat and half-timestep checks, and write `validation.json`. The command exits nonzero if a check fails. |
| `view-native` | Open the interactive Newton OpenGL viewer using existing recordings. |
| `view-native --check` | Exercise the OpenGL viewer and write `native-viewer-check.json`. |
| `export` | Produce software-rendered screenshots and a nominal replay MP4 without Kit or X11. |
| `view` | Open the Isaac Sim viewer using existing recordings. |
| `capture --offscreen` | Exercise the Isaac Sim viewer and export viewport evidence without an X11 window. |

Set `I4H_ANASTOMOSIS_OUTPUT` to use a separate output directory. Reuse the same value for recording, viewing, and exporting. Set `I4H_DOCKER_IMAGE` to select a compatible installed image with the same course runtime layout. Each launcher invocation starts a disposable container with the source mounted read-only and the output directory mounted writable.

| Generated file | Contents |
| --- | --- |
| `<preset>-vessels.npz` | Separate rest meshes, tetrahedra, surface faces, rim and support indices, and region labels. |
| `<preset>.npz` | Recorded wall positions, surface topology, frame rate, phase markers, clock correspondence and timing, and seam activation for replay. |
| `<preset>.json` | Solver settings, seam measurements, sampled areas and locations, diagnostic frame, and geometric checks. |
| `validation.json` | Pass or fail for each headless acceptance check. |
| `native-viewer-check.json` | Results of the Newton OpenGL desktop smoke test. |
| `geometry-preview/` | Software-rendered exterior and feedback views, angle guides, the stitch-clock diagram, close-ups of the graft mouth and seam, and the annotated nominal replay video. |
| `evidence/` | Isaac Sim viewport captures when generated with `capture`. |

## Troubleshooting

- **A preset recording is missing.** Run `record` against the output directory you plan to view, or point `I4H_ANASTOMOSIS_OUTPUT` at the standalone checkout’s bundled `evidence/` directory. Both viewers load all four cases.
- **The Docker image or NVIDIA runtime is unavailable.** Confirm that Docker can inspect `i4h-workflows:full` and that the host has the course’s NVIDIA container runtime configured. The launcher uses the installed image.
- **The viewer cannot open a window.** Launch it from an X11 desktop terminal with the active session’s display and authorization file. Recording, validation, and software export run without a desktop.
- **Isaac Sim stalls during startup or capture.** Use `view-native` for the exercise and `export` for screenshots and video. Both use the same recorded Newton states.
- **The visible seam appears closed in Case C.** Inspect the cutaway and reveal the section measurement. The near-normal exterior gap is intentional.

## Teaching and geometry references

- The coronary curriculum and assessment tool describe graft orientation, tissue and instrument handling, and structured practice. [Thoracic Surgery Directors Association curriculum](https://tsda.org/education/tsda-cardiac-surgery-simulation-curriculum/)
- The boot camp study reports difficulties with needle angle, needle transfer, and suture management and tension. These are useful topics for a bench exercise alongside this demo. [Fann et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC4146435/)
- Examples of exterior and interior assessments show why a finished joint benefits from inspection from both views. [Takahashi et al., Figure 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC8379004/#fig3)
- The elongated graft mouth and shallow approach draw on a figure from extremity free-flap reconstruction. The demo takes its coronary teaching objectives from the coronary training materials above. [Cheng et al., Figure 1](https://link.springer.com/article/10.1186/s13018-024-04597-z#Fig1)
