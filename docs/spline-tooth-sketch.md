# Spline tooth sketch: spec for the new Cogwheel profile

Status: implemented in version 0.16.0 (2026-12-15), with the corrections listed under
"Implementation notes and corrections" at the end. Native Fusion verification is pending.

## Goal

Replace the current tooth contour in `geometry.py` / `fusion_backend.py` with a much
lighter sketch:

- **Today:** about 12 flank segments + 6 fillet segments + 4 tip segments per half tooth,
  all straight lines, each point with two coordinate dimensions, a 45° tooth orientation
  and construction geometry. The sketch ends up with a huge number of points and dimensions.
- **New:** a few named points with x/y coordinates only, joined by **arcs, one line and
  one fit-point spline per flank**. The result is one continuous closed profile.
  **No construction lines.**

The user drew the target half tooth by hand in Fusion, and it works.

## Coordinate convention

- Gear centre `O` is the selected centre point. All coordinates are relative to `O`.
- The tooth centreline is the **+Y axis**. The tip midpoint `K` lies on it.
- The formulas below describe the **left flank**. `X` values are **positive distances to
  the left**, so in a normal sketch the points sit at `(-X, Y)`.
- The right flank is the mirror image: the same expressions with x flipped.
- Polar angle `phi` is measured from +Y towards the left: `x = r*sin(phi)`, `y = r*cos(phi)`.

## Inputs

These are the plugin's existing inputs. In the user's own sketch they are User Parameters
with the names in brackets.

| Symbol | Meaning | User's parameter name |
|---|---|---|
| `z` | tooth count | `SmallGear_T` |
| `m` | module | `Gear_Module` |
| `alpha` | pressure angle | `Gear_PAngle` |
| `b` | backlash | `Gear_Backlash` |

Each input can be a hard-coded value **or** an expression or parameter name (for example
`Gear_Module`). The existing machinery in `input_expressions.py`, `local_parameters.py`
and `InlineExpressions` handles this, so keep it. The formulas below must be generated
around whatever expression the user typed, exactly as today.

## Derived quantities

```text
rp = m*z/2                      pitch radius
rb = m*z*cos(alpha)/2           base radius
ra = m*(z+2)/2                  tip radius
rf = m*z/2 - (1.2*m + 0.0508 mm)   root radius (0.16.4: Fusion SpurGear convention,
                                   replacing ISO 1.25*m; see implementation notes)
inv(a) = tan(a) - a

theta0 = PI/(2z) - b/(2*m*z) + inv(alpha)       # half-tooth angle at the base circle
alpha_r(r) = acos(rb/r)
phi(r)  = theta0 - inv(alpha_r(r))               # involute polar angle at radius r
psi(r)  = theta0 - tan(alpha_r(r))               # direction of the involute tangent at r
                                                 # (angle from +Y, same sense as phi)
                                                 # CORRECTED: an earlier draft subtracted alpha
                                                 # once more; theta0 already contains inv(alpha).
```

In Fusion expressions the unitless radian terms are converted with `* 360 deg / (2*PI)`,
or with `* (1 rad)` as the existing code does. Either works.

## Points (left half)

![Point map](spline-tooth-points.svg)

*Point map drawn from the formulas below (z=24, m=2, α=20°, f=0.76 mm, fillet exaggerated).
Regenerate it from the same math if the geometry changes.*

**Decided:** start with `max()`, put a **tangent root fillet (arc)** in place of the sharp
corner at `Y`, and keep the same topology for every tooth count. `Y` is **not drawn**; it
only shows where the old corner was.

### Spline start

```text
f     = root fillet radius (the existing `fillet` input)
delta = 0.05 * m                              # minimum length of line LS
rS    = max(rb, sqrt(rf^2 + 2*rf*f) + delta)  # spline start radius
```

`sqrt(rf^2 + 2*rf*f)` is the radius where the fillet meets a radial line. Adding `delta`
keeps line `LS` from ever reaching zero length.

### Line LS: along the involute tangent at S

