# Timing Belt — native four-curve construction, version 0.15.0

## Current Timing Belt construction

The new Timing Belt follows the user's manual sketch: two true concentric arcs and two straight flanks in each tooth period. Root land and tooth-root sectors are both `PI / teeth` radians, or half a pitch. There is no 0.53 width ratio in this belt model. Pitch remains on the backing midline.

`belt_arc_geometry.py` owns the pure mathematical definition and validation. Its five inputs are teeth, module (UI Pitch divided by PI), backing thickness, radial tooth height and flank angle. The angle defaults to 20 degrees and is measured against the inward radial ray at a tooth root.

For pitch radius `P`, root radius `R`, tip radius `r`, tooth height `h`, tooth count `N` and flank angle `phi`:

```text
P = module*N/2
R = P-thickness/2
r = R-h
outer_radius = P+thickness/2
root_angle = PI/N
delta = asin(R/r*sin(phi))-phi
tip_angle = PI/N-2*delta
L_near = h*(R+r)/(R*cos(phi)+sqrt(r*r-R*R*sin(phi)*sin(phi)))
```

The final expression is the rationalized short root of the line/circle intersection equation. A long cross-ring chord cannot satisfy the length `L_near`. The input is rejected if the tip reaches the centre, the ray does not intersect the tip circle, or the tip angle is nonpositive. Circumference and exact circular-sector areas are calculated without polygon approximation.

`belt_backend.py` creates the two arcs through [addByCenterStartSweep](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_SketchArcs_addByCenterStartSweep.htm), with positive CCW sweeps. It connects the actual arc endpoints with the flanks, adds three construction radii and one full circular pattern of the **four profile curves only**. All arcs share the selected centre point. The reference centre is not fixed.

The native driving constraints are: Vertical on the first guide; Equal on the first/last guides; root and tip radius dimensions; two half-period angular dimensions; one short-flank aligned length; and Equal on the two flanks. There are no coordinate helper points/dimensions. [Angular dimension text locations](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_SketchDimensions_addAngularDimension.htm) are placed inside the required acute sectors. The existing five sketch-input carriers, construction pitch circle and normal outer circle retain input expressions and the Edit Object workflow.

New profile ID: `half-pitch-circular-arcs-v1`. Four source-curve tokens are stored for native diagnostic identity checks. One flank retains the master-tooth attribute used for belt-ring recognition; all four contour curves are selectable by Edit Object. The existing Extrude intent/rebinding fingerprint now includes Flank Angle. No new update listener or geometry-redrawing callback was introduced.

**Scope:** only new Timing Belts use this construction. The sampled `belt_geometry.py` remains for old saved-object validation and legacy diagnostics. The matching Timing Pulley (0.17) is described in the next section. Physical fit is unverified. There is no automatic conversion of older belt or pulley sketches.

**Verification:** 181 local tests pass, including native API-boundary calls, angle-field switching/editing, persisted driver expressions and profile-recovery fingerprints. Mathematical checks cover every integer count 8–512 and enforce the short flank, correct angle/radii and closed sector seam. These are not Fusion solver tests. `fusion_checks/BeltSmoke/` checks a free centre, four-curve pattern counts, retained source/Extrude identity and exact volume through the user's tested counts up to 285, plus all five input changes. It records the native result before invoking the existing recovery. Fusion execution and physical printing have not been performed here.

## Timing Pulley — half tooth, mirrored and patterned, version 0.17.0

