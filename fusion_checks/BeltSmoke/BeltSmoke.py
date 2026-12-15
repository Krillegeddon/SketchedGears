"""Run in Fusion: NEW unsaved arc-belt document, free centre and one Extrude.

Checks native parameter writes, curve counts, exact arc area, all five inputs
and the same master/Extrude identities. Records native volume before invoking
existing profile recovery, so a topology failure is not hidden by that repair.
"""
import json
import math
from pathlib import Path
import sys
import tempfile
import traceback

import adsk.core
import adsk.fusion


def expected_area(values):
    from SketchedGears.belt_arc_geometry import build_arc_belt_from_inputs
    return build_arc_belt_from_inputs(values).material_area


def run(context):
    app = adsk.core.Application.get()
    repo = str(Path(__file__).resolve().parents[2])
    target = Path(tempfile.gettempdir())/'SketchedGears-arc-belt-smoke.json'
    report = {'completed':False,'snapshots':[]}
    sys.path.insert(0,repo)
    try:
        from SketchedGears.belt_backend import create_belt
        from SketchedGears.belt_arc_geometry import ARC_BELT_INPUT_KEYS
        from SketchedGears.sketch_storage import edit_object,load_object,resolve
        from SketchedGears.recompute_guard import Controller
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        component = design.rootComponent
        sketch = component.sketches.add(component.xYConstructionPlane)
        sketch.name = 'Four-curve Timing Belt - free centre'
        center = sketch.sketchPoints.add(adsk.core.Point3D.create(1,2,0))
        initial = (60,.5/math.pi,.2,.12,math.radians(20))
        prefix = create_belt(design,sketch,center,initial,{},'ArcBelt')
        if design.userParameters.count != 0:
            raise AssertionError('The creator must not create User Parameters.')
        design.computeAll()
        rings = [p for p in sketch.profiles if p.profileLoops.count == 2]
        if len(rings) != 1:raise AssertionError('Expected exactly one belt ring.')
        ext_input = component.features.extrudeFeatures.createInput(
            rings[0],adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        extent = adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByString('10 mm'))
        ext_input.setOneSideExtent(extent,adsk.fusion.ExtentDirections.PositiveExtentDirection)
        extrude = component.features.extrudeFeatures.add(ext_input)
        recovery = Controller(app,adsk.fusion,adsk.core)
        recovery.check_design(design)  # Capture the user's initially valid ring intent.
        extrude_token = extrude.entityToken
        masters = [resolve(design,sketch,token)
                   for token in load_object(sketch,prefix)['masterTokens']]
        if len(masters) != 4:raise AssertionError('Expected four tagged master curves.')
        tokens = [(c,c.entityToken) for c in masters]
        cases = [initial]+[(n,*initial[1:]) for n in (100,101,170,180,224,225,230,285,60)]
        cases += [(100,.6/math.pi,.3,.09,math.radians(25)),initial]
        for values in cases:
            row = {'teeth':values[0],'flank_angle_deg':math.degrees(values[4])}
            report['snapshots'].append(row)
            expressions = {k:str(v) if k=='teeth' else f'{v} {"rad" if k=="flank_angle" else "cm"}'
                           for k,v in zip(ARC_BELT_INPUT_KEYS,values)}
            edit_object(design,sketch,prefix,expressions)
            design.computeAll()
            row['native_health'] = str(extrude.healthState)
            try:row['native_volume_cm3'] = sum(b.volume for b in extrude.bodies)
            except Exception:row['native_volume_error'] = traceback.format_exc()
            row['recovery_status'] = recovery.check_design(design)
            lines = [c for c in sketch.sketchCurves.sketchLines if not c.isConstruction]
            arcs = [c for c in sketch.sketchCurves.sketchArcs if not c.isConstruction]
            helpers = [c for c in sketch.sketchCurves.sketchLines if c.isConstruction]
            row.update(lines=len(lines),arcs=len(arcs),helpers=len(helpers),centre_fixed=center.isFixed,
                       expected_volume_cm3=expected_area(values))  # Extrude depth is 1 cm.
            if len(lines)!=2*values[0] or len(arcs)!=2*values[0] or len(helpers)!=3:
                raise AssertionError('Wrong arc/line/helper counts: '+str(row))
            if center.isFixed:raise AssertionError('The centre must remain free.')
            if not all(any(e==curve for e in design.findEntityByToken(token) or ()) for curve,token in tokens):
                raise AssertionError('A master curve was replaced.')
            if not any(e==extrude for e in design.findEntityByToken(extrude_token) or ()):
                raise AssertionError('The Extrude was replaced.')
            if extrude.healthState!=adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState:
                raise AssertionError('Extrude failed: '+extrude.errorOrWarningMessage)
            if extrude.bodies.count!=1:raise AssertionError('Expected one belt body.')
            row['volume_cm3'] = extrude.bodies.item(0).volume
            row['passed'] = math.isclose(row['volume_cm3'],row['expected_volume_cm3'],rel_tol=1e-5,abs_tol=1e-7)
            if not row['passed']:raise AssertionError('Extrude volume differs from exact arc-belt area.')
        report['completed'] = True
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        sys.path.remove(repo)
        target.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    app.userInterface.messageBox(('Arc belt checks PASSED.' if report['completed'] else 'Arc belt checks FAILED.')
        +'\nReport: '+str(target)+'\nNew unsaved document remains open.'
        + ('\n\n'+report['error'] if 'error' in report else ''))
