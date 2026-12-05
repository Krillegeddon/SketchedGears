# Rack: mathematics and references

Introduced in version 0.6, simplified to sharp root corners in version 0.7. Local mathematics and expressions have been tested. The user verified creation in 0.6.5; version 0.7 and native edits after creation still need verification in Fusion.

## References and direction

Select a SketchLine, a SketchPoint on the line and a SketchPoint on the back. All must belong to the active sketch and lie in its xy-plane. The line does not need to be construction geometry and its state is not changed.

For the line's unit direction `e`, left normal `n`, start point `S` and back point `B`:

```text
a = dot(B-S, e)
h = dot(B-S, n)
travel = sign(a) * e
toothSide = -sign(h) * n
backHeight = abs(h)
world(x,y) = S + travel*x + toothSide*y
```

`a` and `h` must be nonzero: the point must unambiguously indicate travel direction and backing side. The result is independent of the order of the line's endpoints. The line length does not clip the contour; it is used as a direction reference. The back point's longitudinal projection does not determine the rack's end position.

Direction and side are determined when the command runs. The backend creates a construction guide in the selected travel direction. Since version 0.6.2, endpoints of the guide and longitudinal stations are constrained directly coincident to the pitch line. They share the pitch reference's start point and therefore lie on the same supporting line; no parallel constraints between these overlapping lines are needed. Point coordinates are built using these longitudinal stations and construction lines perpendicular to the guide, dimensioned with aligned dimensions. Local negative coordinates are stored as a sign times the positive native dimension. The validated contours' signs are preserved during supported parameter changes.

