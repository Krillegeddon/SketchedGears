# Internal Gear — version 0.9

The ring gear geometry still applies. From 0.12, Timing Belt/Timing Pulley replaces the separate old Belt feature; references below to the belt's wrapped-rack model describe the historical 0.9 implementation.

## Scope

A rigid ring gear with internal involute teeth, created from a centre point in the active sketch. Number Of Teeth, Module, Root Fillet Radius, Pressure Angle, Backlash and Back Thickness are entered in the dialog. Pitch Diameter is displayed as information. The same six parameter fields as Belt are used, but the tooth flanks are calculated with a different model.

Existing objects are not modified. The ring material is extruded between the toothed inner contour and outer circle. The centre region is also a closed profile, but is not the ring gear.

## Model

Metric, unshifted gear. Internal lengths are in cm and angles in radians:

- Pitch diameter `d = mz`, pitch radius `rp = d/2`.
- Base circle `rb = rp cos(α)`.
- Internal tooth tip radius `ra = rp - m`.
- Internal root radius `rf = rp + 1.25m`.
- Outer radius `rf + Back Thickness`.
- Involute function `inv(φ) = tan(φ) - φ`.
- Pressure angle at an arbitrary radius `φ(r) = acos(rb/r)`.
- Tooth half-angle `h(r) = π/(2z) - backlash/d - inv(α) + inv(φ(r))`.

The sign before the involute function is reversed compared with an external gear. The tooth widens towards larger radii. At the pitch circle, tooth thickness is `2rp h(rp) = πm/2 - backlash`. Backlash means tooth thinning for this ring gear, not the total backlash of the gear pair.

The master sector is centred at 45° to keep coordinate dimensions positive. The left root to left tip is sampled with 12 flank segments. Six line segments approximate each root fillet and four segments the tooth tip. The right half is mirrored exactly in y=x. This gives 42 normal line segments per master sector. A native circular pattern closes the inner contour. The construction pitch circle and a normal outer circle follow module and tooth count.

The root fillet is a tangent circle between the root chord and the first sampled flank segment, not a tool-generated trochoid. Roots, tips and flanks are approximated with lines. This feature is not a certified manufacturing model.

## Limits and gear pairs

The implementation only accepts tooth tips outside the base circle: `rp-m > rp cos(α)`, hence `z > 2/(1-cos(α))`. At 20°, this means at least 34 teeth; at 14.5°, at least 63. There is no radial fallback extension below the base circle. The upper sketch limit is 128 teeth. Positive module, root fillet radius and back thickness are required. The dialog also rejects overly narrow tips, overlapping roots and fillets that do not fit.

This validates one object's contour, not interference in a complete gear pair. The mating gear needs the same module and pressure angle. Nominal centre distance for unshifted gears is `(d_ring - d_pinion)/2`. For example, 64 and 24 teeth with module 1 mm give a 20 mm centre distance. In contact, both rotate in the same direction when their axes are fixed.

[KHK's technical information](https://khkgears.net/pdf/internal-tech.pdf) explains that permissible mating gears depend on interference and tooth counts. [KHK's discussion of internal gears](https://khkgears.us/media/beqhhrye/gear-solutions_khk_internal-ring-gears-design-and-considerations.pdf) distinguishes involute, trochoid and assembly interference. Our simplified root profiles mean catalogue limits should not be interpreted as a guarantee for our model. The feature takes no mating gear reference and therefore does not automatically check these pair conditions.

## Code and persistence

- `internal_geometry.py`: Autodesk-independent mathematics and expression graph.
- `internal_command.py`: selection, dialog, validation and command transaction.
- `internal_backend.py`: adapter to `ring_backend.py`.
- `ring_backend.py`: shared native creation for Belt and Internal Gear. Belt retains its model, inputs and metadata schema 6. Internal Gear uses schema 7, kind internal-gear.

Six User Parameters are saved: teeth, module, fillet, pressure_angle, backlash, back_thickness. Derived calculations expand into standard dimension expressions, with two helper points for shared root calculations. Points are created in expression graph order so earlier coordinate dimensions can be reused and expressions stay short. No parameters or contour lines need to be deleted and recreated when an input changes.

## Verification

Local tests cover radii, wall thickness, tooth thickness at the pitch circle, correct involute direction, sector closure, self-intersections, validity limits and the same saved dimension expressions after changing all six parameters.

A separate analytical contact test uses a shared line of action for a 64-tooth ring and a 24-tooth Spur Gear. It evaluates the actual flank expressions at several contact points and checks that angular changes satisfy `r_pinion Δθ_pinion = r_ring Δθ_ring`. This verifies the involutes' rolling relationship; it does not test fillet/tip collisions over a full revolution or physical printing.

`tools/render_internal_preview.py` generates a visually checked SVG of the same 64/24 contours at nominal centre distance. `fusion_checks/InternalGearSmoke/` creates a new unsaved Fusion document, extrudes the ring profile and tests volume and feature status after changing the six parameters. The script is prepared but has not been run here. The native solver and preservation of the Extrude profile still need testing in Fusion.
