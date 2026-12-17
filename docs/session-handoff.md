# Handoff: SketchedGears, version 1 feature scope

Updated for version 0.18.0. Read this first in a new session, then read the code for the feature to be changed.

## Unique fillet constraints, pinned edits, 0.18.3 (2026-12-17)

Edit Object on a cogwheel (24 → 12 teeth, m1, f 0.15 mm) drew the fillets the long way round. L had a vertical dimension only, and its second solution on the fillet circle lies about 2f away. A large re-solve jumped to it. Fix:
- R and L are now located (left x/y, right symmetric). F gets a single coordinate: it lies on the perpendicular bisector of RL, and that coordinate cuts the bisector once.
- The coordinate is set per tooth type by `fillet_centre_horizontal`: cogwheel x (chord RL at about 125–145°), internal gear y (about −150°). It is fixed, not chosen per value set, so an edited gear keeps the same dimension kinds as a fresh one.
- `edit_object` also pins a free centre during `modifyParameters` for spur, internal and timing cogwheels.
- `pinned` moved to `sketch_compute.py`.

Native retest pending: Edit Object with a large change, User Parameters changes.

## Centre pinned during the build, 0.18.2 (2026-12-17)

The 0.18.1 diagnosis (12 teeth, module 0.5 mm, fillet 0.01 mm, backlash 0.01 mm) showed the real cause of "tip arc to left Q: failed to solve". It also fails without deferred compute. The free centre point drifted about 0.1 mm during the build: Fusion's solver moved it instead of the point being dimensioned. Fully determined points followed rigidly. Q' (x dimension only) stayed 0.035 mm low, so the tip arc could not close. L' (y dimension only) jumped to its other solution on the fillet circle, which with a 0.01 mm fillet is only 0.02 mm away. Fixes:
- `pinned(center)` sets `isFixed` on a free, not fully constrained centre point during build and pattern, for cogwheel, internal gear and pulley.
- The right tangent handles are added after the tip arc, because a handle-end symmetry pulls on its fit point and Q' is fully determined only once the arc closes.

## Cogwheel self-diagnosis, 0.18.1 (2026-12-17)

Open: Cogwheel fails natively at the dialog defaults (24 teeth, module 1 mm, fillet 0.15 mm, 20°, backlash 0) with "tip arc to left Q: failed to solve", while 12 teeth / module 2 mm works. Timing Pulley, Internal Gear (same `_ToothBuilder.build()`) and Timing Belt work natively. When a Cogwheel build fails, `SketchedGears/cogwheel_diagnostics.py` now rebuilds the gear in temporary sketches (undeferred full build; undeferred, stopped before the failing step; deferred, stopped before the reported step). It records point positions against computed ones and every driven dimension (computed against the value Fusion evaluated), and writes `%TEMP%/SketchedGears-cogwheel-diagnosis.json`.

## Internal Gear redrawn like the cogwheel, 0.18.0 (2026-12-16)

User confirmed the 0.17 pulley in Fusion ("ser jättebra ut") and asked to convert Internal Gear (originally vibe-coded by Codex: 42 sampled lines per tooth through ring_backend). New internal_geometry.build_internal_gear produces the cogwheel's point names (X R F L S P1..P7 Q + handle ends), so internal_backend runs fusion_backend._ToothBuilder unchanged (title "Internal Gear") plus an outer circle. Tip rp−m, root rp+1.2m+0.0508 mm (cogwheel dedendum), involute from tip to rS = rp+m, tangent line + fillet (|OF| = rf−f) above. Backlash now total pair (b/2 per gear). ring_backend.py removed. tooth_outline handles both via `involute_sign`. Found and fixed: SketchedGearsSmoke/expected_volume and tools/render_preview patterned tooth_outline counter-clockwise, which zigzags (expected volume ≈56 % of the real one); the next tooth lies clockwise. Native test pending: InternalGearSmoke.

## Timing Pulley redrawn like the cogwheel, 0.17.0 (2026-12-16)

User confirmed 0.16.5 cogwheels survive module/teeth changes and look right. Rack and Timing Belt stay as they are (already simple sketches). The Timing Pulley still drew the old sampled trapezoid (0.53·p width, 20 lines per period) that no longer matched the 0.15 arc belt. New `pulley_geometry.py` + `timing_backend._PulleyBuilder`: three points per half tooth (A land corner, B floor corner, G groove middle), mirrored by symmetry, patterned; groove = straight belt tooth bent around the pulley (root p/4 + c per side along the pitch line, floor p/4 − h·tan(phi) + c). New input Flank Angle (6 inputs). 5 curves, 7 dimensions per tooth. Old pulleys still edit through the legacy builder (profile check in sketch_storage). Native test pending: TimingSmoke, ProjectedCenterSmoke.

## Unambiguous tooth constraints, 0.16.5 (2026-12-16)

User changed User Parameters on a 0.16.4 gear (module 2→1 mm, teeth 12→19): "Compute Failed … Equal … d123". A tiny fillet survived the module change. Cause: constraints with two solutions (fillet radius dim + endpoints, S handle parallel + aligned length, Equal fillets/handles across flanks). 0.16.5: fillet arc created around F (addByCenterStartSweep); F and R x/y (right: symmetry), L vertical only (right reuses it); arc ends are R and L directly; S handle free end x/y like Q (candidates S/Q + outhalf/inhalf/outfull/infull, `HANDLE_ENDS`, `HANDLE_POINTS`); no radius/aligned/parallel/Equal. 31 dimensions, 7 coincidents per tooth. Metadata gains `startHandle`. Native retest of module/teeth changes pending.

## SpurGear root depth, 0.16.4 (2026-12-16)

User confirmed 0.16.3 matches Fusion's SpurGear "spot on" except the root. User wants as large a root diameter as possible (shaft room) and chose SpurGear's dedendum 1.2·m + 0.0508 mm for now (DEDENDUM_FACTOR/DEDENDUM_EXTRA in geometry.py); a selectable convention may come later. Note: larger root than ISO only for m > 1.016 mm.

## Seven fit points and SpurGear comparison, 0.16.3 (2026-12-16)