```text
pS  = phi(rS)                        # polar angle of S
psi = psi(rS)                        # direction of line LS (and of the S handle)
S   = (rS*sin(pS), rS*cos(pS))
D   = (sin(psi), cos(psi))           # unit vector along the line, outwards
N   = (cos(psi), -sin(psi))          # unit normal, pointing into the tooth space
```

- **Normal case (`rS = rb`, most gears up to about z = 40 at 20°):** `psi(rb) = phi(rb)`, so
  the line is **radial**. This is exactly the user's sketch.
- **`rS > rb` (large z, root circle near or above the base circle):** the line is the
  involute's own tangent at `S`. The spline then joins the line **tangent-continuously
  (G1)**. A radial line would leave a kink of up to about 15° at `S`. CORRECTED: the
  involute curves towards the tooth, so the tangent line gives slightly MORE material
  than the involute between `rb` and `rS` (up to about 0.1 mm per module 1 near `rb`).
  Inside the active contact zone (checked against a rack, the worst case) the excess is
  below 1 µm per module 1, so it causes no practical interference.

### Fillet points (closed form, no iteration)

```text
sn = S·N = S_x*cos(psi) - S_y*sin(psi)          # distance from O to the line (signed)
c  = sn + f                                     # F lies f further into the space
u  = sqrt((rf + f)^2 - c^2)                     # F position along the line

F  = c*N + u*D                                  # fillet centre,  |OF| = rf + f
L  = sn*N + u*D        ( = F - f*N )            # fillet end, tangent point on line LS
R  = F * rf/(rf + f)                            # fillet start, tangent point on root circle
```

Written out (radial normal case, `sn = 0`, `psi = pS`), which is what most gears get:

```text
F = (rf+f) at angle pS + asin(f/(rf+f))   ->  F_X = (rf+f)*sin(pF),          F_Y = (rf+f)*cos(pF)
R = rf     at angle pF                    ->  R_X = rf*sin(pF),              R_Y = rf*cos(pF)
L = sqrt(rf^2+2*rf*f) at angle pS         ->  L_X = sqrt(rf^2+2rf f)*sin(pS), L_Y = ...*cos(pS)
```

Use the general form in code: it covers both cases with the same expressions.

### Point table

| Point | Position | Role |
|---|---|---|
| `O` | (0, 0) | gear centre |
| `X` | `rf` at angle `PI/z` | middle of the tooth space, on the root circle |
| `R` | `F*rf/(rf+f)` | **fillet start**, tangent point on the root circle |
| `F` | `c*N + u*D` | **fillet centre** (radius `f`) |
| `L` | `sn*N + u*D` | **fillet end**, tangent point on line `LS` |
| `S` | `rS` at angle `phi(rS)` | start of the spline |
| `A` | `rS + (ra-rS)*1/4` at `phi(r)` | involute fit point |
| `B` | `rS + (ra-rS)*2/4` at `phi(r)` | involute fit point |
| `C` | `rS + (ra-rS)*3/4` at `phi(r)` | involute fit point |
| `Q` | `ra` at angle `phi(ra)` | end of the spline (tip circle) |
| `K` | (0, `ra`) | tip midpoint, on the centreline |

Every point gets x/y coordinate dimensions to `O` (with x flipped on the left side, see the
coordinate convention). `F` is a real sketch point (the arc centre), not construction
geometry.

### Validation

- `f > 0`.
- **The fillet must fit in the tooth space:** `angle(R) < PI/z`, otherwise `R` passes `X`.
  Keep a margin, for example `angle(R) <= 0.95*PI/z`, so the root arc `X–R` never reaches
  zero length. If not, raise an error in the same style as today:
  "Root Fillet Radius is too large. Use less than … mm."
  CORRECTED (recomputed with the 0.95 margin): at 14.5°, `f` up to `0.5*m` fits for
  z = 8–128. At 20°, `0.38*m` fits everywhere, `0.5*m` fails from z = 24. At 25°,
  `0.25*m` fails from z = 65, `0.38*m` from z = 19, `0.5*m` everywhere. The default
  0.15 mm on module 1 fits everywhere. The dialog shows the bisected limit.
