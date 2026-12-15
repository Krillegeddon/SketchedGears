# Sketch-local editor — version 0.12.1

The timing UI now accepts **Pitch** directly (default **5 mm**) for belts and pulleys. The editor displays pitch for existing timing objects as well. The internal geometry and stored module values described below remain module-based: `module = pitch / PI`. User expressions are converted at the UI boundary and remain linked. Standard gear/rack/internal-gear Module fields are unchanged.

Object values are stored in the sketch and changed through **Create → Sketched Gears → Edit Object**. As of 0.12.1, all canvas gear symbols and their click handling have been removed. There are no global selection, document or command events that redraw graphics or automatically open the editor.

## Usage

1. Edit the sketch and open **Create → Sketched Gears → Edit Object**.
2. Select an object in the **Object** list. The list supports Cogwheel, Rack, Internal Gear, Timing Belt and Timing Pulley.
3. Alternatively, click **Pick Object** and select its centre/start point or tagged SketchedGears geometry. A preselection before the menu command can also select the correct object.
4. Change the inputs and press OK. The same contour lines and native pattern are preserved.
5. Cancel makes no changes. Switching objects displays the new object's saved values; hidden fields are not part of the selected object's update.

Restart Fusion after upgrading from the icon version to clear its existing transient graphics and old Python event handlers. Existing objects using the current storage format do not need to be recreated for this change.

## Storage

The Create commands do not create User Parameters. Native model parameters still exist under each sketch, because standard sketch dimensions drive the geometry. Metadata, internal identity, source expressions and entity references are stored in sketch attributes. No Custom Feature or Preview API is needed.

`local_parameters.py` encodes logical inputs as positive diameter dimensions on construction circles. For input index i, the offset is `o=0.05*(i+1) cm`:

- Length: `D=o+value`.
- Tooth count: `D=o+teeth*0.01 cm`.
- Angle: `D=o+(angle/(1 rad))*0.01 cm`.

The offset allows zero backlash or clearance without requiring a zero-diameter circle. Contour expressions reference the inverse encoding. Tooth count uses native round() to avoid floating-point rounding in pattern quantity. UI validation still rejects non-integers.

Metadata uses schema 8, storage `sketch-dimensions-v1` and attribute group `SketchedGears`. Dimensions and anchors are retrieved through Design.findEntityByToken. Token strings are not compared as identities. Manually renamed model parameters can therefore still be found through the dimension. Extra construction circles carry the input dimensions and must not be deleted.

Inputs remain native after disabling the add-in. The editing dialog itself requires the add-in. The model's built-in validity limits are checked before updating with Design.modifyParameters. This does not guarantee that all downstream Extrude operations can be solved for every change.

## Timing system

New Timing Belts have five independent inputs: teeth/module/thickness/tooth_height/flank_angle. Older sampled belts retain their original four inputs. Timing Pulley has five independent inputs: teeth/clearance/module/thickness/tooth_height. All appear in the editing dialog. No reference to a belt is saved. Shared User Parameter expressions can be entered manually. See the [timing model](belt-implementation.md).

## Verification

Local tests cover storage, units, expressions, validation, failed batches, persistent references, preselection and switching objects in the dialog. An editor registration test checks that only the menu command is added, without global editor events or the Custom Graphics API. Separately, the add-in now registers command/document events for native-solve recovery; these never draw graphics or open the editor.

Executable Fusion scripts are in `fusion_checks/SketchLocalSmoke/` and `fusion_checks/TimingSmoke/`. The native solver, Extrude, saving/reopening and UI still need verification in Fusion. Test procedure:

1. Switch between all five object types and check that the correct fields are visible.
2. Change values and check that the correct object and any Extrude update.
3. Check Cancel, Undo/Redo, multiple objects and a shared centre point.
4. Save and reopen the document; check the same menu workflow.
5. Check that no gear symbol appears and ordinary sketch clicks do not open the editor.


Since 0.14.4, internal object prefixes are created automatically. The Name field has been removed from all Create dialogs. The Object list and Pick Object still work; no user-chosen name is needed.
