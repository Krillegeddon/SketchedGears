# SketchedGears: implementation and verification

## Code components

- `SketchedGears/SketchedGears.py`: add-in lifecycle, Sketch Create button, preselection, dialog, validation and command transaction.
- `SketchedGears/geometry.py`: standalone mathematics, a local expression network and expansion into inline expressions. No Autodesk imports.
- `SketchedGears/fusion_backend.py`: User Parameters, driving sketch dimensions, lines, construction geometry, CircularPatternConstraint and metadata.
- `SketchedGears/naming.py`: automatic unused internal prefixes and backend prefix validation. Since 0.14.4, user dialogs have no Name field; prefixes are used only for identity, native dimensions and metadata.
- `SketchedGears/rack_geometry.py`: rack profile, direction from three references and purely mathematical validation.
- `SketchedGears/rack_backend.py`: pitch-line attachment, lines with directed coordinate dimensions, measured backing height and RectangularPatternConstraint.
- `SketchedGears/rack_command.py`: separate Rack dialog and command lifecycle in the same add-in. The existing command is now called Cogwheel but retains its internal command ID.
- `tests/test_geometry.py`: local analytical and contour tests.
- `fusion_checks/SketchedGearsSmoke/`: integration test to run in Fusion, not a simulated API test.
- `fusion_checks/RackSmoke/`: separate native rack/Extrude test with horizontal, vertical and rotated references.
- `tools/render_preview.py`: regenerates the documentation SVG from the same mathematical model.
- `tools/SketchedGearsCleanup/`: separate Fusion script for converting old gear parameter links without recreating the contour.

## Mathematics

For tooth count `z`, module `m`, pressure angle `alpha` (default 20°) and backlash/tooth thinning `b` (default 0):

```text
d  = m * z                  pitch diameter, calculated information
rp = d / 2                  pitch radius
rb = rp * cos(alpha)        base circle radius
ra = rp + m                 tip radius
rf = rp - 1.25*m            root radius
beta = 2*pi / z             sector angle
inv(a) = tan(a) - a         a in radians

alpha_r = acos(rb / r)
half_tooth_angle(r) = pi/(2*z) - b/d + inv(alpha) - inv(alpha_r)
```

