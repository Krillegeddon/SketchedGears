# Internal Gear — fitted-spline construction, version 0.18.0

## Scope

A rigid ring gear with internal involute teeth, created from a centre point in the active sketch. Inputs: Number Of Teeth, Module, Root Fillet Radius, Pressure Angle, Backlash and Back Thickness. The ring material is extruded between the toothed inner contour and the outer circle. Ring gears from earlier versions (42 sampled lines per tooth, `ring_backend.py`) are not converted; that backend has been removed.

## Model

Metric, unshifted. Lengths in cm, angles in radians (`internal_geometry.py`):

```text
d = m z,  rp = d/2,  rb = rp cos(alpha)
ra = rp - m                          tip (inside)
rf = rp + 1.2 m + 0.0508 mm          root (outside), the cogwheel's dedendum
rS = rp + m                          top of the involute flank
outer = rf + Back Thickness
theta0 = pi/(2z) - b/(2d) - inv(alpha)
phi(r) = theta0 + inv(alpha_r)       left flank polar angle from +Y
psi(r) = theta0 + tan(alpha_r)       outward tangent direction
```

The tooth widens outwards, the opposite of a cogwheel tooth. `rS = rp + m` is the highest radius a standard pinion's tip reaches at nominal centre distance, so the involute covers all contact. Above `rS` a line tangent to the involute at `S` continues outwards to a root fillet that is tangent to it and to the root circle from inside: the cogwheel's closed form with `rf + f` replaced by `rf - f` (`F = cN + uD`, `u = sqrt((rf - f)^2 - c^2)`, `R = F rf/(rf - f)`). Validity: the line keeps at least `0.025 m` and `R` stays within `0.95 pi/z`; `internal_fillet_limit` finds the largest fillet by bisection (0.31 mm at 64 teeth, module 1 mm, 20°).

Backlash is the TOTAL circular backlash of the gear pair: the ring is thinned by `b/2` at the pitch circle, like the cogwheel, so a ring and a pinion with the same value mesh with exactly that backlash.

The tip must lie outside the base circle: `z > 2/(1 - cos(alpha))`, at least 34 teeth at 20° and 63 at 14.5°. Up to 128 teeth.

## Sketch

`internal_backend.py` runs the cogwheel's `_ToothBuilder` (fusion_backend.py) on this tooth. The point names, curves, dimensions and mirror are identical to the cogwheel's; see [implementation.md](implementation.md#sketch-construction-and-dimensions):

```text
X --root arc (centre O)--> R --fillet arc (centre F)--> L --line--> S
  --fitted spline S, P1..P7, Q--> Q --tip arc (centre O)--> Q'
```

Here the spline runs inwards from `S` to `Q`, and the handle directions point along it. Per tooth: 9 curves, 31 dimensions, one construction centreline, no radius, parallel or Equal constraint. A normal outer circle with a diameter dimension bounds the ring; a construction pitch circle is kept. Metadata: kind `internal-gear`, profile `internal-involute-fitted-spline-v1`, `backlashConvention`, handle modes, master and spline tokens.

## Gear pairs

The mating gear needs the same module and pressure angle. Nominal centre distance for unshifted gears is `(d_ring - d_pinion)/2`, for example 20 mm for 64 and 24 teeth at module 1 mm. Interference between a specific pinion and the ring (involute, trochoid, assembly) is not checked; see [KHK's technical information](https://khkgears.net/pdf/internal-tech.pdf).

## Verification

`tests/test_internal_geometry.py`: radii, involute points against an independent formula, tooth thickness and backlash at the pitch circle, rolling contact with a cogwheel on a common line of action, fillet tangency, handle candidates, pattern closure without crossings, expressions for all six inputs, fillet limit boundary and invalid inputs. `tests/test_internal_backend.py`: the real creator against the fake API (topology, outer circle, dimension plan, every expression against the drawn geometry, edit vs fresh). `tools/render_internal_preview.py` draws the 64/24 pair at nominal centre distance. `fusion_checks/InternalGearSmoke/` extrudes a ring and changes all six parameters; not yet run in Fusion.