Profile ID `half-pitch-straight-groove-v1`. Math in `pulley_geometry.py`, sketch in `timing_backend.py` (`_PulleyBuilder`, a subclass of the cogwheel's `_ToothBuilder`).

**Bending model.** As before, the belt's backing midline keeps its length. A belt point at arc length `x` along the midline and depth `u` below it lands at angle `x/rp` and radius `rp - u` on a pulley with `rp = z*m/2`. The pulley's grooves are the belt's teeth under this mapping.

**Belt tooth seen along the midline.** The arc belt's tooth root spans half a pitch: `x = ±p/4` at depth `t/2`. Its tip depends on the belt's own print radius: with flank angle `phi` the straight (rack) belt has tip half-width `b = p/4 - h*tan(phi)` at depth `t/2 + h`, and a belt printed with N teeth is narrower (for 5 mm pitch, h = 1.2 mm, 20°, N = 64: 0.788 mm against 0.813 mm). The pulley uses the straight belt, the widest tip any belt of these inputs has, so it needs no belt tooth count.

**Pulley tooth.** One pulley tooth (the land between two grooves) points along +Y. With clearance `c`, `rl = rp - t/2 - c` and `rg = rl - h`:

```text
A  land corner:   radius rl, angle pi/z - (p/4 + c)/rp = pi/(2z) - c/rp  from +Y
B  floor corner:  radius rg, angle pi/z - (b + c)/rp                     from +Y
G  groove middle: radius rg, angle pi/z                                  from +Y
```

Left half: groove floor arc `G → B` (centre O), straight flank `B → A`, land arc `A → K` over the top. Straight flanks are exact at the corners. Bent around the pulley, the belt's straight flank stays on the groove side of the line `AB` (to about 1e-14 cm in the tests), so the belt never overlaps the pulley at zero clearance. Positive `c` lowers land and floor radially and widens the groove by `c` per side along the pitch line; pitch diameter is unchanged.

**Sketch.** As for the cogwheel: arcs are created from coordinates and joined with one coincident per joint; nothing has two nearby solutions.

| Entity | Left half | Right half |
|---|---|---|
| `B` | horizontal + vertical | symmetric about the centreline |
| `A` | horizontal + vertical | horizontal, reusing the left dimension (the land arc fixes its height) |
| `G` | horizontal only (the floor arc's radius comes from `B`) | horizontal, reusing the left dimension |
| Centreline `O–K` | construction, vertical, `K` on the land arc | |

Seed of the pattern: left floor arc, left flank, land arc, right flank, right floor arc (5 curves). 7 dimensions, 1 symmetry, 7 coincidents. Six sketch-owned inputs: teeth, clearance, module (UI Pitch / PI), thickness (belt backing), tooth_height and flank_angle. Five legacy inputs get the belt's default 20°. Old pulleys keep their sampled profile; Edit Object still edits them with the old builder.

**Verification.** `tests/test_pulley_geometry.py`: radii and corner angles, bent belts (N 20–512, flank angle 0–30°) against pulleys (z 8–200) without overlap, clearance, pattern closure without crossings, exact area, expressions. `tests/test_pulley_backend.py`: the real creator against the fake API (dimension plan, every expression against the drawn geometry, edit vs fresh). Native: `fusion_checks/TimingSmoke/` (volumes against `pulley_area`) and `fusion_checks/ProjectedCenterSmoke/`. Not yet run in Fusion.

## Previous sampled timing family (0.12–0.16)

The remainder documents the old belt model and the old sampled Timing Pulley.


The timing UI now accepts **Pitch** directly (default **5 mm**) for belts and pulleys. The editor displays pitch for existing timing objects as well. The internal geometry and stored module values described below remain module-based: `module = pitch / PI`. User expressions are converted at the UI boundary and remain linked. Standard gear/rack/internal-gear Module fields are unchanged.

## Two matching products

**Timing Belt** replaces Sketched Belt. **Timing Pulley** is a new feature for belt drives. The standard Cogwheel, Rack and Internal Gear retain their previous mathematics. The timing family must not be combined with their profiles.

Belt takes a centre point, Module, Number Of Teeth, Thickness and Tooth Height. Tooth Profile is read-only **Trapezoidal**. Timing Pulley takes its own centre point, Number Of Teeth, Module, Belt Thickness, Tooth Height and Clearance. All inputs are independent; no belt reference is saved. Shared User Parameter expressions can be entered manually in the corresponding fields.

Module is a convenient way to specify pitch `p=πm`. Industrial timing profiles normally specify pitch and a defined profile family; arbitrary module, backing thickness and tooth height do not make a standardized T5 or GT2 product.

## The profile actually implemented

Profile ID: `trapezoidal-40-v1`.

- The trapezoid's included flank angle is 40°, or 20° per side.
- The flat tooth root width is `w=0.53p`.
- The flat tooth tip width is `w_tip=w-2H tan(20°)`.
- H is Tooth Height, t is Thickness (continuous backing only, excluding tooth height).
- Tooth pitch is measured on the backing centreline, assumed to be the effective neutral line.
- The timing family has no selectable pressure angle, backlash or fillet fields.
- Root and tip corners are sharp. Circular arcs and curved flanks are approximated with four line segments per part, totalling 20 segments per master period.

The 40° angle and width ratio are inspired by T5: [SDP/SI's profile overview](https://sdp-si.com/D815/D815-Reference-Section.pdf) shows 40° and a 2.65 mm root width at 5 mm pitch. This is **not** a full implementation of the standard's radii, tolerances or pulley tooling. The first version promises compatibility within its own geometric model, not with purchased T5/HTD/GT2 parts.

Defaults: belt tooth count 64, Module `5 mm / PI` (5 mm pitch), Thickness 2 mm, Tooth Height 1.2 mm. This gives a T5-inspired tooth width but arbitrary backing; the profile is therefore shown as custom. The timing pulley defaults to 12 teeth and Clearance 0.1 mm. Both support 8–512 teeth, within the contour's other validity limits. 200-tooth timing pulleys are supported; the corresponding performance limit for standard Cogwheel is unchanged.

## Shared geometry

For a belt with N teeth:

`R_belt = N*p/(2π) = Nm/2`

`backing_inner = R_belt-t/2`

`backing_outer = R_belt+t/2`

`tooth_tip = R_belt-t/2-H`

One period in the neutral line's arc coordinate runs from `x=-p/2` to `x=p/2`. Tooth root corners lie at `x=±w/2`; tip corners at `x=±w_tip/2`. The angle is `45°+x/R_belt`. Visible points lie in the first quadrant relative to the centre point. The pitch circle is construction geometry; the outer circle and toothed inner contour bound the belt material.

For a Timing Pulley with z teeth:

`R_wheel = z*p/(2π) = zm/2`

`land_radius = R_wheel-t/2-C`

`groove_radius = R_wheel-t/2-H-C`

`groove_half_root = w/2+C`

`groove_half_tip = w_tip/2+C`

Angles are calculated using the same x coordinates along the neutral line, but divided by `R_wheel`. C is Clearance: radial clearance and nominal widening per side at the pitch line. C is not an exact constant normal offset to every flank; actual flank spacing is affected by curvature. C does not change pitch diameter.

At C=0, the timing pulley's contour is exactly the inner contour of the belt virtually bent around this pulley, with the same sampled points. Belt material lies outside the contour and pulley material inside. Positive C makes the pulley smaller and widens its grooves. No separate outer circle may create a circular body that fills the grooves; the pulley's only normal outer contour is the circular pattern. The pitch circle is construction geometry. The user draws any shaft/centre hole.

## Why this works for different tooth counts in the model

When the same belt bends from the print radius to another radius, we assume length is preserved along the backing centreline. A point at distance u inward from this line moves from `R_belt-u` to `R_wheel-u`, while its local angle changes from `x/R_belt` to `x/R_wheel`. The timing pulley is constructed using exactly this mapping.

The same definition can therefore produce 12-, 24- or 200-tooth timing pulleys without the belt needing a mating-pulley parameter. Changing belt tooth count changes belt length/print diameter, but not pulley diameters. The pulley's pitch circle lies outside its tooth tips/lands, unlike a standard Spur Gear.

This is a consistent **geometric bending model**, not a verified material model for TPU. Tooth stiffness, large deformations and pretension can shift the neutral line. The model omits reinforcing cords, shrinkage and manufacturing tolerances. A test print is required. The user must also check total belt length and a feasible path around the chosen pulleys; a 64-tooth belt cannot wrap around a 200-tooth pulley. Paths, centre distances and pretension are not calculated here.

## Storage and editing

Belt stores four sketch-owned input dimensions: teeth, module, thickness, tooth_height. Timing Pulley stores five: teeth, clearance, module, thickness, tooth_height. The pulley's thickness is belt backing thickness, not pulley body thickness. It is needed for `land_radius = R_wheel − thickness/2 − clearance`. This follows from the chosen centreline model for TPU. The belt tooth count is not needed for the pulley profile.

No User Parameters are created automatically. Entered expressions such as `DriveModule` are saved and encoded in native sketch dimensions. The user can use the same User Parameter on several objects; otherwise the objects are independent. No source reference, global update event or timeline order between objects is needed.

Edit Object displays all the respective inputs and preserves contour lines and patterns. No gear symbols are created. Older definitions are not migrated.

## Code and verification

`belt_geometry.py` describes both profiles. `belt_backend.py` and `timing_backend.py` call `ring_backend.py` with their respective independent inputs. `belt_command.py` and `timing_command.py` provide the dialogs. `sketch_storage.py` and `sketch_editor.py` store and edit them.

Local tests check neutral-line pitch, thickness, tip/root widths, sector closure and self-intersections. Points from the same 64-tooth belt are mapped to 8/12/24/200/512-tooth pulleys and compared with the actual contour at zero clearance. Positive clearance is checked against the polygon contour of the virtual mesh. Tests check five independent pulley inputs, creation without a belt, editing without a source and that editing a belt does not affect an independent pulley.

`fusion_checks/TimingSmoke/` creates a new unsaved document, extrudes a belt and two pulleys and edits the objects independently. The script has **not been run in Fusion here**. The native solver, preserved Extrude and physical TPU fit need testing.

## Background

The previous belt used a bent rack with its pitch line within the tooth height. The user's TPU test produced teeth too closely spaced around a standard Cogwheel. A later proposed compensation for a single pulley did not meet the goal of the same belt fitting different pulley sizes and is not used. Version 0.12 therefore replaces both belt model and mating profile with a separate timing concept.

Sources: [SDP/SI on profile geometry](https://sdp-si.com/D815/D815-Reference-Section.pdf), [SDP/SI on pitch line and pulley diameter, section 8](https://sdp-si.com/D820/PDFS/Technical-Section.pdf). A standard belt has its load-bearing cord at the pitch line; choosing the centreline of our homogeneous TPU backing is our own simplified assumption.

## Length Constraint

Use **Create → Sketched Gears → Length Constraint**, directly below **Timing Belt**,
to set a normal line length dimension from pitch and belt/pulley tooth counts.
The approximate open-belt formula and signed Length Adjustment replace the old
Timing Distance Line workflow. No helper geometry is created.
[Usage, approximation and adjustment](../README.md#length-constraint).

The former Timing Distance Line command and its entry in Edit Object have been
removed. Existing native dimensions in saved documents are left intact; use a
new ordinary line with Length Constraint for new setups. The earlier solver
code remains only for legacy document handling and regression checks.
