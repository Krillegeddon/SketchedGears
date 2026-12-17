"""Fusion-only regression for projected pulley centres and incremental updates.

Creates two NEW unsaved documents, never opens or changes an existing document.
Records geometry BEFORE the automatic recovery guard, then verifies that
the production guard repairs any discrepancy. Unconditional Compute All is
only a final diagnostic after recording a guard failure.
"""
import json
import math
from pathlib import Path
import sys
import tempfile
import time
import traceback

import adsk.core
import adsk.fusion


def run(context):
    app = adsk.core.Application.get()
    repo = str(Path(__file__).resolve().parents[2])
    sys.path.insert(0, repo)
    report = {'cases': [], 'completed': False,
              'note': 'Checks API-driven parameter changes; interactive desktop flow still needs testing.'}
    target = Path(tempfile.gettempdir()) / 'SketchedGears-projected-centres.json'
    try:
        from SketchedGears.timing_backend import create_timing_wheel
        from SketchedGears.distance_backend import create_distance_line
        from SketchedGears.pulley_geometry import build_pulley
        from SketchedGears.identity import ATTRIBUTE_GROUP
        module = .5 / math.pi  # 5 mm pitch, expressed in internal cm.
        orientation = adsk.fusion.DimensionOrientations.AlignedDimensionOrientation

        from SketchedGears.recompute_guard import Controller
        for distance_first in (True, False):
            app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
            design = adsk.fusion.Design.cast(app.activeProduct)
            design.designType = adsk.fusion.DesignTypes.ParametricDesignType
            root = design.rootComponent
            belt_teeth = design.userParameters.add('TestBeltTeeth',
                adsk.core.ValueInput.createByReal(64), '', 'Projected-centre regression')
            layout = root.sketches.add(root.xYConstructionPlane)
            layout.name = 'Layout - ' + ('distance first' if distance_first else 'distance last')
            line = layout.sketchCurves.sketchLines.addByTwoPoints(
                adsk.core.Point3D.create(-6, 0, 0), adsk.core.Point3D.create(6, 0, 0))
            line.isConstruction = True
            layout.geometricConstraints.addHorizontal(line)
            layout.geometricConstraints.addMidPoint(layout.originPoint, line)
            initial_length = layout.sketchDimensions.addDistanceDimension(
                line.startSketchPoint, line.endSketchPoint, orientation,
                adsk.core.Point3D.create(0, 1, 0))
            initial_length.parameter.expression = '120 mm'
            holes = [layout.sketchCurves.sketchCircles.addByCenterRadius(point, .4)
                     for point in (line.startSketchPoint, line.endSketchPoint)]

            def apply_distance():
                create_distance_line(design, layout, line, (module, 64, 12, 24),
                    {'module': '5 mm / PI', 'belt_teeth': 'TestBeltTeeth',
                     'wheel_one_teeth': '12', 'wheel_two_teeth': '24'})

            if distance_first:
                apply_distance()
            occurrence = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
            component = occurrence.component
            component.name = 'Projected pulleys'
            wheels = []
            for index, (hole, teeth) in enumerate(zip(holes, (12, 24))):
                sketch = component.sketches.add(component.xYConstructionPlane)
                sketch.name = 'Small pulley' if index == 0 else 'Large pulley'
                projected = sketch.project(hole)
                circle = next((adsk.fusion.SketchCircle.cast(entity) for entity in projected
                               if adsk.fusion.SketchCircle.cast(entity)), None)
                if circle is None:
                    raise AssertionError('Expected a projected hole circle.')
                center = circle.centerSketchPoint
                prefix = 'ProjectedWheel' + str(index + 1)
                create_timing_wheel(design, sketch, center, (teeth, .01, module, .2, .12), {}, prefix)
                masters = [curve for curve in sketch.sketchCurves
                           if curve.attributes.itemByName(ATTRIBUTE_GROUP, prefix)
                           and curve.attributes.itemByName(ATTRIBUTE_GROUP, prefix).value.endswith('-master-tooth')]
                if len(masters) != 1:
                    raise AssertionError('Expected one tagged master tooth.')
                # The master is the left groove floor arc, between B and G.
                shape = build_pulley(teeth, .01, module, .2, .12)
                expected = [shape.position('B', -1), shape.position('G', -1)]
                wheels.append((sketch, center, masters[0], expected))
                profiles = [p for p in sketch.profiles if p.profileLoops.count == 2]
                if len(profiles) != 1:
                    raise AssertionError('Expected one pulley profile with a projected shaft hole.')
                inp = component.features.extrudeFeatures.createInput(profiles[0],
                    adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
                extent = adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByString('3 mm'))
                inp.setOneSideExtent(extent, adsk.fusion.ExtentDirections.PositiveExtentDirection)
                component.features.extrudeFeatures.add(inp)

            case = {'distance_first': distance_first, 'snapshots': [], 'recoveries': []}
            recovery = Controller(app, adsk.fusion)
            report['cases'].append(case)

            def snapshot(label):
                adsk.doEvents()
                rows = []
                for sketch, center, master, expected in wheels:
                    anchor = center.geometry
                    ends = [(p.geometry.x-anchor.x, p.geometry.y-anchor.y)
                            for p in (master.startSketchPoint, master.endSketchPoint)]
                    errors = min(([math.dist(e, xy)*10 for e, xy in zip(order, expected)]
                                  for order in (ends, ends[::-1])), key=max)
                    rows.append({'sketch': sketch.name, 'anchor_cm': [anchor.x, anchor.y],
                                 'master_offset_error_mm': max(errors),
                                 'passed': max(errors) < 1e-5,
                                 'deferred': sketch.isComputeDeferred,
                                 'health': str(sketch.healthState),
                                 'message': sketch.errorOrWarningMessage})
                result = {'stage': label, 'wheels': rows, 'passed': all(r['passed'] for r in rows)}
                case['snapshots'].append(result)
                return result['passed']

            def verify(label):
                snapshot(label + ' - incremental')
                status = recovery.check_design(design)
                case['recoveries'].append({'stage': label, 'status': status})
                passed = snapshot(label + ' - guarded')
                if not passed:
                    design.computeAll()
                    snapshot(label + ' - diagnostic Compute All')
                return passed

            verify('after creation')
            if not distance_first:
                apply_distance()
                verify('distance applied after pulleys')
            for count in (100, 64, 80):
                started = time.perf_counter()
                belt_teeth.expression = str(count)
                verify(f'belt teeth {count}')
                case['snapshots'][-1]['elapsed_seconds'] = time.perf_counter()-started
        report['completed'] = True
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        sys.path.remove(repo)
        target.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    bad = [s for c in report['cases'] for s in c['snapshots'] if s['stage'].endswith(' - guarded') and not s['passed']]
    status = 'FAILED' if bad or not report['completed'] else 'PASSED'
    app.userInterface.messageBox(f'Projected-centre regression: {status}\n'
        f'{len(bad)} failures after automatic recovery.\nReport: {target}\n'
        'New unsaved test documents remain open; existing documents were not modified.'
        + ('\n\n'+report['error'] if 'error' in report else ''))
