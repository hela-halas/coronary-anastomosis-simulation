# Coronary anastomosis simulation

An interactive teaching demo of a distal end-to-side coronary graft. The target and graft run parallel away from the seam. The graft curves toward the target at a **45° local centerline angle**. The scene uses two independently deformable vessel walls and Newton VBD to illustrate closure and help learners recognize defects.

![The two openings with matching clock positions](evidence/geometry-preview/stitch-clock.png)

[Completed seam](evidence/geometry-preview/nominal-seam-closeup.png) · [Prepared graft mouth](evidence/geometry-preview/nominal-graft-mouth.png) · [Junction geometry and angle guides](evidence/geometry-preview/nominal-angle.png)

## Run the demo

With Docker, the NVIDIA runtime, and the course’s `i4h-workflows:full` image available, open an X11 desktop terminal in this repository and replay the bundled recordings.

```bash
I4H_ANASTOMOSIS_OUTPUT="$PWD/evidence" examples/coronary-anastomosis/run.sh view-native
```

The viewer includes play, pause, reset, phase navigation, scrubbing, a cutaway, a seam close-up, and feedback on the learner’s diagnosis. See the [setup and regeneration instructions](examples/coronary-anastomosis/README.md) and the [implementation plan](coronary-anastomosis-plan.md). The Isaac Sim viewer is available through `view`. Kit startup and capture stalled intermittently during local testing, and the Newton OpenGL viewer passed its desktop smoke check.

## Clockwise stitch sequence

Blue labels mark the target rim and gold labels mark the conduit. In the top view of the target, **12 is proximal** and **6 is distal**. The reference case pairs matching hours in order **12 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11**. **Clock view** changes the camera, and **Advance hour** pauses at the next numbered site. The replay shows a scripted curved needle pass and surface-following stitch at each active pair. Case B deliberately skips hours 8, 9, and 10.

[Clock alignment in the scene](evidence/geometry-preview/clock-alignment.png) · [Annotated replay](evidence/geometry-preview/nominal-replay.mp4)

## Teaching cases

| Case | Learning objective |
|---|---|
| Reference | Recognize aligned heel and toe, seam closure, and an open lumen |
| A | Identify a graft mouth that is longer than the target opening |
| B | Locate the residual gap along the near-side seam |
| C | Find internal narrowing in the cutaway despite a nearly unchanged exterior gap |

Coronary anastomosis training also emphasizes needle angle and regrasping, bite placement and spacing, and suture handling and tension. This exercise focuses on recognizing geometry and closure defects. Compliant constraints close the seam, and each rendered stitch follows two points on the moving vessel surfaces. Measurements describe simulated geometry, and the model has no blood flow, needle puncture, or thread mechanics. [TSDA assessment tool](https://www.tsda.org/wp-content/uploads/2016/01/Cardiac-Surgery-Simulation-Curriculum-TSDA.pdf#page=163) · [Trainee performance study](https://pmc.ncbi.nlm.nih.gov/articles/PMC4146435/) · [Interior and exterior assessment examples](https://pmc.ncbi.nlm.nih.gov/articles/PMC8379004/#fig3)

The flared graft mouth was inspired by a figure from extremity free-flap reconstruction. The coronary teaching sequence and evaluation were drawn from the coronary training materials above. [Geometry reference](https://link.springer.com/article/10.1186/s13018-024-04597-z#Fig1)

## Verified results

- All 12 headless checks passed, including three nominal runs and a run at half the timestep. [Validation report](evidence/validation.json)
- The nominal junction settled at **46.0°**. Its mean seam gap fell by **94%**, to **0.062 mm**. [Nominal measurements](evidence/nominal.json)
- In the narrowing case, the minimum sampled area fell from **4.35 to 3.19 mm²** compared with nominal. The exterior mean gap changed by about **0.0021 mm**. [Narrowing measurements](evidence/narrowing.json)
- The OpenGL viewer passed the play, pause, reset, backward scrubbing, topology switch, camera presets, and feedback smoke checks. [Viewer report](evidence/native-viewer-check.json)

[Nominal replay](evidence/geometry-preview/nominal-replay.mp4) · [Narrowing cutaway](evidence/geometry-preview/narrowing-feedback.png) · [All recordings, generated vessel assets, and reports](evidence)
