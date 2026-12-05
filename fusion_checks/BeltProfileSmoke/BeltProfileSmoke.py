"""Fusion-only 60 -> 100 -> 60 belt test with the SAME user-created Extrude.

Creates one new unsaved document. Retains the same Extrude and sketch curves.
Records incremental and Compute All results before invoking the production
profile-recovery guard; then verifies the repaired ring with the same feature.
"""
import json
import math
from pathlib import Path
import sys
import tempfile
import traceback

import adsk.core
import adsk.fusion


def run(context):
    app = adsk.core.Application.get()
    repo = str(Path(__file__).resolve().parents[2])
    target = Path(tempfile.gettempdir()) / 'SketchedGears-belt-profile.json'
    report = {'snapshots': [], 'completed': False}
    sys.path.insert(0, repo)
    try:
        from SketchedGears.belt_backend import create_belt
        from SketchedGears.belt_geometry import build_belt_from_inputs
        from SketchedGears.identity import ATTRIBUTE_GROUP
        from SketchedGears.recompute_guard import Controller
        from SketchedGears.belt_profiles import BINDING_GROUP, BINDING_KEY
        from fusion_checks.BeltSmoke.BeltSmoke import expected_area
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        component = design.rootComponent
        teeth = design.userParameters.add('ProfileTestBeltTeeth',
            adsk.core.ValueInput.createByReal(60), '', 'Native profile tracking test')
        sketch = component.sketches.add(component.xYConstructionPlane)
        sketch.name = '60-100 belt profile tracking'
        center = sketch.sketchPoints.add(adsk.core.Point3D.create(0, 0, 0))
        center.isFixed = True
        module, thickness, height = .5/math.pi, .2, .12
        prefix = create_belt(design, sketch, center, (60, module, thickness, height),
            {'teeth': 'ProfileTestBeltTeeth'}, 'ProfileTestBelt')
        design.computeAll()  # Establish the initial ring before selecting it.
        rings = [p for p in sketch.profiles if p.profileLoops.count == 2]
        if len(rings) != 1:
            raise AssertionError('Expected exactly one initial belt ring.')
        inp = component.features.extrudeFeatures.createInput(rings[0],
            adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        extent = adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByString('10 mm'))
        inp.setOneSideExtent(extent, adsk.fusion.ExtentDirections.PositiveExtentDirection)
        extrude = component.features.extrudeFeatures.add(inp)
        recovery = Controller(app, adsk.fusion, adsk.core)
        recovery.check_design(design)
        if extrude.attributes.itemByName(BINDING_GROUP, BINDING_KEY) is None:
            raise AssertionError('The original belt ring selection was not captured.')
        extrude_token = extrude.entityToken
        masters = [curve for curve in sketch.sketchCurves.sketchLines
                   if curve.attributes.itemByName(ATTRIBUTE_GROUP, prefix)
                   and curve.attributes.itemByName(ATTRIBUTE_GROUP, prefix).value.endswith('-master-tooth')]
        if len(masters) != 1:
            raise AssertionError('Missing tagged master contour.')
        master_token = masters[0].entityToken

        def snapshot(count, stage):
            adsk.doEvents()
            values = (count, module, thickness, height)
            shape = build_belt_from_inputs(values)
            row = {'teeth': count, 'stage': stage, 'expected_volume_cm3': expected_area(values),
                   'expected_outer_disk_volume_cm3': math.pi*shape.values[shape.name('outer_radius')]**2}
            # Same original entities must still resolve. Tokens are resolved
            # before comparing identity, never compared as token strings.
            row['same_extrude'] = any(e == extrude for e in design.findEntityByToken(extrude_token) or ())
            row['same_master'] = any(e == masters[0] for e in design.findEntityByToken(master_token) or ())
            try:
                row['sketch_profiles'] = [{'loops': p.profileLoops.count,
                    'area_cm2': p.areaProperties().area} for p in sketch.profiles]
                selected = extrude.profile
                profile = adsk.fusion.Profile.cast(selected)
                if profile is not None:
                    chosen = [profile]
                else:
                    collection = adsk.core.ObjectCollection.cast(selected)
                    chosen = [adsk.fusion.Profile.cast(e) for e in collection] if collection else []
                row['selected_profile_loops'] = [p.profileLoops.count if p else None for p in chosen]
                row['health'] = str(extrude.healthState)
                row['message'] = extrude.errorOrWarningMessage
                row['body_count'] = extrude.bodies.count
                row['volume_cm3'] = sum(b.volume for b in extrude.bodies)
                row['volume_matches_ring'] = row['body_count'] == 1 and math.isclose(
                    row['volume_cm3'], row['expected_volume_cm3'], rel_tol=1e-5, abs_tol=1e-7)
                row['passed'] = (row['volume_matches_ring'] and row['same_extrude'] and row['same_master']
                    and extrude.healthState == adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState)
                ring_exists = any(p['loops'] == 2 and math.isclose(p['area_cm2'],
                    row['expected_volume_cm3'], rel_tol=1e-5, abs_tol=1e-7) for p in row['sketch_profiles'])
                if row['passed']:
                    row['diagnosis'] = 'correct ring and original feature'
                elif not ring_exists:
                    row['diagnosis'] = 'expected ring profile missing or not updated in sketch'
                elif row['selected_profile_loops'] != [2]:
                    row['diagnosis'] = 'ring exists, but Extrude selection lost or changed its inner boundary'
                else:
                    row['diagnosis'] = 'ring exists and is selected; inspect downstream feature solve'
            except Exception:
                row['passed'] = False
                row['error'] = traceback.format_exc()
            report['snapshots'].append(row)

        snapshot(60, 'initial')
        for count in (100, 60):
            # Exactly the user's path: no edit_object or add-in rebuild call.
            teeth.expression = str(count)
            snapshot(count, 'incremental - before Compute All')
            design.computeAll()
            snapshot(count, 'after Compute All - same Extrude selection')
            status = recovery.check_design(design)
            snapshot(count, 'after automatic profile recovery')
            report['snapshots'][-1]['recovery_status'] = status
        report['completed'] = True
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        sys.path.remove(repo)
        target.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    failures = [r for r in report['snapshots'] if r['stage'] in ('initial', 'after automatic profile recovery') and not r['passed']]
    result = 'PASSED' if report['completed'] and not failures else 'FAILED'
    app.userInterface.messageBox(f'Belt profile regression: {result}\nReport: {target}\n'
        'Same Extrude retained throughout. New unsaved test document remains open.'
        + ('\n\n'+report['error'] if 'error' in report else ''))