- `(rf + f)^2 - c^2 > 0` (otherwise `u` is undefined). This is covered by the check above in
  practice, but validate it explicitly.
- `|LS| = S·D - u >= delta/2`.
- The existing undercut warning (`z < 2/sin(alpha)^2`) still applies to the radial line in
  the normal case.

The user's original Fusion expressions are kept below for reference. They are verified and
correct for the normal case, **but point `Y` is replaced by `R`, `F` and `L`**. Generate the
code from the formulas above:

```text
O_X = 0
O_Y = 0

X_X = Gear_Module * (SmallGear_T / 2 - 1.25) * sin(360 deg / (2 * SmallGear_T))
X_Y = Gear_Module * (SmallGear_T / 2 - 1.25) * cos(360 deg / (2 * SmallGear_T))

Y_X = Gear_Module * (SmallGear_T / 2 - 1.25) * sin((PI / (2 * SmallGear_T) - Gear_Backlash / (2 * Gear_Module * SmallGear_T) + tan(Gear_PAngle)) * 360 deg / (2 * PI) - Gear_PAngle)
Y_Y = Gear_Module * (SmallGear_T / 2 - 1.25) * cos((PI / (2 * SmallGear_T) - Gear_Backlash / (2 * Gear_Module * SmallGear_T) + tan(Gear_PAngle)) * 360 deg / (2 * PI) - Gear_PAngle)

S_X = Gear_Module * SmallGear_T * cos(Gear_PAngle) / 2 * sin((PI / (2 * SmallGear_T) - Gear_Backlash / (2 * Gear_Module * SmallGear_T) + tan(Gear_PAngle)) * 360 deg / (2 * PI) - Gear_PAngle)
S_Y = Gear_Module * SmallGear_T * cos(Gear_PAngle) / 2 * cos((PI / (2 * SmallGear_T) - Gear_Backlash / (2 * Gear_Module * SmallGear_T) + tan(Gear_PAngle)) * 360 deg / (2 * PI) - Gear_PAngle)

# A, B, C: radius R_k = m/2 * (z*cos(alpha) + (z + 2 - z*cos(alpha)) * k/4), k = 1, 2, 3
A_X = Gear_Module / 2 * (SmallGear_T * cos(Gear_PAngle) + (SmallGear_T + 2 - SmallGear_T * cos(Gear_PAngle)) * 1 / 4) * sin((PI / (2 * SmallGear_T) - Gear_Backlash / (2 * Gear_Module * SmallGear_T) + tan(Gear_PAngle) - tan(acos(SmallGear_T * cos(Gear_PAngle) / (SmallGear_T * cos(Gear_PAngle) + (SmallGear_T + 2 - SmallGear_T * cos(Gear_PAngle)) * 1 / 4)))) * 360 deg / (2 * PI) - Gear_PAngle + acos(SmallGear_T * cos(Gear_PAngle) / (SmallGear_T * cos(Gear_PAngle) + (SmallGear_T + 2 - SmallGear_T * cos(Gear_PAngle)) * 1 / 4)))
A_Y = (same with cos)
B_*  = (same with 2 / 4)
C_*  = (same with 3 / 4)

Q_X = Gear_Module * (SmallGear_T + 2) / 2 * sin((PI / (2 * SmallGear_T) - Gear_Backlash / (2 * Gear_Module * SmallGear_T) + tan(Gear_PAngle) - tan(acos(SmallGear_T * cos(Gear_PAngle) / (SmallGear_T + 2)))) * 360 deg / (2 * PI) - Gear_PAngle + acos(SmallGear_T * cos(Gear_PAngle) / (SmallGear_T + 2)))
Q_Y = (same with cos)

K_X = 0
K_Y = Gear_Module * (SmallGear_T + 2) / 2

H_X = 0
H_Y = Gear_Module * sqrt((SmallGear_T + 2)^2 - (SmallGear_T * cos(Gear_PAngle))^2) / (2 * sin(Gear_PAngle + (tan(acos(SmallGear_T * cos(Gear_PAngle) / (SmallGear_T + 2))) - tan(Gear_PAngle) - PI / (2 * SmallGear_T) + Gear_Backlash / (2 * Gear_Module * SmallGear_T)) * 360 deg / (2 * PI)))
```

