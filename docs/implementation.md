# SketchedGears: implementation and verification

## Code components

- `SketchedGears/SketchedGears.py`: add-in lifecycle, Sketch Create button, preselection, dialog, validation and command transaction.
- `SketchedGears/geometry.py`: standalone mathematics, a local expression network and expansion into inline expressions. No Autodesk imports.
- `SketchedGears/fusion_backend.py`: driving sketch dimensions, root/fillet/tip arcs, flank lines, fitted splines with dimensioned tangent handles, CircularPatternConstraint and metadata.
- `SketchedGears/naming.py`: automatic unused internal prefixes and backend prefix validation. Since 0.14.4, user dialogs have no Name field; prefixes are used only for identity, native dimensions and metadata.
- `SketchedGears/rack_geometry.py`: rack profile, direction from three references and purely mathematical validation.
- `SketchedGears/rack_backend.py`: pitch-line attachment, lines with directed coordinate dimensions, measured backing height and RectangularPatternConstraint.
- `SketchedGears/rack_command.py`: separate Rack dialog and command lifecycle in the same add-in. The existing command is now called Cogwheel but retains its internal command ID.
- `tests/test_geometry.py`: local analytical and contour tests.
- `tests/test_cogwheel_backend.py`: runs the real cogwheel creator against a fake API boundary and checks every dimension expression against the drawn geometry.
- `fusion_checks/SketchedGearsSmoke/`: integration test to run in Fusion, not a simulated API test.
- `fusion_checks/RackSmoke/`: separate native rack/Extrude test with horizontal, vertical and rotated references.
- `tools/render_preview.py`: regenerates the documentation SVG from the same mathematical model.

## Mathematics

The full specification, with a point map, is [spline-tooth-sketch.md](spline-tooth-sketch.md). For tooth count `z`, module `m`, pressure angle `alpha` (default 20°), backlash `b` (default 0) and root fillet radius `f`:

```text
d  = m * z                  pitch diameter, calculated information
rp = d / 2                  pitch radius
rb = rp * cos(alpha)        base circle radius
ra = rp + m                 tip radius
rf = rp - (1.2*m + 0.0508 mm)  root radius, as Fusion's SpurGear add-in (AGMA fine pitch)
inv(a) = tan(a) - a         a in radians

theta0   = pi/(2*z) - b/(2*d) + inv(alpha)     half-tooth angle at the base circle
alpha_r  = acos(rb / r)
phi(r)   = theta0 - inv(alpha_r)               polar angle of the flank, from the tooth centreline
psi(r)   = theta0 - tan(alpha_r)               direction of the involute tangent at r
```