The start point is constrained coincident to the pitch line if it is not already attached. The back point is projected perpendicularly onto the pitch line using construction geometry. Since 0.6.5, a second construction line is created through Back Point, perpendicular to the projection and thus parallel to the pitch line. The two rear corners lie on their respective normals and are constrained coincident to this backing line. No height User Parameter or feedback through driven dimensions is used. The previous driven-dimension chain is generally supported according to [Autodesk's documentation](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sketch/files/SKT-CREATE-DIMENSIONS.htm), but caused a solver error in the user's model and has been replaced here.

## Tooth profile

Locally, the pitch line is `y=0`, tooth direction is `+y` and the first flank's pitch crossing is `(0,0)`. For module `m`, pressure angle `alpha` and tooth thinning/backlash `b`:

```text
p = pi*m                   linear tooth pitch
s = p/2-b                  tooth thickness along the pitch line
ha = m                     addendum
hf = 1.25*m                dedendum

left root corner = (-hf*tan(alpha), -hf)
left pitch crossing = (0,0)
left tooth tip = (m*tan(alpha),m)
right tooth tip = (s-m*tan(alpha),m)
right pitch crossing = (s,0)
right root corner = (s+hf*tan(alpha),-hf)
```

The flanks are straight, as on a standard straight rack, rather than involutes as on the circular gear. Root corners are sharp. The contour consists of the left root corner, selected start point, left tooth tip, right tooth tip, right pitch crossing, right root corner and the next period's left root corner. These seven points produce six normal line segments. The start point is used directly, splitting the left flank where it crosses the pitch line, with the root slightly behind this point.

The open master segment runs from the left root corner to the corresponding point one pitch later. Normal lines are repeated with a native RectangularPatternConstraint, spacing `p`, quantity `teeth` and only one row. The original is included in the quantity. Backing and end lines are not part of the pattern; they follow the total span `teeth*p` and close the contour with three normal lines.

Four User Parameters are saved: `teeth`, `module`, `pressure_angle`, `backlash`. All other calculations are expanded inline or reference existing model dimensions. Metadata uses schema 5, `kind: rack` and `rootProfile: sharp`. The cleanup tool for old gears does not process new racks. The gear's five inputs and fillet calculations remain separate and unchanged.

## Validation

- Integer tooth count 1–128 and positive module.
- `0 < alpha < 45°`, `b >= 0`.
- Positive tooth tip width: `s-2*m*tan(alpha) > 0`.
- Positive root gap: `gap = p-s-2*hf*tan(alpha) > 0`.
- Backing height `H > hf`, leaving positive material behind the root.

All numbers must be finite. Some pressure angles within the general angle limit do not work with the standard tooth depth and other values; the dialog rejects these combinations. No fillet limits, tangent circles or fillet points are calculated for the rack.

## Test status and limitations

Local tests cover four horizontal directions, reversed endpoint order, vertical and rotated lines, the first pitch crossing, tooth pitch and thickness, sharp symmetrical roots, absence of fillet parameters/calculations, closed contours without self-intersections and reevaluation of the same inline expressions with all four inputs and the reference height changed.

`fusion_checks/RackSmoke` must be run in Fusion to verify native patterns including quantity 1, later edits, measured backing height and Extrude volume in six direction cases. It has not been run here. Undo/Redo, Cancel, saving/reopening and operation with the add-in disabled also need manual verification. Moving Back Point across the pitch line or across the perpendicular through the start point to reverse an existing rack automatically is not included. References and the native solver should retain the originally selected branch; delete and recreate for the opposite direction.

## Primary sources

- [KHK: rack technical information, including p = pi*m](https://khkgears.net/pdf/rack-tech.pdf)
- [KHK: standard addendum/dedendum and root clearance](https://khkgears.net/new/gear_knowledge/gear-nomenclature/root-clearance.html)
- [Autodesk: createRectangularPatternInput](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_GeometricConstraints_createRectangularPatternInput.htm)
- [Autodesk: RectangularPatternConstraintInput](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_RectangularPatternConstraintInput.htm)
- [Autodesk: PatternDistanceType](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_PatternDistanceType.htm)
- [Autodesk: CoincidentConstraint](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_CoincidentConstraint.htm)
- [Autodesk: MidPointConstraint](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_MidPointConstraint.htm)

The Preview property `SelectionCommandInput.isUseCurrentSelections` is not used. Preselection is handled by classifying and filling selections during command activation using released API functions.

## Troubleshooting selection and duplicate constraints (0.6.1)

Selection changes are handled in `inputChanged`, setting `hasFocus` to the next empty selection when a selection is complete. Initial focus is chosen after restoring preselection. `validateInputs` only changes validity/status and must not move focus, since that could prevent the user from selecting another field manually. Events from status/information text are ignored and reentry is guarded. The preselection flag is locked before changing selections so nested activate events do not reset the dialog again. [Autodesk describes inputChanged and validateInputs](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_Command.htm), and [hasFocus on selections](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_SelectionCommandInput.htm).

The start point's existing attachment to the pitch line is also checked through chains of coincident points. Existing parallel/perpendicular relations are checked before adding the same relation. Coordinate aliases share the same longitudinal station instead of creating overlapping helper lines. Build steps are annotated in error messages. The reported text "failed to create offset: Constraint has already been applied" is insufficient to identify the operation that caused the error; the rack backend does not explicitly call an offset method. The new build-step message and Fusion log traceback are needed if the error recurs.

Manual verification must cover preselection of 0, 1, 2 and 3 references, selecting Back Point after filling Pitch Line/Start Point, changing/clearing selections, Cancel and reopening. Local focus-policy and graph-traversal tests do not replace this UI verification in Fusion.

## Overlapping longitudinal guides (0.6.2)

After selection started working, the same generic constraint/offset error was reported again. Parallel constraints for guides that already share a start point on the pitch line have been replaced with endpoint coincidence to the pitch line. Helper-line endpoints are created as separate SketchPoint objects before the lines. Placement therefore does not depend on point inference in `addByTwoPoints`. This avoids parallel constraints between overlapping lines, but the root cause of the user's error remains unconfirmed without a complete build-step message or a Fusion run.

The RackSmoke case now uses a separate point inside the pitch line, already coincident to it, matching the user's image. One case uses a chain of coincident points. These native regressions are prepared but have not yet been run in Fusion.

## Confirmed failing step: start point coincidence (0.6.3)

The user's error text now shows that the failure occurs in "connecting Start Point to Pitch Line", before guide and tooth geometry. Fusion specifically responds "Constraint has already been applied to the selected sketch object" when adding coincidence. The previous traversal of CoincidentConstraint/MidPointConstraint is therefore insufficient to detect the existing attachment in this document.

Topologically connected curves are now also checked through SketchPoint.connectedEntities. If the add-in still attempts to add the relation, only the explicit already-applied error is accepted, and only when the point remains on the selected pitch line within tolerance after the call. Other RuntimeError exceptions, generic offset errors and points outside the line are rethrown and abort the transaction. Local regression tests use the user's exact error text, check both branches and ensure other errors are not hidden. Native Fusion execution still needs verification.

According to [Autodesk's documentation](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_SharedPointCoincident.htm), SharedPointCoincident is a UI selection object for a shared point, not an actual constraint in the collection. It is therefore not treated as a CoincidentConstraint.

## Null collections at the native API boundary (0.6.4)

After 0.6.3, "NoneType object is not iterable" was reported in the same start-point step. Loops over `connectedEntities` and `geometricConstraints` always assumed a collection. All three such loops in the rack backend now normalize `None` to an empty collection; graph traversal does the same if a neighbour list is missing. A test adapter with API objects returning null runs the actual backend functions for start-point and perpendicular constraints. It also covers the user's previous already-applied error after the null check and ensures other solver errors are still rethrown. It does not simulate Fusion's solver or replace native verification.

## Backing through direct geometry (0.6.5)

The next error was reported as VCS_SKETCH_SOLVING_FAILED while placing `back_right_x`. That label covered both the corner's x and y placement; the image could not establish exactly which internal dimension caused the failure. The feedback chain from driven height to two driving corner dimensions has been replaced with direct coincidence to a backing line through Back Point. The line is oriented with two perpendicular relations (through the projection), so no parallel constraints between overlapping longitudinal guides are reintroduced. The line's helper length is one tooth pitch and does not affect the rack's span.

Rear corners no longer have their own y-length dimensions. Their x stations still control length, while the intersection with the backing line determines height. The standalone mathematical model's height is used only for validation and initial placement in this branch. Error reporting now distinguishes adding a dimension, setting its expression, orienting a normal and attaching a rear corner to the backing line. Fusion verification, including Back Point changes and Extrude, remains outstanding.

## Rack fillet removed (0.7)

Fillet has been removed from the dialog, parameter set, validation and rack geometry calculations. The rack uses the generic ParametricShape class and no longer initializes the gear's Tooth or a dummy fillet. `create_input_parameters` takes the rack's four input keys explicitly, while the gear continues to use its five by default.

The master contour decreases from 18 to 6 segments. The two helper points for the root corner/fillet centre and all fillet points are removed; the root corner is instead part of the normal geometry. The performance effect in Fusion has not yet been measured. Existing 0.6 racks are not modified automatically; the new topology applies to new racks. Earlier troubleshooting sections above describe historical versions.
