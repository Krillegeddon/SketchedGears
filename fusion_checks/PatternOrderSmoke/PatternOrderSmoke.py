"""Compare pattern update strategies in NEW unsaved Fusion documents only.

No production recovery or profile reassignment is used. Each case keeps its
original master, pattern and Extrude. Requires the complete repository layout,
or a running SketchedGears add-in from which helper modules can be imported.
"""
import importlib
import json
import math
from pathlib import Path
import sys
import tempfile
import time
import traceback

import adsk.core
import adsk.fusion


def helpers():
    packages = {name.rsplit('.', 1)[0] for name in sys.modules
                if name.endswith('.belt_geometry')}
    if len(packages) == 1:
        package = packages.pop()
        return tuple(importlib.import_module(package+'.'+name) for name in
                     ('belt_geometry', 'fusion_backend', 'sketch_compute'))
    repo = str(Path(__file__).resolve().parents[2])
    sys.path.insert(0, repo)
    try:
        return tuple(importlib.import_module('SketchedGears.'+name) for name in
                     ('belt_geometry', 'fusion_backend', 'sketch_compute'))
    finally:
        sys.path.remove(repo)


def master(sketch, center, shape, compiler):
    # Deliberately mirror the former ring_backend's native coordinate graph, including
    # bound dimensions, without attaching metadata that enables recovery.
    points = {}
    origin = center.geometry
    order = {p.name: i for i, p in enumerate(shape.parameters)}
    for pair in sorted(set(shape.helper_points+shape.points), key=lambda p: order[p[0]]):
        xy = shape.xy(pair)
        position = adsk.core.Point3D.create(origin.x+abs(xy[0]), origin.y+abs(xy[1]), 0)
        point = sketch.sketchPoints.add(position)
        for key, value, orientation in zip(pair, xy, (
                adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation,
                adsk.fusion.DimensionOrientations.VerticalDimensionOrientation)):
            dimension = sketch.sketchDimensions.addDistanceDimension(center, point, orientation, position)
            if dimension is None or dimension.parameter is None:
                raise RuntimeError('Could not create master coordinate dimension.')
            dimension.parameter.expression = f'abs({compiler.expression(key)})'
            compiler.bind(key, f'({1 if value > 0 else -1}*{dimension.parameter.name})')
        points[pair] = point
    vertices = [points[p] for p in shape.points]
    return [sketch.sketchCurves.sketchLines.addByTwoPoints(a, b)
            for a, b in zip(vertices, vertices[1:])], vertices


def expected_area(shape, count):
    seed = [shape.xy(p) for p in shape.points]
    inner = count*abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(seed, seed[1:])))/2
    return math.pi*shape.values[shape.name('outer_radius')]**2-inner


def endpoint_topology(sketch, tolerance=1e-6):
    # Merge geometrically coincident endpoints across distinct pattern entities.
    # Look in neighbouring bins so rounding boundaries cannot invent a gap.
    bins, nodes, degrees = {}, [], []
    for line in sketch.sketchCurves.sketchLines:
        if line.isConstruction:
            continue
        for point in (line.startSketchPoint.geometry, line.endSketchPoint.geometry):
            key = (math.floor(point.x/tolerance), math.floor(point.y/tolerance))
            match = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for i in bins.get((key[0]+dx, key[1]+dy), ()):
                        if math.hypot(nodes[i][0]-point.x, nodes[i][1]-point.y) <= tolerance:
                            match = i
                            break
                    if match is not None:
                        break
                if match is not None:
                    break
            if match is None:
                match = len(nodes)
                nodes.append((point.x, point.y))
                degrees.append(0)
                bins.setdefault(key, []).append(match)
            degrees[match] += 1
    return {'vertices': len(nodes), 'non_degree_two': sum(d != 2 for d in degrees)}


