# Timing-belt pattern update order experiment

This experiment investigates the reported failure when a shared tooth parameter
changes from 55 to 56 or 100. It does **not** change production object creation,
existing files, or Extrude profile selections. Native execution is pending.

Add this folder as a **script** in Fusion's Scripts and Add-Ins and run it with
SketchedGears enabled. It imports the running add-in's geometry helpers, so the
script folder can be copied independently. Without a running add-in, keep the
full repository structure. The script creates four new, unsaved documents and
leaves them open. No existing documents are changed or saved.

Each document starts at 55 teeth and uses the same master entities, pattern and
0.4 cm New Body Extrude through 56, 100, 54, and 55 teeth. All updates are through
a shared User Parameter. Objects deliberately have no object metadata or tagged
outer circle, so production automatic recovery cannot repair them during this
experiment. Input storage and coordinate formulas mirror production.

| Variant | Dependency / update strategy | What it tests |
| --- | --- | --- |
| `direct` | Master and pattern quantity both reference the input tooth count, as in production. | Baseline reproduction. |
| `coordinate-dependent` | Pattern quantity is derived from the angular span calculated from four endpoint coordinate dimensions. | Whether an explicit parameter dependency on master dimensions changes the outcome. This does not guarantee completion of the sketch geometry solve. |
| `separate-sketch` | Master and outer circle are in an earlier sketch; a later sketch uses linked projections and the pattern. | Whether separating timeline dependencies stabilizes profiles. Patterning projected curves itself must be validated in Fusion. |
| `staged` | Roll the Extrude out, change the master input while pattern quantity retains its old literal, verify all master vertices, then set the new pattern count and restore the timeline. | The proposed two-stage update with downstream evaluation delayed until both steps finish. |

The staged case explicitly controls the two writes. It is not an automatic
interceptor for edits in Fusion's native Parameters dialog; making it automatic
would require an additional supported mechanism. The normal command-terminated
handler runs after the edit and cannot guarantee a pre-edit sequence.

Every update is recorded **before** Compute All, followed by a separately labelled
Compute All diagnostic. The same geometry remains in place for subsequent steps;
there is no profile reassignment or per-step recreation. Later steps therefore
start from the previous Compute All state, which must be considered when reading
results. Per-variant creation/API errors are recorded rather than hidden.

The report checks:

- Master vertex positions versus the expected geometry for the new tooth count.
- Pattern quantity and geometric endpoint connectivity of all patterned lines
  (1e-6 cm tolerance, degree two at every vertex, expected vertex count).
- Current sketch profile loop counts and areas versus Extrude's selected loops.
- Body volume against the mathematical ring, feature health, and retained
  original master/Extrude identity.
- Parameter-write duration, excluding inspection and the diagnostic Compute All.

Results are written to `SketchedGears-pattern-order.json` in the OS temporary
folder and to Text Commands. The final dialog reports each variant independently.
These are API-driven parameter edits, not an instrumented capture of Fusion's
interactive internal solve order. A passing alternative is evidence for a
workaround, not proof of the internal cause or a production-ready solution.

## API constraints behind the experiment

CircularPatternConstraint exposes quantity as a ModelParameter, but no public
per-constraint evaluation-order property is documented:
[quantity](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_CircularPatternConstraint_quantity.htm).

[Sketch.project2](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_Sketch_project2.htm)
supports explicitly linked projections, which are used in the separate-sketch case.

[Sketch.isComputeDeferred](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_Sketch_isComputeDeferred.htm)
batches edits to a whole sketch. Autodesk warns of dependent-feature/profile
problems when editing an existing sketch with deferred compute, and documents
rolling the timeline to just after the sketch before editing. It does not expose
a way to defer only a CircularPatternConstraint while the master solves.

Custom Features provide a compute callback with declared dependencies, but are
still documented as Preview and have restrictions on edits during compute.
They are a larger architectural option, not a proven drop-in solution here:
[Custom Features](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/CustomFeatures_UM.htm).