In the plugin these are generated as `ParametricShape` nodes from `z`, `m`, `alpha` and `b`,
not with the user's parameter names hard-coded. Build `phi(r)` with a helper, as
`half_angle()` does today, instead of copying the expanded strings.

## Profile topology (one tooth)

```text
X  --arc, centre O (root circle)-->        R
R  --arc, centre F (root fillet, radius f)--> L
L  --line (along psi(rS))-->               S
S  --fit-point spline through A, B, C-->   Q
Q  --arc, centre O (tip circle)-->         K
then the mirror image back down to X'
```

**Fillet as an arc, not a spline:** an arc has an exact radius that can be dimensioned
(the `fillet` input keeps its meaning), and it is tangent to both the root circle and the
line by construction. A spline fillet would need two more handles to constrain and gains
nothing here.

**Do not add tangent constraints** on the fillet arc. All its points are already dimensioned
and tangency follows from the math. Extra tangent constraints would over-constrain the
sketch (redundant constraints, and the solver may refuse them). The same goes for the root
and tip arcs.

- One tooth runs from `X` to `X'` (the mirrored X). `X'` of one tooth coincides with `X`
  of the next, so the circular pattern closes the profile. This matches today's
  open-contour-plus-`CircularPatternConstraint` approach.
- The tip arc can be a single arc `Q → Q'` through `K`, or two arcs meeting at `K`.
  `K` only needs to exist if something references it.
- `A`, `B` and `C` are **fit points only**. Their tangent handles stay unconstrained, so
  Fusion adjusts them when tooth count or module changes. This is intended.

## Spline end handles

The two end handles are the only spline constraints:

- **At `S`:** the handle points along `psi(rS)`, which is exactly the direction of line `LS`.
  A **parallel constraint between the handle and line `LS`** is therefore correct in every
  case: radial in the normal case, the involute tangent when `rS > rb`. This needs no
  construction line, because `LS` is a real profile line.
- **At `Q`:** the handle points along the involute tangent `psi(ra)`, the same direction as
  `QH`.
- **Length of both handles:**

  ```text
  Handle_Length = (3/13) * (ra - rS)
  ```

  In the normal case `rS = rb`, this is exactly the user's empirical formula
  `3 * Gear_Module * (SmallGear_T + 2 - SmallGear_T * cos(Gear_PAngle)) / 26`. That
  formula works in the user's hand-drawn sketch. Using `rS` keeps the handles proportional
  to the actual spline length when `rS > rb`.

Fusion API: `SketchFittedSpline.activateTangentHandle(fitPoint)` returns the handle as a
`SketchLine`, which can then get constraints and dimensions. Verify in Fusion that a
dimensioned handle length survives a parameter change.

**Recommendation for `Q` (no `H` point needed):** the direction of `QH` equals the
involute tangent direction at `Q`, which is

```text
psi(ra) = (PI/(2z) - b/(2*m*z) + tan(alpha) - tan(acos(rb/ra))) * (1 rad) - alpha
```

measured from +Y in the same sense as `phi`. You can therefore place the handle with an
angle dimension, or dimension the handle end point directly at
`Q ± Handle_Length * (sin psi, cos psi)`. That removes:

- the `H` point and its **zero-valued `H_X` dimension** (avoid zero-length dimensions; use
  a vertical point constraint to `O` if `H` or `K` is kept),
- the division by `sin(...)` in `H_Y`, which blows up when the tooth tip becomes nearly
  pointed.

If you keep `H`, constrain `H` and `K` vertically to `O` instead of dimensioning
`x = 0`.

## Mirroring without construction lines

The existing code reflects points through `y = x` by swapping coordinate expressions.
Here, do the same with the centreline: each right-hand point gets the left-hand
expressions with x negated (`x' = -x`, `y' = y`). The right spline's end handles mirror
the same way. A symmetry constraint would need a centreline, which is a construction line,
so don't use one.