def run(context):
    app = adsk.core.Application.get()
    target = Path(tempfile.gettempdir())/'SketchedGears-pattern-order.json'
    report = {'cases': [], 'completed': False,
              'note': 'API-driven experiment; no evidence of interactive update order is assumed.'}
    try:
        geometry, backend, compute = helpers()
        module, backing, tooth_height, extrusion_height = .5/math.pi, .2, .12, .4
        for mode in ('direct', 'coordinate-dependent', 'separate-sketch', 'staged'):
            row = {'mode': mode, 'snapshots': []}
            report['cases'].append(row)
            try:
                app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
                design = adsk.fusion.Design.cast(app.activeProduct)
                design.designType = adsk.fusion.DesignTypes.ParametricDesignType
                component = design.rootComponent
                teeth = design.userParameters.add('OrderTestTeeth',
                    adsk.core.ValueInput.createByReal(55), '', 'Pattern-order investigation')
                source = component.sketches.add(component.xYConstructionPlane)
                source.name = 'Master - '+mode
                center = source.originPoint
                shape = geometry.build_belt(55, module, backing, tooth_height, 'OrderBelt')
                with compute.deferred_sketch_compute(design, source):
                    compiler, _ = backend.prepare_inputs(design, source, center, shape,
                        {'teeth': 'OrderTestTeeth'}, geometry.BELT_INPUT_KEYS, True)
                    seed, vertices = master(source, center, shape, compiler)
                    circle = source.sketchCurves.sketchCircles.addByCenterRadius(
                        center, shape.values[shape.name('outer_radius')])
                    dim = source.sketchDimensions.addDiameterDimension(circle,
                        adsk.core.Point3D.create(0, shape.values[shape.name('outer_radius')], 0))
                    dim.parameter.expression = '2*('+compiler.expression(shape.name('outer_radius'))+')'
                output = source
                pattern_seed, pattern_center = seed, center
                if mode == 'separate-sketch':
                    output = component.sketches.add(component.xYConstructionPlane)
                    output.name = 'Pattern from linked master'
                    projected = output.project2(seed+[circle], True)
                    pattern_seed = [e for e in projected if adsk.fusion.SketchLine.cast(e)]
                    if len(pattern_seed) != len(seed):
                        raise AssertionError('Linked projection did not retain all 20 master segments.')
                    pattern_center = output.originPoint
                    source.isLightBulbOn = False
                    if source.timelineObject.index >= output.timelineObject.index:
                        raise AssertionError('Master must precede pattern in the timeline.')
                quantity = compiler.expression(shape.name('teeth'))
                if mode == 'coordinate-dependent':
                    first, last = shape.points[0], shape.points[-1]
                    angles = [f'atan(({compiler.expression(p[1])})/({compiler.expression(p[0])}))'
                              for p in (first, last)]
                    quantity = f'round((2*PI*(1 rad))/(({angles[1]})-({angles[0]})))'
                elif mode == 'staged':
                    quantity = '55'
                row['quantity_expression'] = quantity
                with compute.deferred_sketch_compute(design, output):
                    inp = output.geometricConstraints.createCircularPatternInput(pattern_seed, pattern_center)
                    inp.quantity = adsk.core.ValueInput.createByString(quantity)
                    inp.totalAngle = adsk.core.ValueInput.createByString('360 deg')
                    pattern = output.geometricConstraints.addCircularPattern(inp)
                    if pattern is None:
                        raise RuntimeError('Fusion rejected the pattern seed/quantity.')
                # No computeAll here: a baseline creation failure is evidence too.
                rings = [p for p in output.profiles if p.profileLoops.count == 2]
                if len(rings) != 1:
                    raise AssertionError('Expected exactly one initial ring before extrusion.')
                ext = component.features.extrudeFeatures.createInput(rings[0],
                    adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
                extent = adsk.fusion.DistanceExtentDefinition.create(
                    adsk.core.ValueInput.createByReal(extrusion_height))
                ext.setOneSideExtent(extent, adsk.fusion.ExtentDirections.PositiveExtentDirection)
                feature = component.features.extrudeFeatures.add(ext)
                feature_token, master_token = feature.entityToken, seed[0].entityToken

                def snapshot(count, stage):
                    entry = {'teeth': count, 'stage': stage}
                    row['snapshots'].append(entry)
                    try:
                        expected = geometry.build_belt(count, module, backing, tooth_height)
                        entry['master_error_cm'] = max(math.hypot(
                            point.geometry.x-center.geometry.x-abs(expected.xy(pair)[0]),
                            point.geometry.y-center.geometry.y-abs(expected.xy(pair)[1]))
                            for point, pair in zip(vertices, expected.points))
                        entry['pattern_quantity'] = pattern.quantity.value
                        entry['topology'] = endpoint_topology(output)
                        entry['profiles'] = [{'loops': p.profileLoops.count,
                            'area_cm2': p.areaProperties().area} for p in output.profiles]
                        selected = adsk.fusion.Profile.cast(feature.profile)
                        collection = adsk.core.ObjectCollection.cast(feature.profile)
                        if selected is None and collection is not None and collection.count == 1:
                            selected = adsk.fusion.Profile.cast(collection.item(0))
                        entry['selected_loops'] = selected.profileLoops.count if selected else None
                        entry['volume_cm3'] = sum(b.volume for b in feature.bodies)
                        entry['expected_volume_cm3'] = expected_area(expected, count)*extrusion_height
                        entry['same_extrude'] = any(e == feature for e in design.findEntityByToken(feature_token) or ())
                        entry['same_master'] = any(e == seed[0] for e in design.findEntityByToken(master_token) or ())
                        entry['health'] = str(feature.healthState)
                        entry['message'] = feature.errorOrWarningMessage
                        entry['passed'] = (entry['master_error_cm'] < 1e-6
                            and entry['pattern_quantity'] == count
                            and entry['topology']['non_degree_two'] == 0
                            and entry['topology']['vertices'] == count*len(seed)
                            and entry['selected_loops'] == 2 and entry['same_extrude']
                            and entry['same_master'] and feature.bodies.count == 1
                            and feature.healthState == adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState
                            and math.isclose(entry['volume_cm3'], entry['expected_volume_cm3'], rel_tol=1e-5, abs_tol=1e-7))
                    except Exception:
                        entry.update(passed=False, error=traceback.format_exc())
                snapshot(55, 'initial')
                for count in (56, 100, 54, 55):
                    started = time.perf_counter()
                    if mode == 'staged':
                        marker = design.timeline.markerPosition
                        try:
                            design.timeline.markerPosition = output.timelineObject.index+1
                            teeth.expression = str(count)
                            # Read/check the master before allowing pattern count to change.
                            expected = geometry.build_belt(count, module, backing, tooth_height)
                            error = max(math.hypot(p.geometry.x-abs(expected.xy(pair)[0]),
                                p.geometry.y-abs(expected.xy(pair)[1])) for p, pair in zip(vertices, expected.points))
                            row.setdefault('staged_master_checks', []).append({'teeth': count, 'error_cm': error})
                            if error > 1e-6:
                                raise AssertionError('Master was not updated before the pattern change.')
                            pattern.quantity.expression = str(count)
                        finally:
                            design.timeline.markerPosition = marker
                    else:
                        teeth.expression = str(count)
                    elapsed = time.perf_counter()-started
                    snapshot(count, 'incremental')
                    row['snapshots'][-1]['update_seconds'] = elapsed
                    # Record the failure first; this is a separate diagnostic stage.
                    design.computeAll()
                    snapshot(count, 'Compute All')
            except Exception:
                row['error'] = traceback.format_exc()
            target.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
        report['completed'] = True
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        target.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    lines = []
    for case in report['cases']:
        stages = [s for s in case['snapshots'] if s['stage'] in ('initial', 'incremental')]
        state = 'ERROR' if 'error' in case else 'PASS' if stages and all(s['passed'] for s in stages) else 'FAIL'
        lines.append(case['mode']+': '+state)
    app.log('SketchedGears pattern order: '+json.dumps(report))
    app.userInterface.messageBox('\n'.join(lines)+f'\n\nReport: {target}\n'
        'New unsaved test documents remain open. Existing designs were not modified.'
        + ('\n'+report['error'] if 'error' in report else ''))