The analytical involute exists for `r >= rb`. The sampling interval is `max(rb, rf)` to `ra`. At the pitch circle, tooth thickness as arc length is `pi*m/2 - b`. Subtracting `b/d` from the half-angle rotates both flanks equally towards the tooth centreline. `b` is tooth thinning for one gear; at nominal centre distance, the gears' contributions add to the pair's circular backlash. No profile shift is used. [KHK on backlash and tooth thinning](https://khkgears.us/media/1n2lxhd5/gear-solutions_khk_a-primer-on-backlash-and-its-purpose-in-gear-designs.pdf).

Validation requires `0 < alpha < 45°`, `b >= 0`, a positive half-angle at the tooth tip and a root half-angle between 0 and `pi/z`. This prevents a collapsed tooth tip and a root outside its sector. It does not replace interference or strength analysis. The undercut risk indicator uses the idealized limit `z < 2/sin(alpha)^2` and therefore adapts to pressure angle.

The tooth centre direction is 45° relative to the sketch x-axis. This keeps all x and y distances from the centre positive for supported tooth counts. Each contour point receives a horizontal and vertical driving dimension to the selected centre point. The point can therefore remain movable without copying its placement into separate parameters.

The master contour starts on one sector boundary at the root radius, passes through the root fillet, flank, tooth tip, mirrored flank and root fillet, and ends on the other sector boundary. Reflection in `y=x` provides symmetry. The pattern rotates this open contour `z` times through 360°. One instance's endpoint mathematically coincides with the next instance's start point. Construction lines do not close the master contour and must not be extruded or patterned.

## Root fillet

The supported range is **8–128 teeth**. Local contour tests cover the entire range, and full patterns are tested specifically for 8, 10 and 24 teeth. At low tooth counts, the simplified root transition below is retained. Tool-generated undercut, profile shift and interference analysis against a mating gear are not included. Thus, 8 and 10 teeth can be generated as closed sketch contours, but gear-pair operation must be assessed separately. See [KHK on low tooth counts and undercut](https://khkgears.us/media/e5hdctid/gear-solutions_khk_addendum-modification-and-undercut.pdf).

For the root polygon corner `B`, preceding point `A` and following point `C`:

```text
u = normalize(A-B)
v = normalize(C-B)
theta = acos(dot(u,v))
trim = filletRadius / tan(theta/2)
circleCenter = B + normalize(u+v) * filletRadius / sin(theta/2)
tangentStart = B + u*trim
tangentEnd = B + v*trim
```

Points between the tangent points are calculated along the circle's short arc using sine interpolation. Six line segments approximate the arc. To prevent the fillet from consuming neighbouring segments:

```text
0 < filletRadius < 0.9 * min(length(A-B), length(C-B)) * tan(theta/2)
```

This rounds the sampled contour. It is not an exact involute-to-trochoid transition. More sampling points are not a free change: they increase solver load and may affect the available fillet radius as the first flank chord becomes shorter.

## Parametric persistence

Version 0.5 saves only `teeth`, `module`, `fillet`, `pressure_angle` and `backlash` as User Parameters. Version 0.4 used `pitch` instead of `module`. Pitch diameter becomes an inline expression `module * teeth`, including in the pitch circle's diameter dimension. The dialog displays the diameter in a read-only text box that updates during validation, even before a centre point is selected. Module is displayed in mm; internal Python and Fusion mathematics use cm, including for module.

The calculation network exists locally in Python while the object is created; helper calculations expand into model parameter expressions. Previously created coordinate dimensions are reused as references where possible. Two extra helper points represent the root corner and fillet centre and provide four standard coordinate dimensions. This avoids naive expansion that would produce expressions approaching 400,000 characters. The current test suite checks that coordinate expressions stay below 10,000 characters.

Expressions follow Fusion's unit rules: trigonometric arguments are angles, inverse trigonometric functions return angles and square roots receive dimensionless arguments. Calculated lengths are converted back to cm. Python mathematics uses radians for pressure angle; Fusion input and the User Parameter are displayed in degrees. Original input expressions are saved in the five favourite parameters. Standard sketch dimensions and pattern model parameters remain, but intermediate calculation nodes create no User Parameters of their own. The number of contour points and coordinate dimensions does not increase with the two extra inputs.

The cleanup tool upgrades metadata from schema 1 to 2, reuses existing coordinate dimensions and rewrites references to helper User Parameters. It replaces neither contour curves nor the Circular Pattern. Only User Parameters marked deletable by Fusion are removed; remaining dependencies are reported. Execution takes place in one command transaction. Conversion needs verification in Fusion, including Undo and survival of existing Extrude profiles.

New gears use schema 4, where `inputs` contains the five parameter names including `module`, and the backlash convention is stated explicitly. Old gears retain their existing expressions and diameter control. Schema 1 cleanup continues using the old mathematical model through a separate adapter, `build_legacy_tooth_from_inputs`, so the old Pitch Diameter input is never misinterpreted as Module. The adapter supports three or five diameter-based values. `build_tooth` and `build_tooth_from_inputs` now use Module as the second value; the latter accepts three values with default angle/backlash or all five.

The native CircularPatternConstraint receives an expression for quantity and 360° for the total angle. Only normal geometry is included in the pattern. The pitch circle and sector lines are construction geometry.

Metadata is stored using Attributes on the sketch and relevant entities. No Preview Custom Features are used. A command transaction is aborted through `executeFailed` if creation fails. All six creation commands, generic object editing and legacy parameter cleanup now batch their mutations with `isComputeDeferred`, including input dimensions. `sketch_compute.py` temporarily rolls the timeline back to immediately after the sketch if downstream features are active, then restores computation before restoring the timeline, including on failure. The shared `batched_sketch_compute` wrapper covers Cogwheel, Rack, the ring backend (Internal Gear, Timing Belt and Timing Pulley), Distance Line creation/reuse, editing and cleanup. Nested batches retain the outer batch's ownership. This follows Autodesk's [documented procedure](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_Sketch_isComputeDeferred.htm). Local tests verify restoration order; native performance and downstream Extrude behaviour still need verification in Fusion.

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