Today the tooth is turned 45° so that every coordinate dimension stays positive. Along +Y,
the left half has negative sketch x, but distance dimensions are unsigned magnitudes, so
this works. Keep the dimension direction (horizontal/vertical, which side of `O`)
explicit, as `rack_backend.py` does with its directed coordinate dimensions.

## Decisions (1–3 decided, 4–5 open)

1. **Backlash — DECIDED: `b` is the pair's total backlash. Each gear is thinned by `b/2`.**
   The half angle is reduced by `b/(2*m*z)`, so the pitch-circle thickness is
   `PI*m/2 - b/2`. Two gears made with the same `b` (the user shares one `Gear_Backlash`
   parameter between them) together give exactly circular backlash `b` at nominal centre
   distance. This matches what the parameter is called.
   This **differs from the current code**, which subtracts `b/d` and thins each gear by `b`
   (pair backlash `2b`). Consequences:
   - New gears use the new convention and a new metadata schema that states it explicitly.
   - Existing gears keep their convention and expressions. They must not be recalculated
     silently.
   - Update the dialog tooltip/label and `docs/implementation.md` to "total backlash for the
     pair".
   - Caveat for the user: a gear meshing with a gear from another tool gets only `b/2` of
     play on this side.
2. **Root circle above the base circle — DECIDED:** solved with `rS = max(rb, sqrt(rf^2 + 2*rf*f) + delta)`
   and a fixed topology. See "Points" above.
3. **Root fillet — DECIDED:** a tangent arc in place of the corner at `Y`, with points
   `R`, `F` and `L` (see "Points"). The `fillet` input stays, and keeps its meaning as the
   radius in mm. Old gears keep their sampled fillet.
4. **Undercut / low tooth counts.** Below the base circle the profile is a radial line, as
   before. That is an approximation and not a generated trochoid. The existing undercut
   warning (`z < 2/sin(alpha)^2`) still applies.
5. **Old gears.** New gears get a new metadata schema. Existing line-based gears must stay
   editable, using the same adapter approach as `build_legacy_tooth_from_inputs`.

## Checks done (2026-12-15, Python, z=24, m=2 mm, alpha=20°, b=0.1 mm)

- `S`, `A`, `B`, `C` and `Q` lie on the analytical involute
  (`phi(r) = theta0 - inv(alpha_r)`). This matches `half_angle()` in `geometry.py`,
  apart from the backlash factor (decision 1).
- `H_Y` matches the numerical intersection of the involute tangent at `Q` with the Y axis
  (27.26808 mm vs. 27.26808 mm).
- The direction `psi(ra)` matches the numerical tangent direction at `Q` to 1e-7 rad.
- The tangent at `S` is radial.
- The pitch-circle thickness is `PI*m/2 - b/2`.
- `rf > rb` starts at z = 42 for 20°.
- Fillet (general form), for alpha = 14.5°, 20° and 25°, f = 0.15 / 0.76 / 1.0 mm,
  z = 8–128: `|FR| = |FL| = f`, `|OF| = rf + f` and `F–L` perpendicular to the line (tangency)
  to 1e-9. `|LS| >= delta`. Line `LS` is never outside the involute. The only failures are
  "fillet too large" at 25° with large `f`, which the validation catches.

## Acceptance checks in Fusion

1. One closed profile per gear. No construction geometry in the profile.
2. Per tooth: root arcs, 2 fillet arcs, 2 lines, 2 fitted splines and the tip arc. No sampled
   line segments and no construction geometry.
3. Change tooth count, module, pressure angle and backlash through Change Parameters: the
   profile follows, the Extrude keeps its profile, and the A/B/C handles re-adjust.
4. An input typed as a parameter name (for example `Gear_Module`) keeps driving the gear.
5. Visual overlay against the current line-based gear: the flanks coincide within print
   tolerance.
6. Extend the existing `tests/test_geometry.py` with tests of point positions, handle
   directions and the `rf > rb` case. Extend `fusion_checks/SketchedGearsSmoke` for the
   native part.