User confirmed 0.16.2 works natively ("Nu jävlar!"). Requested 7 involute fit points instead of 3: FIT_POINTS = P1..P7 (renamed from A, B, C because F is the fillet centre), radii k/8, handle length (12/13)·(ra−rS)/8 (user's 3/13 per 4 segments, scaled per segment; to verify visually). 29 dimensions per tooth.

User compared with Fusion's shipped SpurGear add-in and saw a different root circle; asked for an explanation only, NO change. SpurGear (AddInSamples/SpurGear/SpurGear.py): dedendum = 1.2/P + 0.002 in with P in teeth/cm, i.e. 1.2·m + 0.0508 mm (the 1.25/P and 1.157/P branches are effectively unreachable because of unit mix-ups); ours is ISO 1.25·m. Equal at m≈1.016 mm; SpurGear's root is shallower above that, deeper below. SpurGear draws no root arc: teeth are extruded onto a root-diameter cylinder, involute from the base circle with 15 fit points and no handles, radial line below the base circle, root fillet as a 3D fillet feature (default 1/16 in = 1.5875 mm, limit 0.4·base-circle tooth thickness). Backlash: b/(4·rp) per flank = b/2 per gear, same as ours.

## Cogwheel right half mirrored, 0.16.2 (2026-12-16)

User saw the right root fillet come out crooked in 0.16.0 (free centre point) and suggested drawing half a tooth and mirroring. Likely cause of the crooked fillet: 3-point arc given existing SketchPoints in clockwise order on the right flank (already changed in 0.16.1). Implemented the mirror as Fusion's Mirror does it: one vertical construction centreline O–K (K on the tip arc), addSymmetry for R, L, S, A, B, C and the Q handle end, addEqual for fillet arcs and S handles, parallel S' handle. X' and Q' keep one horizontal dimension each (symmetry would be redundant on arcs around O). 21 dimensions per tooth. Native verification pending.

## Cogwheel over-constraint, 0.16.1 (2026-12-16)

First native run: Fusion reported VCS_SKETCH_OVER_CONSTRAINTS. Creation runs with deferred compute, so the culprit step is unknown. Most likely cause fixed blind: arcs were created with existing SketchPoints as ends AND then given coincident constraints (possible duplicates). Arcs are now created from Point3D only; each joint gets exactly one coincident, skipping already-joined points. Every construction step is named; API errors now read "Cogwheel — <step>: ...". `fusion_checks/CogwheelStepProbe/` builds undeferred and bisects to the first unhealthy step; result in a message box, Text Commands and OS-temp `SketchedGears-cogwheel-probe.json`. User clue: a free centre point works, the sketch ORIGIN fails. Explanation: addByCenterStartSweep with the fixed origin as centre makes Fusion create its own centre point with an implicit coincident; 0.16.0 then added another. Arcs now get a Point3D centre and one explicit coincident to the selected point. Probe and SketchedGearsSmoke now use sketch.originPoint. Native confirmation pending.

## Cogwheel redrawn with arcs, line and fitted spline, version 0.16.0

User and ChatGPT/Claude designed a new cogwheel tooth (docs/spline-tooth-sketch.md, point map docs/spline-tooth-points.svg). Implemented in `geometry.py` (`build_tooth`, `tooth_outline`, `fillet_limit`) and `fusion_backend.py` (`_ToothBuilder`). Per flank: root arc X→R, tangent fillet arc R→L (radius dimension = fillet input), line L→S, fitted spline S→A→B→C→Q; one tip arc Q'→Q. Right flank drawn explicitly mirrored (no Fusion mirror), reusing left dimension parameters; then CircularPatternConstraint. No sector lines; pitch circle kept. 9 curves / 37 dimensions per tooth.

Spec corrections, agreed with the user: psi(r) = theta0 − tan(alpha_r) (the draft subtracted alpha twice); rS = max(rb, sqrt(rf²+2rf·f)+0.05m); non-redundant dimension plan (X and Q' horizontal only, F undimensioned); handle at Q dimensioned on its far end, adapting to centred vs one-sided handles (`tipHandle` metadata). Backlash is now TOTAL pair backlash (b/2 per gear) for Cogwheel only; Rack/Internal Gear unchanged.

User said no backward compatibility is needed (plugin under development): removed `build_legacy_tooth_from_inputs`, `compact_sketch_parameters`, `tools/SketchedGearsCleanup/`. Line-based helpers `_round_root`, FLANK/TIP/FILLET_SEGMENTS stay in geometry.py for the internal gear. User plans to convert rack, belts, pulley and internal gear the same way later, one at a time.

Local: 193 tests pass, including `tests/test_cogwheel_backend.py` (real creator against a fake API; every dimension expression re-evaluated against the drawn geometry, edits compared with fresh gears). NOT run in Fusion. Unverified natively: SketchPoint as start of addByCenterStartSweep, handle geometry (centred/one-sided) and whether parallel + length dimension survive parameter changes, patterning splines with active handles, handle reading while compute is deferred, `min()`/`atan()` in expressions. Run `fusion_checks/SketchedGearsSmoke/` first: it reports curve counts, fully-constrained status, tip handle mode and spline-vs-involute deviation per case.

## Fusion Timing Belt simplified, version 0.15.0

User's P1S printer is working again and Fusion is now the primary target. Implemented the manually demonstrated belt construction: half-pitch root and land angles, two real concentric arcs, two straight flanks, three radial guides, free placement centre. No coordinate-dimension lattice, width ratio or sampled segments in newly created belts.

New `belt_arc_geometry.py` (five inputs, including Flank Angle default 20 degrees) and a dedicated `belt_backend.py`. The angle is measured against the inward radial ray at the root, not the old flat included-angle model. Use rationalized near-intersection flank length and Equal on flanks; this excludes the far-side long-chord solution that generated the user's grid. Root and tip are absolute radial dimensions from the selected centre. Native inputs remain sketch-owned carriers, and Edit Object supports the angle field. Existing profile recovery now fingerprints angle changes too.

New profile ID `half-pitch-circular-arcs-v1`; old sampled belt definitions are not migrated. `belt_geometry.py`, `ring_backend.py` and Timing Pulley retain their old model. Do not claim the old pulley is an exact conjugate of the new half-pitch belt. Other CAD ports and other gear/rack/internal-gear backends are unchanged. Matching pulley work is not included in this request.

181 local tests pass, including every count 8–512 mathematically, native API boundary topology, persisted five-input edits, invalid-input rollback and profile recovery. Native Fusion is unavailable here. Updated BeltSmoke for free-centre counts 60→100→101→170→180→224→225→230→285→60, all inputs, source/Extrude identities, curve counts, exact arc area/volume, and before/after profile recovery logs. Smoke report is OS-temp `SketchedGears-arc-belt-smoke.json`. Do not claim native solver, live Extrude or physical TPU verification until it runs. The source folder is the user's established deployment path: copy all files, stop/start the add-in; restart Fusion if module caches persist. No commit/push/deployment requested.

## Short command labels and Distance Line retirement, 2026-12-06

User confirmed Length Constraint works well natively. Requested its placement DIRECTLY BELOW Timing Belt, retirement of Timing Distance Line, and removal of "Sketched" from every command label inside Sketched Gears. Menu now: Cogwheel, Rack, Timing Belt, Length Constraint, Timing Pulley, Internal Gear, Edit Object. Internal IDs stay stable. Existing definitions are renamed during registration; Length Constraint removes/reinserts its control after the Timing Belt anchor so an old bottom-positioned control is corrected too.

Removed distance_command.py and all startup/stop registration of that command. Startup explicitly deletes its obsolete toolbar control/command definition from an existing session. Old Timing Distance Line objects are filtered from Edit Object and no longer selectable/editable through the UI. Saved native geometry is not deleted or migrated. Old solver backend/math/storage logic remains only for legacy saved-object handling and existing regression/diagnostic scripts. Length Constraint's ordinary line helpers were extracted to line_dimension.py, so the active Length Constraint command/backend no longer imports the retired solver backend. README and public docs/SVG labels updated, old Distance Line instructions replaced with Length Constraint. Source-folder deployment works even if copying leaves an obsolete distance_command.py file: it is not imported/registered and its stale definition is removed.

169 local tests pass, including relocation of an existing last-place control immediately after Timing Belt, retired editor exclusion, startup isolation and current helper imports. git diff --check clean. Native new menu placement/titles not exercised here. No commit/push requested. User deploys by copying the add-in source folder then stop/start.

## Length Adjustment added, 2026-12-05

User asked about approximation error and adding a tolerance/offset. Added a fifth field "Length Adjustment", length unit mm, default 0 mm. It is algebraically ADDED to the approximate centre distance; negative brings centres closer (more slack), positive moves them apart (more required belt path length). Do not tell the user that increasing centre distance loosens the belt. The field accepts shared User Parameter expressions; it creates no new parameter and stays part of the one native line dimension. It adjusts centre distance, NOT belt circumference, and does not model tension/material stretch. Initial finite adjustment and pitch-circle nonoverlap are checked. Backend standardizes its expression as a length. Existing four-value API calls retain zero adjustment. Dialog and README clarify sign and semantics. 168 local tests pass, native Fusion unverified. For user's 5mm pitch /12T/35T, 55T approximation is 76.56228335mm vs exact76.55136463mm (+0.01091872mm);100T is190.37015314 vs190.36947035 (+0.00068279mm). Accuracy is geometry dependent, not a universal bound.

## Length Constraint implemented, 2026-12-05

User requested a new Fusion command named exactly "Length Constraint", directly ABOVE Timing Distance Line. It takes Pitch and three tooth counts and writes the previously discussed approximate quadratic open-belt formula to ONE native aligned line length dimension. `length_geometry.py` is API-free math/expression generation; `length_backend.py` reuses ordinary line checks/dimension finding without invoking Distance Line's helper graph; `length_command.py` implements the dialog with literal or shared User Parameter expressions, ordinary execute/undo, preselection, validation and cleanup. Registered independently after Distance Line so menu insertion can use its ID as an anchor. Startup/stop updated, other startup failures remain isolated.

No helper geometry, metadata, extra User Parameters, deferred compute, computeAll or new listeners are used by this feature. Existing driving aligned dimensions are reused; fixed/projected/zero lines rejected. Existing horizontal/vertical endpoint dimensions report a conflict. An existing Timing Distance Line is rejected to avoid overwriting its metadata-controlled setup. Initial positive integral counts, positive pitch, discriminant and nonoverlapping pitch circles are validated; later expression edits are native Fusion behavior. The normal formula is retained without extra guards. Native standardizeExpression makes Pitch explicitly dimensioned. Result displayed in mm; scalar evaluation reuses input_expressions normalization. Reopening the dialog starts with defaults; existing expression can be edited directly in Fusion. README documents approximation, example error and usage. Do not promise this avoids every Fusion bug; native execution is still pending.

Local tests cover shared inputs across counts/pitch/ratios, expression parentheses, no-helper single dimension, reuse, rejected lines, ownership, real dialog execute path and menu placement. User deploys by copying SOURCE `SketchedGears/` folder and stop/starting add-in, not from dist ZIP. No commit/push requested.

## Native minimal example and increase-only clue, 2026-12-04

User manually created a native sketch pattern using TestT=10, sector angle (360/TestT)*1deg, and native Extrude. 10 -> 9 works, 9 -> 10 fills the inner region. This is a more minimal reproduction than generated timing teeth; screenshots alone do not measure closure or prove internal solve order. It materially strengthens the profile/topology-tracking hypothesis when pattern instances are added. It does NOT prove that the pattern computes before the master or that any prototype cures it.

Primary first-person reports on Autodesk Community found during research:
- https://forums.autodesk.com/t5/fusion-support-forum/extrude-from-circular-pattern-sketch-has-bug-when-change/td-p/12761689 (2024): native circular sketch pattern quantity 3 -> 5 gives wrong Extrude; community workaround patterns features instead.
- https://forums.autodesk.com/t5/fusion-support-forum/body-shape-does-not-reflect-sketch-changes/m-p/11495464 (2022): reduction works, increase requires reselecting Extrude profile; user's accepted solution uses feature patterns. Separate holes, so analogous topology-tracking behavior, not proof of exactly this single inner-loop failure.
- https://forums.autodesk.com/t5/fusion-design-validate-document/editing-the-profile-sketch-of-an-extrusion-doesn-t-update-the/td-p/5956456 (2015): Jeff Strater, Fusion development, explains Extrude tracks selected geometry and does not automatically include newly added sketch geometry. This documents general selection semantics, not an Autodesk acknowledgement of this exact gear bug.

A useful discriminating native check is to edit the failing Extrude and reselect the currently valid ring without editing the sketch. If it immediately restores the ring, the current sketch has a usable closed profile and the Extrude selection needs updating. That does not rule out a transient earlier open contour, but undermines treating ordering alone as an established root cause. No production changes made for this new evidence.

## Pattern/master solve-order investigation, 2026-12-04

User explicitly requested investigation of master-first, pattern-second updates. Their actual shared tooth count change 55 -> 56 also fails; manual changes to only Circular Pattern produce intentional sector mismatch and do not establish internal solve order. No internal solve ordering has been measured. Production backend exposes no scheduling policy within the same sketch; both master and quantity reference the same decoded input. Do NOT claim causation is proven.

Added `fusion_checks/PatternOrderSmoke/` with README/manifest. It compares four variants in NEW unsaved docs: current direct input references; quantity derived from atan of four endpoint coordinate dimensions; a prior master sketch with linked project2 geometry in a later pattern sketch; and explicitly staged master-first updates with a literal pattern quantity, master verification, and downstream timeline rollback. Counts 55 -> 56 -> 100 -> 54 -> 55, same original master/pattern/Extrude, no profile reassignment and no object metadata that could enable production repair. Records incremental results BEFORE separate diagnostic computeAll, endpoint connectivity, master errors, profile loops/areas, selected loops, volume, health, identity and parameter-write duration. Later updates start from the previous diagnostic Compute All state. Can import running add-in modules so the script folder can be copied independently; otherwise needs full repository layout. API errors (including projected pattern restrictions) are per-variant results.

157 local tests pass, including persisted formula seam closure and angular count reconstruction at the user's values and 8/512 bounds. Syntax/manifest validated; NO Fusion execution available. Production geometry, scheduler and UI were not changed during this investigation. Staged API writes demonstrate a testable ordering technique, NOT automatic interception of native User Parameter edits. Native commandTerminated runs too late to impose pre-edit order. Coordinate formula dependencies cannot guarantee that all geometry has solved. Separate sketches impose an upstream geometry relationship, but downstream profile stability still needs measurement. Custom Features remain a larger Preview API architectural possibility, not a deployed fix. Next concrete step is native PatternOrderSmoke results, then select an implementation based on which failure layer and variants actually pass.

## Fresh 55 -> 100 belt reproduction still fails, 2026-12-04

User confirmed deployment copies the SOURCE add-in folder, not ZIP; do not blame packaging. Stop/start of the add-in was advised. A NEW 55T belt becomes a disk at 100T despite the current intended fix. Native cause remains unverified. No further speculative geometry/rebinding fix was made. Added a bounded 64-entry controller trace for model-command, queue, active-edit deferral, profile-capture/rebind/error and completion stages; no additional geometry reads/computation and navigation commands still return before trace. `InspectUpdateState` is now standalone and uses ALREADY LOADED modules (no full repo needed). It captures controller flags/trace and ALL extrude selections, including per-feature errors and failed recognitions, so it can distinguish missing capture from missing dispatch. Run it on the still-affected open document and inspect Text Commands JSON. Can run against the previously loaded code too, with no trace available. 156 local tests pass; script syntax/manifest validated; native diagnostics still require user's execution. Do not say this instrumentation fixes the bug.

## Friday before/after Compute All comparison, 2026-12-04

Read-only comparison of `Friday_18_57.f3d` (SHA256 df447c8abbf021ee2cd51ba29ce3d77f5480ec531d4a573fce388053d8afa38f) and `Friday_18_59.f3d` (242c8384dc3aa1ad16e0063772d95ad4d9c0a545a69e4136217325289c8a3ca0): both pulley sketches have moved centres but stale master coordinates before Compute All. Sketch 7239's horizontal span is 5.002476007093493 cm before and .6884292785271793 cm after; stored d75 is .6884292785271781 cm in BOTH files. Sketch 8842's span is 3.675675482164692 cm before and 2.015229803455979 cm after; stored d127 is 2.015229803455979 cm in BOTH. The current detector catches these numerical discrepancies in a local regression, but native handler execution is NOT established by that test. Neither file contains the belt Extrude binding attribute (searched both ASCII and UTF-16LE), so recorded ring intent is unavailable. Do not silently guess intent or claim these files prove which add-in code was running. User was asked whether the latest code was loaded/restarted; answer pending.

Offline inspection used ezf3d Git HEAD in `/tmp/ezf3d-reader`, isolated environment `/tmp/sketchedgear-inspect-env`. Its parameter decoder needed runtime PREAMBLE=35 and _MAX_STRING=20000 for this stream; default table reader returns no parameters, so parameters were read directly from records, then cross-checked against the two saved coordinate states. Originals unchanged. `/tmp/friday-comparison.json`, `/tmp/friday-{57,59}-parameters.json` hold extracted data.

`tools/InspectUpdateState/` is a read-only Fusion script for the affected document: it logs already-running recompute controllers, loaded module paths, queued/failure flags, current mismatches, and recognized belt Extrude bindings to Text Commands and OS-temp `SketchedGears-update-state.json`. It does NOT run Compute All or repair geometry. This is intended to distinguish scheduling/installation failures from detector and profile-selection failures without another speculative production change. Native execution remains pending.

## Belt profile tracking implementation resumed after crash, 2026-12-04

The supplied `BeltBugAfterChangingingBeltTeeth_60_100.f3d` was saved AFTER Ctrl+B. SHA-256 `90d9593e37e6f1131b17d45ab051815d9ff6a47cfa0af73a689477c87ffcc0e2` is unchanged. Before the crash, read-only ezf3d inspection found a correctly closed 2000-segment belt contour (2000 unique rounded vertices, each degree 2), an outer radius of 80.5774715459 mm, and a cached planar ring face with loops [1, 2000]. The actual belt solid instead has two planar caps and one cylindrical side (3 faces, no inner wall), height 4 mm. This confirms a persisted profile/feature-result failure after full recomputation, not merely an open tooth contour. Exact Fusion-internal cause remains undocumented.

`belt_profiles.py` now captures a CONFIRMED single belt-ring selection on a solid New Body Extrude. Identification requires our tagged outer circle, tagged master tooth in the inner loop, and timing-belt metadata. It persists the sketch token, object prefix and four decoded input values on the same Extrude. When belt inputs change it rolls to before that feature, selects the uniquely identified current ring, restores the timeline, and retains the original Extrude and its extents/operation. `recompute_guard.Controller` invokes profile tracking even if linear dimensions are already consistent. Unchanged belts do not trigger reassignment/rebuild. Unsupported cut/multi-profile/surface selections are not converted; manual selection changes without changed inputs detach the binding. Existing unbound disks are never guessed to be intended rings.

For an already broken file, select the correct ring once in Edit Extrude while the updated add-in is running, OR explicitly run `tools/RepairBeltExtrude/` as a Fusion script. The script rebinds one selected/unique recognized belt Extrude, checks retained ring loops/health after computeAll, and does not recreate or save the feature/document. The script requires the full repository layout, as with the other tools. Once captured, subsequent input changes can be handled automatically. Original F3D was not modified locally.

BeltProfileSmoke now records incremental and Compute All results, then invokes the production profile guard and verifies the ring volume with the SAME original master and Extrude. Native execution is pending. **150 local tests pass**, including input-driven rebinding, captured intent, same-feature identity, explicit repair, ambiguity/error timeline restoration, respecting manual/multiple-profile selections and guard integration. Local tests do not run Fusion's solver or profile setter. No commit/push/release performed. `_presentation/` is unrelated user work; leave it alone. Older investigation paragraphs below predate this implementation.

## Belt Extrude fills centre after 60 -> 100 teeth, 2026-12-04

The user reported a belt ring turning into a full disk after changing a shared belt tooth User Parameter from 60 to 100. They repaired it by deleting/recreating the Extrude. They were NOT running the latest automatic recompute guard. Screenshots alone cannot distinguish a stale/open inner sketch contour from a lost Extrude profile boundary or stale downstream feature. No root cause or profile repair has been verified.

Code inspection confirms one 20-segment master timing sector, a native CircularPatternConstraint, and an independent normal outer circle. Editing through edit_object only changes existing input parameter expressions with modifyParameters and metadata; external User Parameter edits invoke no add-in rebuild at all. The add-in does not delete/recreate master lines, pattern or Extrude on an input change. Native pattern instance count still changes contour topology (60 -> 100 means 1200 -> 2000 patterned line segments), so preserved master entities do not guarantee preserved Extrude profile selection.

New `fusion_checks/BeltProfileSmoke/` creates one new unsaved document, a shared unitless 60T parameter, a 5 mm-pitch belt and ONE 10 mm Extrude of the ring. It changes the parameter directly 60 -> 100 -> 60, records both incremental and full-recompute results, never changes the profile selection, and verifies that the same master and Extrude resolve. JSON `SketchedGears-belt-profile.json` in OS temp includes sketch profile loop counts/areas, selected Extrude profile loops, body volume versus mathematical ring and outer disk volume, health and classification. This script has only been syntax/manifest checked, NOT run in Fusion. Existing BeltSmoke used 64/48/96 via the custom editor plus computeAll, so did not reproduce the user's path.

The automatic recompute guard currently checks linear dimensions, not profile selection/body topology. Do not promise it fixes filled belt centres. Do not silently replace arbitrary user Extrude selections. A saved failing F3D before manual repair or native execution of BeltProfileSmoke is needed for further diagnosis.

## Distance Line unresolved reference report, 2026-12-03

The user reported "An original sketch reference was deleted or is unavailable" while rerunning Timing Distance Line, explicitly BEFORE installing automatic recompute recovery. Do not attribute this to the new recovery guard. Existing strict token resolution can report this for the output length dimension, any saved input dimension or any of nine solver dimensions; a missing result does not by itself prove the user deleted it. A full native traceback has been requested and is pending.

`distance_backend._stage` now retains context for ValueError as well as native exceptions; saved input and calculation-dimension resolution have named stages. Errors identify the output length dimension, Pitch/other input or numbered calculation dimension. No token fallback, metadata deletion, geometry recreation or claimed root-cause repair was introduced. A regression removes each category of saved entity in turn and verifies the error context and absence of duplicate circles. 139 local tests pass. Do not claim this unresolved-reference failure is fixed without native evidence.

## Automatic native-solve recovery implemented, 2026-12-03

The user explicitly requested an implemented automatic solution. `recompute_guard.py` is now registered from add-in run() and fully unregistered on stop(). Released Fusion Sketch API exposes no writable dirty flag; Design.computeAll is the supported equivalent of Ctrl+B. After command termination or document activation a coalesced custom event checks driving point-to-point dimensions only in sketches with SketchedGears metadata (including Distance Line's separate attribute group). Horizontal, vertical and aligned geometric distances are compared with parameter values, with absolute tolerance 1e-6 cm and relative tolerance 1e-8. A full rebuild occurs only on a real mismatch, then dimensions are checked again. This handles existing tagged objects too, without migration, parameter-expression rewriting, copied points or contour recreation.

Checks wait until SelectCommand and no active sketch edit. Thus the user must close the parameter/command dialog or finish editing the sketch before recovery runs; it is not an inputChanged/live-preview recompute. No polling, timers or worker threads are used. Reentry and duplicate events are guarded. A failed rebuild of the same unchanged state is not repeated on every subsequent command; errors go to the Fusion log. No global selection listeners or graphics were introduced. Command/document listeners now exist specifically for native-solve recovery, superseding older blanket statements about no listeners.

138 local tests pass, including the saved F3D's exact mismatch, no rebuild for consistent geometry, unit/orientation tolerance, event queueing, active-edit deferral, lifecycle cleanup, document switching, failure suppression and reentry. These are API-boundary tests; **Fusion native execution is still pending**. ProjectedCenterSmoke now creates two new documents for Distance Line before/after pulley creation, captures geometry before recovery, invokes the production guard, and checks geometry after it. Unconditional computeAll is only a final diagnostic after recording a guard failure. There are no experimental centre links in production or in the current test.

## Projected pulley centre update investigation, 2026-12-03

The user's saved F3D has a small 12T pulley whose projected hole, input circles and pitch circle share one anchor, while its tooth contour is offset by 43.442671837 mm. The first horizontal coordinate dimension d2323 stores 7.317305487 mm, but its referenced points are 36.125366350 mm apart in the saved geometry. The large 24T pulley has matching dimensions/coordinates. The user confirmed **Compute All (Ctrl+B) restores the small pulley**. Thus a reference has not simply been deleted; incremental recomputation failed to bring geometry into agreement. The precise trigger remains unconfirmed.

Read-only analysis used the alpha ezf3d reader, checked against saved parameter names and literal values; original F3D unchanged. Extracted evidence is in `/tmp/sketched-gear-f3d-inspection/placement-report.json`. Do not claim that Fusion was run locally.

Existing TimingSmoke/SketchLocalSmoke scripts call computeAll before checking edited geometry, which can hide this exact failure; they are full-recompute checks, not incremental-update verification. `fusion_checks/ProjectedCenterSmoke/` now records the incremental result before calling the production recovery guard and checks its repaired result. Both pulleys are in a child component, use projected hole circles and have downstream Extrudes. JSON is written to the OS temp folder as `SketchedGears-projected-centres.json`. The original centre-link hypothesis has not been applied to production.

## Timing pitch UI, 2026-12-03

Timing Belt, Timing Pulley and Timing Distance Line now display **Pitch**, default `5 mm`, in creation and editing dialogs. `timing_pitch.py` converts pitch values/expressions to internal module (`pitch / PI`) and converts saved module expressions back to pitch on opening the editor or rerunning Distance Line. Existing geometry/storage/backend keys remain unchanged. Ordinary gear/rack/internal-gear Module fields are unchanged. Shared expressions such as `DrivePitch` remain linked. 126 local tests pass, including editor switching and equivalent geometry. These changes have not been tested inside Fusion. The parallel SolidCraft implementation accepts a `pitch` form field and retains legacy module API support.

## Deferred-compute trial, 2026-12-02

The user reported that creating a second ordinary gear in the same sketch took well over a minute, despite constrained centres. `create_gear` now batches the complete build with `isComputeDeferred` through `sketch_compute.py`. It restores compute before downstream timeline features, also on failure. The same shared batch now covers all six creation commands, Distance Line reuse, generic editing and legacy cleanup. 113 local tests pass, including batch restoration, nested ownership and entry-point coverage; Fusion timing and Extrude preservation have not been verified here. Trial installer: `dist/SketchedGears-0.14.4-deferred-compute.zip`. No version bump or release.

## Tooth-count roundoff follow-up, 2026-12-02

The user's next Fusion screenshot passed expression validation but failed the exact integer check. The actual native value has not been captured, so roundoff remains a hypothesis, not a confirmed native diagnosis. Scalar expression evaluation now normalizes values within absolute `1e-8` of the nearest integer (`rel_tol=0`); genuine fractional values remain unchanged and are rejected by geometry validation. Source expressions are preserved. Integer-validation errors now include `repr` of the evaluated count to diagnose any remaining failure. 121 local tests pass, including values immediately above/below 12 and genuine fractions. These are API-boundary tests, not verification inside Fusion. Do not describe the native issue as confirmed fixed until the user tests it.

## Unitless parameter validation fix, 2026-12-02

A unitless `SmallGear_NumT` parameter with value 12 was rejected by the Cogwheel dialog. Scalar fields were passed to UnitsManager with an empty unit string, allowing default-distance interpretation. `input_expressions.py` now validates/evaluates a scalar through `(source) * (1 cm)` with explicit `cm`; the internal length value equals the scalar, while dimensioned sources fail dimensional validation. UI fields remain unitless and stored source expressions remain unchanged. All creation dialogs, pitch readouts, generic editing and stored-source checks use the helper. 118 local tests pass, including named scalar source preservation, decimal integers and dimension mismatch rejection. Native Fusion confirmation is still required. Restart Fusion to reload Python modules.

## Status at handoff

The user considers the version 1 features largely complete and will give the next session a new task. **The actual manifest version is now 0.14.4.** No change to 1.0, publication or release has been requested. Do not do this automatically.

The printer has broken down. Complete physical tests, especially of the new TPU belt and timing pulleys, are therefore postponed. Local tests do not mean Fusion or printing has been verified.

Last check run at handoff:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q
```

**104 tests pass.** They cover mathematics, expressions, persistence, validation, editing dialogs, menu startup and simulated API boundaries. Autodesk Fusion is not available in this Linux environment. `fusion_checks/` contains separate scripts for testing in real Fusion; execution here has not verified them.

## Important user decisions

- Work in **main**, no new branches. The user manages Git. Do not create commits, pushes or PRs without a new assignment.
- No backward compatibility is needed for old Fusion objects. The user has explicitly accepted new test files/sketches after model changes.
- The product and GitHub repository are named **SketchedGears**, formerly GearSketcher. Repository: <https://github.com/Krillegeddon/SketchedGears>. The local working folder is now `/home/krillegeddon/source/SketchedGears` (renamed on 2026-12-02).
- The add-in installation folder is the **`SketchedGears/` subfolder**, not the entire repository root.
- No User Parameters should be created automatically. The user may create them and enter their names/expressions in our input fields.
- All timing objects are now **completely independent**. Do not reintroduce belt references in Timing Pulley or object selection in Distance Line.
- No Custom Graphics, gear symbol or clickable icon should be drawn in the sketch. Editing uses the menu command.
- The latest discussion about taller timing teeth ended with **keep the defaults**. Do not automatically change Tooth Height to 2 mm.
- The user communicates in Swedish and appreciates concrete changes, brief replies and continued work without unnecessary confirmations.

## User interface

All seven commands are in the active 2D sketch under **Sketch → Create → Sketched Gears →**:

1. Sketched Cogwheel
2. Sketched Rack
3. Sketched Timing Belt
4. Sketched Timing Pulley
5. Sketched Timing Distance Line
6. Sketched Internal Gear
7. Edit SketchedGears Object

Distance Line is registered last to isolate import errors, but explicitly placed directly after Timing Pulley using `addCommand(definition, 'SketchedGears_CreateTimingCogwheel', False)`.

The menu has ID `SketchedGears_Menu` in `SketchCreatePanel`. Registration functions receive the dropdown as their `panel` parameter, since both panels and dropdowns offer `.controls`. `stop()` unregisters commands and removes the submenu.

Since **0.14.4**, no Create dialogs have a Name field. Cogwheel, Rack, Belt, Timing Pulley and Internal Gear call next_prefix(design) internally when reading inputs; it chooses an unused prefix based on existing model parameters. Native input dimensions reserve the prefix. Distance Line already had no Name field. The editor retains the Object list and Pick Object; existing metadata.name/prefix values are internal identities, not user inputs. Backend API prefix arguments remain for safe internal identification and smoke tests.

104 local tests pass after the change. No new native Fusion run has been performed. New installation package: `dist/SketchedGears-0.14.4.zip`, built with `python3 tools/package.py`, without bytecode caches. No commit/push/release. Do not recreate the user's own shared parameters or change profile mathematics for this UI change.

## Features and inputs

| Feature | Geometry selection and numeric inputs |
| --- | --- |
| Cogwheel | Centre point; teeth, module, fillet, pressure_angle, backlash |
| Rack | Pitch Line, Start Point on the line, Back Point; teeth, module, pressure_angle, backlash |
| Internal Gear | Centre point; teeth, module, fillet, pressure_angle, backlash, back_thickness |
| Timing Belt | Centre point; teeth, module, thickness, tooth_height |
| Timing Pulley | Centre point; teeth, clearance, module, thickness, tooth_height |
| Timing Distance Line | Existing straight local line; module, belt_teeth, wheel_one_teeth, wheel_two_teeth |

The numeric key order above is the backend input order, not always the dialog's visible order. Preserve the mapping between the first shape parameters and the respective `*_INPUT_KEYS`.

- Cogwheel is a metric, unshifted involute gear with line-approximated flanks and root fillets. 8–128 teeth are supported as contours. Low tooth counts are not a guarantee against undercut/interference; tool-generated trochoids and profile shift are not modelled.
- Pitch Diameter is information, not an input: `module * teeth`.
- Rack has **no fillet**, either in the dialog or calculations. Back Point selects travel direction, backing depth and the side opposite the teeth. See the rack document for the coordinate frame.
- Internal Gear is a rigid internal involute ring gear, not a belt. At 20°, its model requires at least 34 teeth because the tooth tip must lie outside the base circle; the limit varies with angle. Maximum 128.
- The timing system is a custom trapezoidal profile, not a promise of ISO/T5/GT2/HTD compatibility and not intended to match standard Cogwheel/Rack/Internal Gear.

## Timing model

Current code: `belt_geometry.py`, profile ID `trapezoidal-40-v1`. 8–512 teeth, with additional geometric validation.

Belt defaults: 64 teeth, Module `5 mm / PI`, Thickness `2 mm`, Tooth Height `1.2 mm`.
Timing pulley defaults: 12 teeth, same module/thickness/tooth height, Clearance `0.1 mm`.

`5 mm / PI` is approximately **1.59155 mm module**, giving exactly **5 mm tooth pitch**. Module 2 mm gives approximately 6.283 mm tooth pitch. Tooth height is independent of module and does not scale automatically.

With p=πm, N=belt tooth count, t=backing thickness and H=tooth height:

- Nominal pitch radius of the print ring `R=mN/2`.
- The length-preserving line is assumed to lie halfway through the backing.
- Root radius `R−t/2`, tooth tip radius `R−t/2−H`, outer radius `R+t/2`.
- Tooth width at the root `.53*p`, at the tip `.53*p−2H*tan(20°)`.
- Included flank angle 40°, hardcoded. No Pressure Angle/Backlash/Fillet in timing dialogs.
- The contour maps straight local tooth coordinates to a circle with angle `x/R`; 20 master segments per sector, then a native Circular Pattern.

The timing pulley uses its **own** z and the same profile values m,t,H entered by the user. Pitch radius `r=mz/2`, land radius `r−t/2−C`, groove bottom `r−t/2−H−C`. Groove half-widths increase by C. Clearance is nominally radial plus per side at the pitch line, not an exact normal offset everywhere.

**Belt thickness is needed on the pulley in this model**, because t/2 is the distance between the pitch line and the inside of the backing. It is not a pulley body thickness. The belt tooth count is not needed for the pulley profile. No beltReference is stored.

At zero clearance, the virtually rebent belt contour matches the pulley at the same m,t,H. This is mathematical consistency, not a verified TPU material model. The assumed neutral line may differ during actual bending, stretching and pretension. The old bent-rack belt produced overly close teeth in the user's print and was replaced by this concept. Do not reintroduce compensation tied to a single mating pulley.

## Distance Line

`distance_geometry.py` is API-free mathematics. Inputs are module and three tooth counts, without object references. Thickness/tooth height/clearance do not affect nominal pitch dimensions and are absent from the dialog.

```text
L = π*m*belt_teeth
r1 = m*wheel_one_teeth/2
r2 = m*wheel_two_teeth/2
d = abs(r1-r2)
L(C) = 2*C*sqrt(1-(d/C)^2) + π*(r1+r2) + 2*d*asin(d/C)
```

Open belt, two pulleys, no crossing/idler/stretch/pretension. Conservatively requires `C >= r1+r2` for non-overlapping pitch circles. A belt that is too short is rejected. Eight Newton steps from `C0=(L−π(r1+r2))/2`, derivative `2*sqrt(1-(d/C)^2)`. Example: m=2 mm, belt64T, pulleys12T/24T gives **144.013017 mm** centre distance.

Native persistence: four input circles + nine solver circles (initial value + eight steps), all construction geometry. The solver's stored diameter is `.05 cm + .01*C` to keep helper circles small. The line's aligned length dimension references the final step. The final expression has a native condition that becomes invalid through a zero denominator if the belt becomes too short. No update callback is required.

The line may be construction geometry and its endpoints may be the pulley centres. It must be free to change length. A fixed/projected line is rejected. An existing driving aligned dimension is reused; an existing horizontal/vertical endpoint dimension must be removed first. We do not delete the user's constraints automatically.

Since **0.14.3**, Distance Line can be edited in Edit SketchedGears Object: four inputs and Centre Distance as information. The tagged line can be selected with Pick Object/preselection. The create command can also be rerun on the same line. Both paths reuse native dimensions and geometry. Distance attributes from 0.14 without prefix/name are supplemented when read.

## Architecture and persistence

- `SketchedGears.py`: entry point, Cogwheel dialog, menu and isolated startup/error logging.
- `geometry.py`: ParametricShape, involute model, InlineExpressions. Derived formulas expand inline or bind to previously created native dimensions, not hundreds of User Parameters.
- `rack_geometry.py`, `internal_geometry.py`, `belt_geometry.py`, `distance_geometry.py`: respective mathematics without Autodesk dependencies.
- `fusion_backend.py`: cogwheel/native dimensions and `prepare_inputs`.
- `ring_backend.py`: shared radial contour, pitch circle, optional outer circle, Circular Pattern; used by internal gear and timing objects.
- `rack_backend.py`: coordinate frame, rack profile and pattern.
- `timing_backend.py`: thin independent adapter to the ring backend. No belt searches/links/dependency checks remain.
- `distance_backend.py`: line dimension, native solver graph, separate metadata and step-specific error context.
- `*_command.py`: Fusion dialogs, selection, validation and execute events.
- `sketch_storage.py`: sketch-owned input dimensions, object list, token resolution, expressions and transactional editing for all six object types.
- `sketch_editor.py`: menu-based editor, dropdown and Pick Object. Fields are created once and visibility switched to avoid duplicate native input IDs.
- `local_parameters.py`: InputCodec; `identity.py`: attribute group name.
- `selection_flow.py`, `constraint_graph.py`: selection and native geometric relation support.

Fusion uses **cm for length and radians for angles internally**, even when the dialog displays mm/deg. Always include explicit units in generated expressions.

Each input is stored in a small construction-circle diameter dimension. InputCodec has positive offset `.05*(index+1) cm`; lengths use scale=1, scalars/angles scale=.01. Scalar references use round for tooth count. This allows zero clearance/backlash without zero-size circles. Angles are encoded through `/ (1 rad)`.

Standard objects store JSON on the sketch in attribute group `SketchedGears`, storage `sketch-dimensions-v1`, with name/prefix/kind/inputRecords/anchorToken/references where needed. Native dimension tokens and parameter names are saved. `read_inputs` preserves the user expression while it matches the dimension's live value, otherwise returning the current literal.

Distance Line stores JSON on the sketch under `SketchedGearsTimingDistance`, keyed by UUID, plus a `definition` tag on the line. `objects`/`load_object` also expose this group in the editor. Generic editing uses the same four driving dimensions, writes back to the correct group and preserves the solver/line dimension. No duplicate registration in the normal attribute group.

`edit_object` validates geometry before `design.modifyParameters`, then updates metadata. Mutation must happen in the execute event so Fusion can roll back a failed command transaction. Cancel and validation must not create geometry. Contour lines/patterns are retained during changes to reduce the risk of lost Extrude profiles; this does not guarantee every possible change in Fusion.

## Important troubleshooting history

1. `Sketch.is3D` does not exist as assumed. Do not check planarity by reintroducing this property.
2. Rack caused duplicate point-on-line/coincident constraints and solver errors. Backend/guards were rebuilt; see the rack document and native guard tests. Do not blindly reapply the same constraint to user geometry.
3. Large sketches with many objects became slow: the user reported around 40 seconds for a gear in an existing sketch, about 8 seconds in a new sketch and just over a second for a separate rack sketch. Small objects do not imply few native solver dependencies. Do not conclude that Python mathematics is the bottleneck without measurement.
4. Gear symbols/Custom Graphics also left white ghost boxes after sketches were deleted. All such code/refresh/listeners were removed; restarting Fusion clears old transients. Do not reintroduce icons.
5. The Fusion loader had `__package__` unset. `importlib.import_module('.rack_command', __package__)` caused TypeError. Standard `from . import rack_command` works and is now used. Startup tests cover unset package. Do not revert imports to the incorrect form.
6. `ValueError: bad marshal data` occurred while loading a bytecode cache on Windows. Do not deliver local `__pycache__`/`.pyc` files to Fusion. `.gitignore` ignores these. Source syntax was checked separately without writing caches.
7. Distance Line reported `Some input argument is invalid` in **addDiameterDimension for calculation circle 1**. In 0.14.2, textPoint moved from the exact circle centre to `(center.x+diameter, center.y+diameter, 0)`. A local regression test requires the label to be outside the circle. Whether this correction resolves the native error has **not yet been confirmed by the user**. Error text now includes the step and the full traceback is logged.
8. Latest native startup error after 0.14.3: `SyntaxError: source code string cannot contain null bytes` when importing sketch_editor or its imports. All 26 source files here were examined: no null bytes, all parse. We did not change code based on guesses; a clean reinstall from ZIP was recommended. The cause in the Windows copy is undetermined. No explicit confirmation that reinstalling resolved it has arrived.

Core imports are caught by the entry point and shown in a modal dialog and `%TEMP%\SketchedGears-startup.log`. The Distance command is imported/registered separately last so errors there do not stop the other commands. **Ctrl + Alt + C** opens Text Commands in Fusion on Windows; the earlier reference to a View menu was misleading.

## Installation and artifacts

The Windows installation is normally `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\SketchedGears`. The folder must contain `SketchedGears.py`, `SketchedGears.manifest` and the other package files. The user runs Fusion in VMware.

For normal updates, stopping/starting the add-in may suffice, but Python modules can remain loaded. For startup/import/cache errors, close Fusion completely, replace the installation folder with a clean copy and restart. For a damaged copy, extract files from an archive on Windows rather than mixing them with old files.

Previously verified installation archive: `/tmp/SketchedGears-0.14.3.zip`. The current archive is `dist/SketchedGears-0.14.4.zip`. It contains the add-in folder and no bytecode caches; all archived Python files were parsed and ZIP CRC verified. **/tmp is temporary**; recreate the archive from current sources if needed. It is not a GitHub release. The ZIP was created after the latest code change for Distance Line editing.

## Further testing and next session

- Wait for the next task; this handoff does not request new feature work or a new release.
- Do not assume the latest version starts in the user's Fusion until the clean installation is confirmed.
- Later, test create/edit for every object, document saving/opening, changes to custom User Parameters with the add-in disabled, multiple objects in the same sketch and continued Extrude operation.
- In particular, test Distance Line dimension placement, horizontal/vertical/slanted lines, centres at line endpoints, generic editing, input changes without duplicate helpers and belts that are too short.
- `fusion_checks/TimingSmoke/` creates and edits independent pulleys/belts with Extrudes. `DistanceSmoke/` creates three lines without pulleys/belts and changes four manually created User Parameters; it also tests the generic editing path. Scripts create new unsaved documents.
- Physical timing-system fit must be tested when the printer works. Earlier user tests of standard gears/racks/internal gears and Fusion images are not evidence of the new belt profile's mechanical performance.
- `tools/SketchedGearsCleanup/` is an older migration/cleanup script for older User Parameter-based models, not the normal editor or an installation repair tool.
- `tools/render_*preview.py` generates mathematical SVG images, not images of actual Fusion geometry.

## Further reading

- [README and usage](../README.md)
- [Sketch-local storage and editor](sketch-local-editor.md)
- [Timing mathematics and Distance Line](belt-implementation.md)
- [Standard gear](implementation.md)
- [Rack](rack-implementation.md)
- [Internal Gear](internal-gear-implementation.md)
- [API research](fusion-api-research.md)

This handoff and the current code describe the latest decisions. Older document sections may reflect historical limitations or earlier implementation steps; do not restore old source links or icon solutions based on them.
