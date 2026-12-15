# SketchedGears

Watch the demos on YouTube:

- [Timing pulleys and belts](https://www.youtube.com/watch?v=a23I2qnoe5c)
- [Cogwheels and racks](https://www.youtube.com/watch?v=_UNanHQFZHA)

Create parametric gears, timing belts, pulleys and racks in Autodesk Fusion sketches.

## Installation — download, copy, run

### 1. Download from GitHub

**[Download SketchedGears as a ZIP file](https://github.com/Krillegeddon/SketchedGears/archive/refs/heads/main.zip).**

You can also download it from the [project page](https://github.com/Krillegeddon/SketchedGears):
click the green **Code** button above the file list, then **Download ZIP**.
You do not need Git or to clone the repository.

Extract the ZIP file (on Windows, right-click it and choose **Extract All**).
Open the extracted `SketchedGears-main` folder. Inside it, find the **`SketchedGears`**
folder containing `SketchedGears.py`, `SketchedGears.manifest` and the other add-in files.
**Copy this entire inner folder**, including all its files and subfolders.

### 2. Copy it to Fusion's AddIns folder

**Windows:** press **Win + R**, paste this path and press **Enter**:

```text
%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns
```

**macOS:** in Finder, press **Cmd + Shift + G**, paste this path and press **Return**:

```text
~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns
```

Paste the `SketchedGears` folder there. The result should look like this:

```text
AddIns/
└── SketchedGears/
    ├── SketchedGears.py
    ├── SketchedGears.manifest
    └── ...the other add-in files and folders
```

Some Fusion installations use **Autodesk Fusion** instead of **Autodesk Fusion 360**
in the path. If the folder does not exist, use your existing Fusion API folder;
create `AddIns` inside it if needed. You can also use **Add from device** in
**Scripts and Add-Ins** to select the copied `SketchedGears` folder (or its
`SketchedGears.py` file, if the dialog asks for a file).
[Autodesk's installation instructions](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/UsingSamplesFromGitHub_UM.htm)
cover locating and registering add-ins.

### 3. Start the add-in

1. Open Fusion and go to **Utilities → Add-Ins → Scripts and Add-Ins**.
2. Open the **Add-Ins** tab and select **SketchedGears**. If it is not listed,
   use **Add from device** as described above.
3. Click **Run** and enable **Run on Startup** to load it automatically next time.
4. Create or edit a sketch. The commands are under **Create → Sketched Gears**.

### Updating an existing installation

Stop **SketchedGears** in **Scripts and Add-Ins**, download and extract the ZIP
again, and replace the installed `SketchedGears` folder with the new inner folder.
Start the add-in again. If Fusion still shows the old behaviour, close and reopen
Fusion to clear previously loaded Python modules.

## About SketchedGears

**Version 0.15.0 — SketchedGears**, with the experimental sketch-local editor. New objects store their inputs as sketch dimensions and are edited through **Create → Sketched Gears → Edit Object**. The Create commands do not create User Parameters. [Try the experiment and read its limitations](docs/sketch-local-editor.md). Older objects are not converted automatically.

**As of 0.14.4, there is no Name field.** Objects receive automatic internal IDs, without new User Parameters. Edit by selecting an object in the editor or picking its centre/start point/tagged geometry.

All commands are grouped under **Sketch → Create → Sketched Gears**.

A Python add-in for Autodesk Fusion with six sketch commands in an active **2D sketch**:

- **Create → Sketched Gears → Cogwheel** — gear from a centre point.
- **Create → Sketched Gears → Rack** — rack from a pitch line, start point and back point.
- **Create → Sketched Gears → Timing Belt** — four-curve tooth definition and circular print layout.
- **Create → Sketched Gears → Length Constraint** — sets a normal line length dimension from pitch and belt/pulley tooth counts.
- **Create → Sketched Gears → Timing Pulley** — independent timing pulley from pitch, tooth count and belt profile dimensions.
- **Create → Sketched Gears → Internal Gear** — rigid ring gear with internal involute teeth.

For **Cogwheel**, select a centre point and enter five geometry parameters:

- **Number Of Teeth** — integer tooth count, 8–128 in the first version.
- **Module** — metric module in mm, default 1 mm. A positive value or an expression referencing a shared module parameter.
- **Root Fillet Radius** — positive radius for the line-approximated root fillet.
- **Pressure Angle** — pressure angle in degrees, default 20°. Must be greater than 0° and less than 45° and produce a valid contour together with the other values.
- **Backlash** — reduction of tooth thickness along the pitch circle for this gear, default 0 mm. Must be zero or positive.

**Pitch Diameter** is displayed as read-only information and updates when Module or Number Of Teeth changes: `Pitch Diameter = Module × Number Of Teeth`. With module 1 mm, the pitch diameter is 10 mm for 10 teeth and 15 mm for 15 teeth. The geometry is a metric, unshifted spur gear. Manufacturing undercut and the tool-generated root trochoid are not modelled.

Use the same module and pressure angle for gears that will mesh. You can create a shared User Parameter, such as `GearModule = 1 mm`, and enter `GearModule` in the Module field for both gears. The expression is saved so that changing the shared parameter later affects both. Module and pressure angle are basic requirements; correct centre distance, clearance and possible undercut still need to be considered.

Backlash is distributed symmetrically between the two tooth flanks and does not change the pitch, tip or root diameter. The value means **tooth thinning for one gear**, not the total backlash of the gear pair. At nominal centre distance, both gears' tooth thinning contributes to the pair's circular backlash: for example, 0.05 mm on each gear gives a nominal total of 0.10 mm. This is an ideal geometric relationship, not a check of tolerances or interference. [KHK describes tooth thinning and backlash](https://khkgears.us/media/1n2lxhd5/gear-solutions_khk_a-primer-on-backlash-and-its-purpose-in-gear-designs.pdf).

**8 and 10 teeth are supported as sketch contours.** At low tooth counts, undercut and interference with the mating gear are relevant. This model retains its simplified root transition and calculates neither tool-generated undercut nor profile shift. A closed contour therefore does not mean that a gear pair will work without interference. See [KHK's explanation of undercut](https://khkgears.us/media/e5hdctid/gear-solutions_khk_addendum-modification-and-undercut.pdf).

## Create your first gear

1. Create or edit a **2D sketch** with **Capture Design History** enabled.
2. Open **Create → Sketched Gears → Cogwheel** and select a centre point.
3. Enter the tooth count and dimensions, then press **OK**.
4. Finish the sketch and use Fusion's standard **Extrude** on the gear profile.

The point can also be selected in the dialog. Construction geometry consists of the pitch circle and two radii bounding one tooth pitch. Only the master tooth's normal contour is included in a **true circular sketch pattern** with `Number Of Teeth` total instances, including the original.

## Rack

Since version **0.7**, the rack has sharp root corners. The Fillet field, root fillet calculations and their helper points/dimensions have been removed. The master tooth has 6 normal line segments instead of 18. The gear's fillet is retained.

1. Draw a straight **Pitch Line**, usually as construction geometry.
2. Create or select a **Start Point** on the line. It marks where the first tooth's rising flank crosses the pitch line, not the contour's leftmost edge. The root corner lies slightly behind the point.
3. Create or select a **Back Point** on the back of the rack. The point must lie both to one side of the pitch line and forward or backward from the start point along the line.
4. Open **Create → Sketched Gears → Rack** and select the line and both points. All references must be in the same active sketch. They can also be preselected.
5. Enter **Module**, **Number Of Teeth**, **Pressure Angle** and **Backlash**. The rack supports 1–128 teeth.
6. Check the direction shown in the dialog and press OK. Finish the sketch and extrude the closed profile if desired.

For a horizontal pitch line, a Back Point to the right of the start point makes the rack extend to the right; to the left makes it extend to the left. If Back Point is above the line, the teeth point down, and vice versa. The same principle uses projections along/across the line when the pitch line is vertical or rotated; the order of the line's endpoints does not change the result.

The distance from Back Point to the pitch line determines the backing position. It must exceed **1.25 × Module** to leave material behind the tooth roots. The point's position along the line determines only direction, not rack length. One tooth pitch is `π × Module`; the tooth count controls a native linear sketch pattern. Three normal lines close the backing and ends. The user's original lines retain their construction status. A normal pitch line can therefore split the profile; the user decides which lines should be construction geometry.

In the experiment, the rack's four inputs are stored as model dimensions in the sketch and edited through Edit Object. Height has no extra User Parameter: a construction line through Back Point directly controls the two rear corners. Generated helper lines are construction geometry. Flanks and root corners consist of straight lines. Backlash means tooth thinning along the pitch line for this rack. Existing racks are not changed automatically; the simplified geometry applies to newly created racks.

Direction and tooth side are chosen at creation. Native constraints are intended to follow normal reference movement and height changes; dragging Back Point across the pitch line or across the perpendicular through the start point to reverse an existing rack automatically is not supported in this version.

![Mathematical rack preview, not a Fusion screenshot](docs/rack-preview.svg)

## Timing Belt and Timing Pulley

Version **0.15.0** creates Timing Belts using the manually demonstrated **two circular arcs and two straight flanks per tooth**. Three radial construction lines control the master sector. There are no per-corner X/Y dimensions and no sampled flank segments.

Create **Create → Sketched Gears → Timing Belt** from a centre point:

| Input | Meaning |
| --- | --- |
| Pitch | Distance between teeth along the pitch line; default `5 mm`. |
| Number Of Teeth | Determines pitch length and circular print diameter, 8–512 within profile validity limits. |
| Thickness | Continuous backing, excluding the teeth; default `2 mm`. |
| Tooth Height | Radial height below the backing's inner surface; default `1.2 mm`. |
| Flank Angle | Angle to the inward radius at the tooth root; default `20 deg`. |

The land arc and the tooth-root sector each occupy **`180 deg / Number Of Teeth`**. The tip arc is concentric with the root arc. Both radii are dimensioned from the selected centre:

```text
pitch radius = NumberOfTeeth * Pitch / (2 * PI)
root radius  = pitch radius - Thickness / 2
tip radius   = root radius - ToothHeight
outer radius = pitch radius + Thickness / 2
```

The straight flanks use the **short intersection** with the tip circle. One flank has a derived length dimension and the other is Equal; the Flank Angle input controls that length. This excludes the far-side long-chord solution observed in the manual experiment. The centre is not fixed by the add-in.

Pitch Diameter is displayed as information. Extrude the **ring** between the toothed inner contour and the outer circle; set axial width with Extrude. Native Extrude selection tracking still needs testing after tooth-count changes. The existing profile-recovery mechanism remains in use and includes the new Flank Angle input.

All five belt inputs live in sketch-owned dimensions. **Edit Object** edits them without replacing the arcs, lines or circular pattern. Shared User Parameter expressions may be entered in any field. New User Parameters are not created automatically. Create a new belt to try the new construction; old sampled belt objects are not converted.

**Timing Pulley currently retains its previous sampled profile and five independent inputs**: Number Of Teeth, Pitch, Belt Thickness, Tooth Height and Clearance. Matching the pitch and radial dimensions does not make it an exact conjugate of the new half-pitch, radial-angle belt profile. Updating the pulley contour is separate work; do not treat 0.15.0 as verification of a new matched drive pair. Standard Cogwheel, Rack and Internal Gear geometry is unchanged.

Both timing profiles are custom, not certified T5/HTD/GT2 definitions. The pitch line is assumed at the backing midline. Physical fit and TPU deformation require testing.

For geometry and native API details, see [belt implementation](docs/belt-implementation.md). **`fusion_checks/BeltSmoke/`** tests the new construction in a new unsaved Fusion document; native execution is still pending. The older timing-family illustration below depicts the sampled belt/pulley model.

![Legacy timing family: mathematical preview at different scales](docs/timing-preview.svg)

## Length Constraint

For a simple centre-distance link, draw a normal or construction line and open
**Create → Sketched Gears → Length Constraint**, directly below Timing Belt.
Select the line and enter **Pitch**, **Belt Number Of Teeth**, **Pulley 1 Number Of
Teeth** and **Pulley 2 Number Of Teeth**. You can use shared User Parameters such
as `Belt_Pitch`, `Belt_T`, `SmallPulley_T` and `BigPulley_T`.

The command writes the following approximate open-belt formula into a single
ordinary aligned length dimension, reusing an existing driving aligned dimension:

```text
Belt_Pitch / 4 * (Belt_T - (SmallPulley_T + BigPulley_T) / 2 + sqrt((Belt_T - (SmallPulley_T + BigPulley_T) / 2)^2 - 2 * ((BigPulley_T - SmallPulley_T) / PI)^2))
```

**Length Adjustment** adds a signed length to the calculated centre distance,
with a default of **0 mm**. For example, `-0.5 mm` brings the pulley centres
0.5 mm closer for more slack; `+0.5 mm` moves them farther apart and increases
the required belt path length. This adjustment is to centre distance, not to the
belt's total length. It can reference a shared length parameter such as
`Belt_Adjustment`; the reference remains in the normal dimension expression.
The command does not create that User Parameter for you or calculate tension.
Choose the adjustment for your actual belt material and fit.

Pitch is a length; tooth counts are positive, unitless integers. The result is
exact for equal pulleys and approximate for unequal pulleys. At 5 mm pitch,
55 belt teeth and 12/35 pulley teeth it gives 76.5623 mm, about 0.011 mm above
the exact pitch-line centre distance. Accuracy decreases for large pulley size
differences and short centre distances. No stretch or pretension is included.

The line must be free to change length. Fixed/projected lines and existing
horizontal/vertical endpoint dimensions need to be released first. Lines already
controlled by Timing Distance Line must use a separate ordinary line for this command.
Initial inputs or adjustments that produce overlapping pulley pitch circles are rejected.

No helper circles, User Parameters, object metadata or recompute callbacks are
created. Later changes to referenced User Parameters are evaluated by Fusion's
normal dimension system. Edit the expression through Fusion's normal dimension
editor; rerunning Length Constraint replaces it with the newly entered inputs.
The dialog starts with defaults when reopened. It does not guarantee a cure for unrelated Fusion update bugs.
Local formula, dialog and API-boundary tests pass; native Fusion verification
is pending.

## Internal Gear

Since version **0.9**, **Create → Sketched Gears → Internal Gear** creates a rigid ring gear. Select a centre point in the active sketch and enter **Number Of Teeth**, **Module**, **Root Fillet Radius**, **Pressure Angle**, **Backlash** and **Back Thickness**. Defaults are 64 teeth, module 1 mm, root fillet radius 0.15 mm, pressure angle 20°, backlash 0 mm and back thickness 2 mm. **Pitch Diameter** is displayed as information.

This uses internal involute flanks. The timing system is described separately above. **Back Thickness** is the radial material thickness outside the tooth roots. Select the ring region between the tooth contour and outer circle when extruding. Six sketch-owned input dimensions allow later editing through Edit Object.

Use the same module and pressure angle as the external gear. Nominal centre distance is `(ring pitch diameter − gear pitch diameter) / 2`. For example, module 1 mm, 64 ring teeth and 24 gear teeth give a 20 mm centre distance. The ring and gear therefore have different centre points.

This model requires tooth tips outside the base circle: at 20° at least **34 teeth**, at 14.5° at least **63**. Up to 128 teeth are supported. The dialog validates the contour but **does not check interference with a specific mating gear**. Small mating gears and small tooth count differences can cause problems even if both individual contours are valid. See [model, limitations and verification](docs/internal-gear-implementation.md).

![Mathematical preview of a ring gear and mating gear](docs/internal-gear-preview.svg)

## Edit after creation

Edit the sketch and open **Create → Sketched Gears → Edit Object**. Select an object in the **Object** list or use **Pick Object** to select its centre/start point or tagged geometry. Change the values and press OK. Internal identity and original references are preserved during editing. No gear symbols are drawn in the sketch.

Values are stored in standard sketch dimensions, while metadata and source expressions are saved in sketch attributes. Geometry updates through native dimensions and patterns; the contour is neither deleted nor recreated. No User Parameters are created. Model parameters remain under the sketch in Fusion's parameter dialog. Extra construction circles carry the input dimensions and must not be deleted.

Older objects retain their previous User Parameter control and are still edited through **Change Parameters**. They are not converted automatically. The editor uses neither Custom Graphics handles nor Preview Custom Features.

Cancel makes no changes. Each tooth profile's validity limits are checked before applying edits. Preserving native contours reduces the risk of lost Extrude references, but does not guarantee that Fusion can solve every change. See [test status and manual checklist](docs/sketch-local-editor.md).

## Clean up gears from version 0.1

Updating the add-in does not change existing documents. A separate tool removes old helper User Parameters without recreating the gear:

1. Copy the entire project to the computer running Fusion, preserving the folder structure, and update the add-in to the latest version.
2. Save the document and start editing the sketch containing the old gears.
3. Add **`tools/SketchedGearsCleanup/`** as a **script** in Scripts and Add-Ins.
4. Run the script and press OK in **Clean Up SketchedGears Parameters**.
5. Check parameters and any Extrude operations. The operation can be reversed with Undo.

The tool processes old SketchedGears gears in the active sketch. It rewrites expression references, preserves existing contour lines and patterns, and removes helper User Parameters that Fusion allows it to delete. It adds two helper points with standard sketch dimensions to share root calculations. Parameters still in use that cannot be deleted are retained and reported. On failure, the command transaction is aborted. It preserves the old profile's three inputs and does not add editable Pressure Angle or Backlash.

**The cleanup tool and the new expression links need testing in Fusion.** Local tests verify the expanded formulas' values, references and absence of circular dependencies, but do not replace Fusion's solver or Extrude checks.

## Automatic update recovery

If Fusion leaves a generated contour behind after a projected centre or parameter changes, the running add-in now checks for driving dimensions that disagree with the actual geometry. After you close the command or finish sketch editing, it requests a full recompute only if such a mismatch is found. Existing SketchedGears objects are covered too. It does not rebuild on every command when geometry is consistent.

This recovery requires the add-in to be running. With it disabled, **Modify → Compute All** (`Ctrl+B` on Windows) remains the manual workaround. Local detection/event tests pass; verification of the automatic recovery inside Fusion is still pending.

### Belt Extrude profile tracking

While the add-in is running, it records a confirmed single belt-ring selection on a solid **New Body** Extrude. If tooth count or other belt inputs change, it reconnects the same Extrude to the current ring profile. It preserves the feature and its extrusion settings. Cuts, surfaces and multiple-profile selections are not managed this way.

If an older model has already turned into a disk, edit that Extrude and select the belt ring once with the updated add-in running. Alternatively, add `tools/RepairBeltExtrude/` as a **script** in Scripts and Add-Ins; select the belt Extrude in the timeline and run it. The tool requires the full repository folder structure and leaves the document unsaved for inspection. Subsequent belt input changes are then tracked automatically. This profile-tracking correction passes local tests but still needs native Fusion verification.

## Geometry and accuracy

The contour uses 12 involute points per flank, 6 line segments per root fillet and 4 segments across the tooth tip. Root bottoms between the sector boundary and fillet are straight chords. The radius specifies the circle on which the fillet points lie; the created line segments approximate that circle.

The first flank segment connects the root point to the first involute point. Below the base circle, it becomes an approximately radial extension. The root fillet is tangent to the directions of its two neighbouring lines in the mathematical model; it is not an exact tool-generated gear root. This is a sketch generator using line approximations, not a verified gear manufacturing model.

![Mathematical preview, not a Fusion screenshot](docs/gear-preview.svg)

## Verification status

Local tests cover dimensions, involute points, fillet radius and tangency, sector boundaries, contour closure, self-intersections, scaling and unchanged master topology when tooth count changes. Run from the project root:

```bash
python3 -m unittest discover -s tests -v
```

The user has tested gears and racks, including version 0.7's sharp rack roots, in Fusion. **The timing system and internal ring gear have not yet been tested in Fusion or printed here.** Fusion's expression evaluation, solver and Extrude after changes need integration testing. An unchanged number of master segments reduces reference changes, but does not guarantee that Fusion preserves the Extrude profile.

An executable integration test is in **`fusion_checks/SketchedGearsSmoke/`**. Add that folder as a **script** in Scripts and Add-Ins and run it. The script creates a new unsaved document, creates the gear and an Extrude, changes parameters and checks, among other things, the body's volume against the expected contour. The document remains open for inspection. The test is prepared but has not yet been run in Fusion.

For racks, **`fusion_checks/RackSmoke/`** creates a new unsaved document and tests four tooth-side/travel-direction combinations, rotated and vertical pitch lines, tooth counts 1 and 5, module, pressure angle, backlash, and Back Point movement with a downstream Extrude. This test is also prepared but has not yet been run in Fusion.

Version 0.6.1's dialog selection also needs manual testing: start with no preselection, only the line preselected, line + start point preselected, and all three references preselected. Confirm that Back Point can be activated and selected, selections can be cleared/changed, and editing a numeric field does not move selection focus. After updating, restart Fusion so all updated Python modules are loaded.

See [gear implementation](docs/implementation.md), [rack mathematics and references](docs/rack-implementation.md) and [API research](docs/fusion-api-research.md).

For belts, **`fusion_checks/BeltSmoke/`** creates a new unsaved document with a free centre, verifies two arcs and two lines per tooth plus three construction lines, and checks the same Extrude through 60/100/101/170/180/224/225/230/285 teeth and changes to all five inputs. It records native volume before existing profile recovery and verifies the final volume against exact circular-arc area. The script is prepared but has not been run in Fusion here. See [belt model and implementation](docs/belt-implementation.md).

For ring gears, **`fusion_checks/InternalGearSmoke/`** provides equivalent checks of the ring profile, Extrude and all six parameters. It is prepared but has not yet been run in Fusion.

The experiment's new integration test is **`fusion_checks/SketchLocalSmoke/`**. It checks all four profiles, zero new User Parameters and downstream Extrudes. It is prepared but has not been run in Fusion here. The Gear/Rack/Internal smoke scripts use explicit legacy mode for older parameter regressions. BeltSmoke and TimingSmoke test the new sketch-owned timing inputs.

## Installation troubleshooting

Do not copy `__pycache__` folders or `.pyc` files to Fusion. If startup reports `ValueError: bad marshal data`, close Fusion and delete `__pycache__` in the installed `SketchedGears` folder. Then copy the entire current add-in folder and restart Fusion; Python recreates its cache.

On startup failure, version 0.13.1 displays an error dialog and saves the full error text to `SketchedGears-startup.log` in the operating system's temporary folder. On Windows, press **Win + R**, enter `%TEMP%\SketchedGears-startup.log` and press Enter. **Ctrl + Alt + C** opens Fusion's Text Commands panel. An import or registration error in Length Constraint is reported separately so the other commands can start.

When upgrading across the rename, stop and unregister the previous installation in Scripts and Add-Ins. Then register the `SketchedGears/` subfolder as described below and restart Fusion. Older test objects must be recreated; compatibility with the previous internal document identifier is not retained.

## Development

New development session: read the [handoff and current project status](docs/session-handoff.md) first.