**Backlash is the total circular backlash of a gear pair.** Each gear is thinned by `b/2` at the pitch circle (tooth thickness `pi*m/2 - b/2`), so two gears created with the same value mesh with exactly `b` at nominal centre distance. Rack and Internal Gear still thin by `b` per object; they will be converted separately. [KHK on backlash and tooth thinning](https://khkgears.us/media/1n2lxhd5/gear-solutions_khk_a-primer-on-backlash-and-its-purpose-in-gear-designs.pdf).

The tooth centreline is the +Y axis. Per flank the contour is:

```text
X --root arc (centre O)--> R --fillet arc (centre F, radius f)--> L --line--> S
S --fitted spline through P1..P7--> Q --tip arc (centre O, over the centreline)--> Q'
```

- `X` is the middle of the tooth space on the root circle (angle `pi/z`).
- `rS = max(rb, sqrt(rf^2 + 2*rf*f) + 0.05*m)`. Normally `rS = rb` and line `LS` is radial. When the root fillet would reach the base circle (large z or large f), `S` moves up the involute and `LS` follows the involute tangent at `S`, so the spline joins it tangentially.
- `R`, `F`, `L`: closed-form tangent fillet (no iteration), tangent to the root circle at `R` and to line `LS` at `L`.
- Seven fit points `P1..P7` at `rS + (ra - rS)*k/8` on the involute (`FIT_POINTS` in geometry.py); `Q` on the tip circle.
- Both spline end handles are 12/13 of one spline segment: `(12/13)*(ra - rS)/8`. With the spec's 4 segments this is the user's `(3/13)*(ra - rS)`. At `S` the handle is parallel to line `LS`; at `Q` it follows `psi(ra)`. The fit points have free handles.

The right flank is the mirror image (`x' = -x`), locked like Fusion's Mirror command does it: symmetry constraints about a vertical construction centreline from the centre to `K` on the tip arc.

Validation requires `0 < alpha < 45°`, `b >= 0`, positive tip thickness, and that the fillet fits: `angle(R) <= 0.95*pi/z` and `|LS| >= 0.025*m`. The largest valid fillet is found by bisection and reported in the dialog. The undercut risk indicator uses the idealized limit `z < 2/sin(alpha)^2`. Below the base circle the flank is the line `LS`, not a generated trochoid.

## Sketch construction and dimensions

Only the left flank is dimensioned, with unsigned horizontal/vertical distance dimensions to the selected centre point. The right flank is mirrored with constraints. Nothing is redundant:

| Entity | Left flank | Right flank |
|---|---|---|
| `S`, `P1..P7`, fillet arc ends `R` and `L` | horizontal + vertical | symmetric to the left point about the centreline |
| Fillet centre `F` | horizontal only (internal gear: vertical only). `F` lies on the perpendicular bisector of `RL`, which that coordinate cuts exactly once | same coordinate, reusing the left dimension |
| `X` (root arc end) | horizontal only: the root arc's radius comes from `R` | horizontal, reusing the left dimension (a symmetry would be redundant on an arc around the centre) |
| `Q` | horizontal + vertical | `Q'` horizontal, reusing the left dimension (the tip arc fixes its height) |
| Fillet arc | created around `F`; its own end points are `R` and `L` | same |
| Handles at `S` and `Q` | horizontal + vertical on the dimensioned free end | that end symmetric to the left one |

Since 0.18.3, none of the near points has a second solution. Before that, `L` had a vertical dimension only, which left a second solution on the fillet circle only about 2·fillet away. After a large edit (Edit Object, from 24 to 12 teeth) Fusion landed on it and drew the fillet the long way round. `X` and `Q'` still have a mirror solution, but it lies across the tooth, millimetres away. During creation and Edit Object a free centre point is fixed temporarily (`sketch_compute.pinned`). Otherwise the solver may move the centre instead of the point being dimensioned; this was seen in 0.18.0.
| Centreline `O–K` | construction, vertical, `K` on the tip arc | |

No constraint has two solutions (0.16.5): a radius dimension plus two end points, a parallel handle plus a length, and Equal between the flanks all flipped or failed when the user changed module or tooth count in 0.16.4. The Root Fillet Radius input is no dimension any more; it enters through `F`, `R` and `L`.

All arcs are created from coordinates and then joined with exactly one coincident per joint, including their centre. Passing the selected point itself as an arc centre over-constrained the sketch when that point was the (fixed) sketch origin. There are no tangent constraints: tangency follows from the coordinates. Later nodes read `rS` and `psi(rS)` back from `S`'s own dimensions (`sqrt(Sx²+Sy²)`, `atan(Sx/Sy)`), which keeps every expression below 5,000 characters.

Fusion may draw a spline tangent handle centred on its fit point or one-sided. The creator measures the handle it receives and dimensions the matching end (if centred: at `S` the outer end, at `Q` the inner end, at half length). The results are recorded as `startHandle` and `tipHandle` in the metadata.

Per tooth there are 9 profile curves (2 root arcs, 2 fillet arcs, 2 lines, 2 splines, 1 tip arc), one construction centreline and 31 dimensions. The previous model had about 46 line segments and 90 dimensions. The pattern rotates the open tooth `z` times; `X'` of one tooth coincides mathematically with `X` of the next.

## Parametric persistence

The five inputs are `teeth`, `module`, `fillet`, `pressure_angle` and `backlash`, stored as sketch-owned dimensions (`sketch_storage.py`). Pitch diameter becomes an inline expression `module * teeth`, including in the pitch circle's diameter dimension. The dialog displays the diameter in a read-only text box that updates during validation, even before a centre point is selected. Module is displayed in mm; internal Python and Fusion mathematics use cm, including for module.

Expressions follow Fusion's unit rules: trigonometric arguments are angles, inverse trigonometric functions return angles and square roots receive dimensionless arguments. Calculated lengths are converted back to cm. Python mathematics uses radians for pressure angle; Fusion input and the User Parameter are displayed in degrees. Original input expressions are saved in the five favourite parameters. Standard sketch dimensions and pattern model parameters remain, but intermediate calculation nodes create no User Parameters of their own. The number of contour points and coordinate dimensions does not increase with the two extra inputs.

The native CircularPatternConstraint receives an expression for quantity and 360° for the total angle. Only the nine profile curves are included in the pattern. The pitch circle, the tooth centreline and the spline tangent handles are construction geometry; there are no sector lines.

Metadata: `kind: spur-gear`, `profile: involute-fitted-spline-v1`, `backlashConvention: total-pair-backlash-half-per-gear`, `tipHandle`, `mirror`, `masterTokens` (the nine master curves) and `splineTokens`. Old line-based gears are not supported (the plugin is under development).

Metadata is stored using Attributes on the sketch and relevant entities. No Preview Custom Features are used. A command transaction is aborted through `executeFailed` if creation fails. All six creation commands and generic object editing batch their mutations with `isComputeDeferred`, including input dimensions. `sketch_compute.py` temporarily rolls the timeline back to immediately after the sketch if downstream features are active, then restores computation before restoring the timeline, including on failure. The shared `batched_sketch_compute` wrapper covers Cogwheel, Rack, the ring backend (Internal Gear, Timing Belt and Timing Pulley), Distance Line creation/reuse and editing. Nested batches retain the outer batch's ownership. This follows Autodesk's [documented procedure](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_Sketch_isComputeDeferred.htm). Local tests verify restoration order; native performance and downstream Extrude behaviour still need verification in Fusion.

Changes through Change Parameters go directly through Fusion's solver. The add-in does not monitor such changes. The user must therefore keep tooth count, radius, pressure angle and backlash within valid limits after creation as well.

## Remaining Fusion verification

Run the integration test and these manual checks on Windows or macOS:

1. Confirm that the command appears under Sketch Create and includes a preselected point.
2. Create at the sketch origin and at a movable point, including away from the model origin and on another sketch plane.
3. Confirm that there is one intended closed profile and construction geometry creates no extra normal contours.
4. Extrude and change all five inputs. In particular, try 8 and 10 teeth and 14.5°, 20°, 25° and 30° with positive backlash. Check that the same Extrude continues using the correct profile, especially across `rf < rb` to `rf > rb` (around z=41–42 at 20°; the boundary varies with pressure angle). Confirm that changing tooth count preserves module and changes pitch diameter, and changing module scales diameter for the same tooth count.
5. Move the centre point and check that both geometry and Extrude follow.
6. Test two gears referencing the same module parameter and confirm that both follow a change to it. Also test documents with inches as the default unit; Module must be interpreted in mm rather than the document default unit.
7. Test multiple objects in the same sketch, Undo/Redo and Cancel without leftover parameters.
8. Save, reopen and change parameters with the add-in disabled.
9. Check that a solver error rolls back the entire creation command.

If Fusion loses the Extrude profile when tooth count changes, this must be resolved or tooth-count editing support must be explicitly restricted. Mathematical pattern closure does not prove that Fusion preserves the profile reference.

## Primary sources

- [KHK: Calculation of Gear Dimensions](https://khkgears.net/new/gear_knowledge/gear_technical_reference/calculation_gear_dimensions.html)
- [KHK: Involute Gear Profile](https://khkgears.net/new/gear_knowledge/gear_technical_reference/involute_gear_profile.html)
- [Autodesk: parameter expressions and function unit types](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/GUID-76272551-3275-46C4-AE4D-10D58B408C20.htm)
- [Autodesk: createCircularPatternInput](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_GeometricConstraints_createCircularPatternInput.htm)
- [Autodesk: CircularPatternConstraintInput](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_CircularPatternConstraintInput.htm)
- [Autodesk: CircularPatternConstraint.quantity](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_CircularPatternConstraint_quantity.htm)
- [Autodesk: addDistanceDimension](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_SketchDimensions_addDistanceDimension.htm)
- [Autodesk: CommandEventArgs.executeFailed](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_CommandEventArgs.htm)

Sources were checked during implementation on 2026-11-28. API documentation may change; also see the earlier API research.


### Incremental projected-centre recovery

The user confirmed that Compute All repairs a misplaced timing pulley after its projected centre moves. Existing smoke tests that call `computeAll` before inspecting geometry do not cover this incremental-update failure.

`recompute_guard.py` listens for completed commands and document activation, then queues one custom event. When no tool or sketch edit is active, it inspects driving point-to-point dimensions in sketches carrying our metadata. It calls Design.computeAll only if geometry differs from a driving dimension, and verifies the result. It coalesces notifications, prevents reentry, suppresses repeated unsuccessful rebuilds of the same state and removes all handlers when the add-in stops. It works with existing objects and retains their geometry, expressions and identity. The API has no documented writable sketch dirty flag; this is automatic recovery using the same rebuild that the user verified manually. The add-in must be running for recovery.

`fusion_checks/ProjectedCenterSmoke/` compares Distance Line creation before/after two projected-centre pulleys with downstream Extrudes, then changes a shared belt tooth parameter. It records master-contour offsets before recovery, invokes the production guard, and checks the result before any unconditional Compute All. The script creates two new unsaved documents, writes `SketchedGears-projected-centres.json` to the operating system temp folder and leaves existing documents alone. Local tests pass; native execution is pending.


### Belt profile tracking under a shared parameter change

`fusion_checks/BeltProfileSmoke/` checks the same belt Extrude while a shared tooth parameter changes 60 -> 100 -> 60, without invoking the custom editor. It records sketch ring areas/loop counts, selected Extrude profile loops and volume before and after Compute All. This distinguishes a missing/stale inner sketch contour from an Extrude selection or downstream solve failure. The add-in preserves the 20 master segments, but changing circular-pattern quantity changes the full contour's entity count. Preserving master entities alone is not proof of profile-reference stability. Native execution and a confirmed fix remain pending; the linear-dimension recompute guard does not validate Extrude selections.


### Preserving a belt Extrude's ring intent

`belt_profiles.py` tracks a confirmed single ring selection on solid New Body belt extrusions. It identifies the tagged outer circle and master tooth, records the current belt inputs, and reassigns the same feature to the current ring profile after those inputs change. Timeline position is restored on failure. The completed-command recovery controller integrates this even when all point dimensions are consistent. Geometry and the original Extrude are retained; unsupported/multiple-profile selections and manual selection changes are respected.

Already broken, unbound disks need one explicit ring reselection or `tools/RepairBeltExtrude/`; their original intent cannot be recovered safely from a disk selection alone. No automatic blanket disk-to-ring conversion is performed. BeltProfileSmoke now checks incremental, full-recompute and production-guard stages separately. The source F3D confirms a correct ring contour alongside a disk solid after Ctrl+B. The implementation and local tests are complete; the native profile setter and restored solid still need verification in Fusion.