## Implementation notes and corrections (0.16.0)

- **Dimension plan without redundancy.** "x/y on every point" plus arcs over-constrains
  the sketch: an arc whose centre and both end points are fully dimensioned has one
  equation too many. The left flank therefore uses: `F, R, S, A, B, C, Q` horizontal +
  vertical; `L` vertical only; `X` horizontal only. Still no tangent constraints.
  (0.16.1–0.16.4 used a radius dimension on the fillet arc and left `F` free; that has
  two solutions, the centre on either side of chord `RL`, and failed when the user
  changed module or tooth count. See "Unambiguous constraints" below.)
- **Mirroring (0.16.2, the user's suggestion).** Fusion's API has no sketch Mirror call;
  the Mirror command itself creates mirrored curves plus symmetry constraints about a
  mirror line. The implementation does the same: a vertical construction centreline
  `O–K` (`K` on the tip arc), right points (including `F'` and both handle ends)
  symmetric to the left ones. `X'` and `Q'` lie on arcs around `O`, where symmetry would
  be redundant, so each reuses the left horizontal dimension; `L'` reuses the left
  vertical dimension (since 0.18.3: `L'` symmetric and `F'` reuses the left
  horizontal dimension of `F`, see implementation.md). This replaces
  the "no construction lines" rule for this one line; it is not part of the profile.
- **Arcs from coordinates (0.16.1).** Passing the selected point as an arc centre made
  Fusion add its own coincident when the point was the fixed sketch origin, and the
  plugin's extra coincident over-constrained the sketch. Arcs are now created from
  coordinates and joined with exactly one coincident per joint.
- **Handles.** At `S` and at `Q`: horizontal + vertical dimensions on the handle's free
  end (no `H` point). Fusion may draw the handle centred on its fit point or one-sided;
  the creator measures it and dimensions, if centred, the outer end at `S` and the inner
  end at `Q` at half length, otherwise the free end at full length. The results are
  stored as `startHandle` and `tipHandle` in the metadata.
- **Unambiguous constraints (0.16.5).** After changing module or tooth count in 0.16.4
  Fusion failed to solve ("Equal"). A radius dimension plus two end points lets the
  fillet centre jump across the chord, and a parallel handle plus a length lets the
  handle turn 180°; Equal tied the two flanks' choices together. Now every point is fixed
  by coordinates or by symmetry; there is no radius, aligned, parallel or Equal
  constraint in the tooth. The only remaining one-coordinate points (`L`, `X`, `Q'`)
  lie on circles whose other solution is on the far side of their centre.
- **`K` is only the centreline's end**, on the tip arc; the tip is one arc `Q' → Q`.
- **Seven fit points (0.16.3, the user's request).** Three interior fit points were not
  enough. The spline now passes through `P1..P7` at `rS + (ra - rS)*k/8` (`A, B, C` of
  this spec became `P1..P7`; `F` is the fillet centre). The end handles keep the user's
  ratio per segment: `(12/13)*(ra - rS)/8`, which equals `(3/13)*(ra - rS)` for 4
  segments. 31 dimensions per tooth (0.16.5). `FIT_POINTS` in geometry.py sets the count.
- **Root depth (0.16.4, the user's decision).** Dedendum `1.2*m + 0.0508 mm` as in
  Fusion's SpurGear add-in instead of ISO `1.25*m`: a larger root diameter, more room
  for a shaft, for m > 1.016 mm (slightly deeper below that). Tip clearance becomes
  `0.2*m + 0.0508 mm`. A selectable convention may follow.
- **Short expressions.** Nodes after `S` read `rS` and `psi(rS)` back from `S`'s own
  dimensions (`sqrt(Sx²+Sy²)`, `atan(Sx/Sy) - acos(min(1; rb/rS))`), keeping every
  expression below 5,000 characters. `acos` near 1 costs about 1e-8 rad (sub-nanometre).
- **No backward compatibility**: line-based gears, the schema-1 cleanup tool and the
  pitch-diameter adapter were removed.
