"""Fusion-only regression: all four local-input objects and downstream Extrudes.

Creates a NEW unsaved document. The script does not exercise canvas mouse events;
see docs/sketch-local-editor.md for that manual checklist.
"""
import json
import math
from pathlib import Path
import sys
import traceback

import adsk.core
import adsk.fusion


def run(context):
    app = adsk.core.Application.get()
    repo = str(Path(__file__).resolve().parents[2])
    sys.path.insert(0,repo)
    try:
        from SketchedGears.fusion_backend import create_gear
        from SketchedGears.rack_backend import create_rack
        from SketchedGears.belt_backend import create_belt
        from SketchedGears.internal_backend import create_internal_gear
        from SketchedGears.sketch_storage import load_object,read_inputs,edit_object
        from fusion_checks.SketchedGearsSmoke.SketchedGearsSmoke import expected_volume, VOLUME_TOLERANCE
        from fusion_checks.BeltSmoke.BeltSmoke import expected_area as belt_area
        from fusion_checks.InternalGearSmoke.InternalGearSmoke import expected_area as ring_area
        from fusion_checks.RackSmoke.RackSmoke import expected_volume as rack_volume
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        component = design.rootComponent
        results = []
        initial_round = (64,.1,.004,math.radians(20),0,.2)
        changed_round = (80,.15,.006,math.radians(25),.005,.3)
        cases = [('spur-gear',create_gear,initial_round[:5],changed_round[:5]),
                 ('rack',create_rack,(10,.1,math.radians(20),0),(15,.15,math.radians(25),.005)),
                 ('timing-belt',create_belt,(64,.2,.2,.12,math.radians(20)),(96,.15,.15,.09,math.radians(25))),
                 ('internal-gear',create_internal_gear,initial_round,changed_round)]
        for i,(kind,creator,initial,changed) in enumerate(cases):
            sketch = component.sketches.add(component.xYConstructionPlane)
            sketch.name = 'Sketch-local '+kind
            center = sketch.sketchPoints.add(adsk.core.Point3D.create(i*12,0,0))
            center.isFixed = True
            prefix = 'LocalTest'+str(i+1)
            if kind == 'rack':
                line = sketch.sketchCurves.sketchLines.addByTwoPoints(center,
                    adsk.core.Point3D.create(i*12+5,0,0))
                line.isConstruction = True
                line.isFixed = True
                back = sketch.sketchPoints.add(adsk.core.Point3D.create(i*12+1,.5,0))
                back.isFixed = True
                creator(design,sketch,line,center,back,initial,{},prefix)
            else:
                creator(design,sketch,center,initial,{},prefix)
            if sketch.isComputeDeferred:
                raise AssertionError('Creation left sketch computation deferred: '+kind)
            design.computeAll()
            if design.userParameters.count != 0:
                raise AssertionError('An experimental creator added a User Parameter.')
            metadata = load_object(sketch,prefix)
            keys = tuple(metadata['inputRecords'])
            tokens = [d.entityToken for d in sketch.sketchDimensions]
            if metadata['storage'] != 'sketch-dimensions-v1':
                raise AssertionError('Local storage metadata is missing.')
            desired_loops = 2 if kind in ('timing-belt','internal-gear') else 1
            profiles = [p for p in sketch.profiles if p.profileLoops.count == desired_loops]
            if len(profiles) != 1:
                raise AssertionError('Expected one solid profile for '+kind)
            ext_input = component.features.extrudeFeatures.createInput(
                profiles[0],adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
            extent = adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByString('10 mm'))
            ext_input.setOneSideExtent(extent,adsk.fusion.ExtentDirections.PositiveExtentDirection)
            extrude = component.features.extrudeFeatures.add(ext_input)
            for values in (initial,changed,initial):
                expressions = {key:f'{value:.17g} '+('rad' if key in ('pressure_angle','flank_angle') else '' if key == 'teeth' else 'cm')
                               for key,value in zip(keys,values)}
                marker = design.timeline.markerPosition
                edit_object(design,sketch,prefix,expressions)
                if sketch.isComputeDeferred or design.timeline.markerPosition != marker:
                    raise AssertionError('Edit did not restore compute/timeline: '+kind)
                design.computeAll()
                if extrude.healthState != adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState:
                    raise AssertionError(kind+': '+extrude.errorOrWarningMessage)
                if kind == 'spur-gear':
                    z,m,f,a,b = values
                    expected = expected_volume(int(z),m,f,1.0,math.degrees(a),b)
                elif kind == 'rack':
                    expected = rack_volume(values,.5,1.0)
                elif kind == 'timing-belt':
                    expected = belt_area(values)
                else:
                    expected = ring_area(values)
                tolerance = VOLUME_TOLERANCE if kind == 'spur-gear' else 1e-5
                if not math.isclose(extrude.bodies.item(0).volume,expected,rel_tol=tolerance,abs_tol=1e-7):
                    raise AssertionError('Unexpected volume after local edit: '+kind)
                current,_ = read_inputs(design,sketch,load_object(sketch,prefix))
                for key,value in zip(keys,values):
                    if not math.isclose(current[key],value,rel_tol=1e-8,abs_tol=1e-10):
                        raise AssertionError('Saved input did not update: '+key)
                if design.userParameters.count != 0 or len(tokens) != sketch.sketchDimensions.count:
                    raise AssertionError('Edit recreated dimensions or added User Parameters.')
            # The saved dimension tokens must still resolve to those dimensions.
            for token in tokens:
                if not design.findEntityByToken(token):
                    raise AssertionError('An original dimension was lost during editing.')
            results.append(kind+': creation, edit, Extrude volume and zero User Parameters OK')
        app.userInterface.messageBox('Sketch-local checks passed:\n'+'\n'.join(results)+
            '\n\nThe new unsaved document remains open. Edit each sketch and use Edit SketchedGears Object to test the dialog.')
    except Exception:
        app.userInterface.messageBox('Sketch-local check failed:\n'+traceback.format_exc())
    finally:
        sys.path.remove(repo)
