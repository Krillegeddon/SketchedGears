# Native four-curve Timing Belt check

Update the complete `SketchedGears/` add-in source folder first and restart the add-in (restart Fusion if Python modules remain cached). Add this `BeltSmoke` folder under **Scripts and Add-Ins → Scripts** and run it. The full repository layout is needed so the script can import the updated add-in modules.

The script opens a **new unsaved document**, leaving existing designs intact. It keeps the centre free and verifies:

- Two real arcs and two straight lines per tooth; only three construction guide lines.
- 60→100→101→170→180→224→225→230→285→60 tooth updates, pitch, backing, height and flank angle.
- The same original four master curves and the same Extrude throughout.
- Healthy final Extrude and volume against exact circular-arc area.
- Native volume/health **before** calling existing profile recovery, with recovery status recorded separately.

The result is written to the operating system's temporary folder as `SketchedGears-arc-belt-smoke.json`, on failure too. A successful recovered result does not prove that native Extrude selection tracking worked without recovery. The document remains open for inspection.

This test has been syntax checked outside Fusion; it has not been executed in Fusion here.
