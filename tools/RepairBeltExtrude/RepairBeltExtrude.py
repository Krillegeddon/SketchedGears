"""Explicit repair of one selected belt Extrude; preserves the existing feature."""
from pathlib import Path
import sys
import traceback
import adsk.core
import adsk.fusion


def run(context):
    app = adsk.core.Application.get()
    root = str(Path(__file__).resolve().parents[2])
    sys.path.insert(0, root)
    try:
        from SketchedGears.belt_profiles import repair_candidates, rebind_ring
        design = adsk.fusion.Design.cast(app.activeProduct)
        if design is None or adsk.fusion.Sketch.cast(app.activeEditObject):
            raise ValueError('Open the design and finish sketch editing before repairing its belt Extrude.')
        candidates = repair_candidates(design, adsk.fusion, adsk.core)
        selected = [adsk.fusion.ExtrudeFeature.cast(s.entity) for s in app.userInterface.activeSelections]
        selected = [s for s in selected if s is not None]
        if selected:
            candidates = [c for c in candidates if any(c[0] == s for s in selected)]
        if len(candidates) != 1:
            raise ValueError('Select exactly one SketchedGears belt Extrude in the timeline and run this script again.')
        feature, sketch, prefix = candidates[0]
        rebind_ring(design, feature, sketch, prefix)
        design.computeAll()
        profile = adsk.fusion.Profile.cast(feature.profile)
        if profile is None or profile.profileLoops.count != 2:
            raise RuntimeError('Fusion did not retain the selected ring profile after recomputation.')
        if feature.healthState != adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState:
            raise RuntimeError(feature.errorOrWarningMessage)
        app.userInterface.messageBox('Rebound the existing belt Extrude to its current ring profile.\n'
            'Check the result before saving. Its ring selection is now tracked by the running add-in.')
    except Exception:
        app.userInterface.messageBox('Belt Extrude repair failed:\n'+traceback.format_exc())
    finally:
        sys.path.remove(root)
