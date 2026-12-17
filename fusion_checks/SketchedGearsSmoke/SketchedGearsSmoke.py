"""Run from Fusion Scripts and Add-Ins; leaves a NEW unsaved test document open."""

import json
import math
from pathlib import Path
import sys
import traceback

import adsk.core
import adsk.fusion


def expected_volume(z, module, fillet, depth, degrees=20, backlash=0):
    """Volume of the ideal profile: exact arcs/line and the analytic involute.

    Fusion's fitted spline only approximates the involute between its five fit
    points, so compare with a relative tolerance (VOLUME_TOLERANCE), not 1e-5.
    """
    from SketchedGears.geometry import build_tooth, tooth_outline
    tooth = build_tooth(z, module, fillet, pressure_angle=math.radians(degrees), backlash=backlash)
    seed = tooth_outline(tooth, samples=64)
    outline = []
    for i in range(z):
        # tooth_outline runs clockwise over a tooth along +Y; the next tooth lies clockwise.
        c, s = math.cos(-i*2*math.pi/z), math.sin(-i*2*math.pi/z)
        outline.extend((x*c-y*s, x*s+y*c) for x, y in seed[:-1])
    edges = zip(outline, outline[1:]+outline[:1])
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in edges)/2)*depth


VOLUME_TOLERANCE = 2e-4


def spline_deviation(sketch, center, prefix, z, module, fillet, degrees, backlash):
    """Largest distance (cm) along the circle from the master splines to the involute."""
    from SketchedGears.geometry import build_tooth
    tooth = build_tooth(z, module, fillet, pressure_angle=math.radians(degrees), backlash=backlash)
    rb, theta0 = (tooth.values[tooth.name(k)] for k in ("rb", "theta0"))
    metadata = json.loads(sketch.attributes.itemByName("SketchedGears", prefix).value)
    worst = 0.0
    for token, side in zip(metadata["splineTokens"], (-1, 1)):
        spline = sketch.parentComponent.parentDesign.findEntityByToken(token)[0]
        evaluator = spline.geometry.evaluator
        ok, start, end = evaluator.getParameterExtents()
        for i in range(1, 50):
            ok, p = evaluator.getPointAtParameter(start+(end-start)*i/50)
            x, y = side*(p.x-center.geometry.x), p.y-center.geometry.y
            r = math.hypot(x, y)
            pressure = math.acos(min(1.0, rb/r))
            expected = theta0-math.tan(pressure)+pressure
            worst = max(worst, abs(math.atan2(x, y)-expected)*r)
    return worst


def check_master(sketch, prefix, z):
    """Diagnostics for the first native runs: reported, not asserted.

    Expected per tooth: 2 splines, 2 profile lines, 5 arcs; all 9 master curves
    fully constrained. Tangent handles and the centreline are construction lines.
    """
    curves = sketch.sketchCurves
    lines = [l for l in curves.sketchLines if not l.isConstruction]
    arcs = [a for a in curves.sketchArcs if not a.isConstruction]
    metadata = json.loads(sketch.attributes.itemByName("SketchedGears", prefix).value)
    design = sketch.parentComponent.parentDesign
    master = [design.findEntityByToken(token)[0] for token in metadata["masterTokens"]]
    loose = sum(not curve.isFullyConstrained for curve in master)
    return (f"z={z}: splines {curves.sketchFittedSplines.count} (expect {2*z}), lines {len(lines)} "
            f"(expect {2*z}), arcs {len(arcs)} (expect {5*z}); master curves not fully "
            f"constrained: {loose} of {len(master)}; tip handle {metadata['tipHandle']}")


def run(context):
    app = adsk.core.Application.get()
    repo = str(Path(__file__).resolve().parents[2])
    sys.path.insert(0, repo)
    results = []
    try:
        from SketchedGears.fusion_backend import create_gear
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        component = design.rootComponent
        sketch = component.sketches.add(component.xYConstructionPlane)
        sketch.name = "SketchedGears integration check"
        # The sketch origin (fixed reference point) over-constrained 0.16.0; the
        # mate gear below uses a free point.
        center = sketch.originPoint
        prefix = create_gear(design, sketch, center, (24, .1, .004, math.radians(20), 0),
                             {"teeth": "24", "module": "1 mm", "fillet": "0.04 mm",
                              "pressure_angle": "20 deg", "backlash": "0 mm"}, name="RockerGear",local_inputs=False)
        if prefix != "RockerGear":
            raise AssertionError("The user-specified gear name was not preserved.")
        user_parameters = [p for p in design.userParameters if p.name.startswith(prefix+"_")]
        if len(user_parameters) != 5:
            raise AssertionError(f"Expected exactly five User Parameters, got {len(user_parameters)}.")
        if design.userParameters.itemByName(prefix+"_pitch"):
            raise AssertionError("Pitch Diameter must not be an input User Parameter.")
        design.computeAll()
        if sketch.profiles.count != 1:
            raise AssertionError(f"Expected one closed profile, got {sketch.profiles.count}.")
        results.append(check_master(sketch, prefix, 24))
        ext_input = component.features.extrudeFeatures.createInput(
            sketch.profiles.item(0), adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        extent = adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByString("10 mm"))
        ext_input.setOneSideExtent(extent, adsk.fusion.ExtentDirections.PositiveExtentDirection)
        extrude = component.features.extrudeFeatures.add(ext_input)
        # 36 -> 44 with a 0.3 mm fillet crosses rS = rb -> rS > rb (line becomes the
        # involute tangent instead of radial).
        cases = [(z,m,f,20,0) for z,m,f in ((24,.1,.004),(8,.1,.004),(10,.1,.004),(15,.1,.004),
                                          (28,.1,.004),(36,.1,.03),(40,.1,.03),(44,.1,.03),
                                          (42,.1,.004),(64,.1,.004),(128,.1,.004),
                                          (24,.2,.006),(24,.1,.004))]
        cases += [(10,.1,.004,14.5,.01),(10,.1,.004,25,.02),(24,.1,.004,30,.01),(24,.1,.004,20,0)]
        for z, module, fillet, degrees, backlash in cases:
            parameters = [design.userParameters.itemByName(prefix+"_"+key)
                          for key in ("teeth", "module", "fillet", "pressure_angle", "backlash")]
            expressions = [str(z), f"{module} cm", f"{fillet} cm", f"{degrees} deg", f"{backlash} cm"]
            if not design.modifyParameters(parameters, [adsk.core.ValueInput.createByString(e) for e in expressions]):
                raise AssertionError("Fusion rejected a parameter update.")
            design.computeAll()
            if extrude.healthState != adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState:
                raise AssertionError(f"Extrude failed at z={z}: {extrude.errorOrWarningMessage}")
            if extrude.bodies.count != 1:
                raise AssertionError("Extrude must still produce one body.")
            actual = extrude.bodies.item(0).volume
            expected = expected_volume(z, module, fillet, 1.0, degrees, backlash)
            if not math.isclose(actual, expected, rel_tol=VOLUME_TOLERANCE):
                raise AssertionError(f"Wrong volume at z={z}: got {actual}, expected {expected} cm³.")
            deviation = spline_deviation(sketch, center, prefix, z, module, fillet, degrees, backlash)
            if deviation > .05*module:
                raise AssertionError(f"Spline leaves the involute by {deviation*1e4:.1f} µm at z={z}.")
            if z in (8, 44, 128):
                results.append(check_master(sketch, prefix, z))
            results.append(f"z={z}, m={module*10:g} mm, PA={degrees:g}°, b={backlash*10:g} mm: "
                           f"volume {actual/expected-1:+.1e}, spline vs involute {deviation*1e4:.1f} µm")

        shared = design.userParameters.add("SharedModule",adsk.core.ValueInput.createByString("1 mm"),"mm","Shared module integration check")
        design.userParameters.itemByName(prefix+"_module").expression = "SharedModule"
        mate = component.sketches.add(component.xYConstructionPlane)
        mate.name = "SketchedGears shared module check"
        mate_center = mate.sketchPoints.add(adsk.core.Point3D.create(6,2,0))
        create_gear(design,mate,mate_center,(15,.1,.004,math.radians(20),0),
                    {"teeth":"15","module":"SharedModule","fillet":"0.04 mm",
                     "pressure_angle":"20 deg","backlash":"0 mm"},name="MateGear",local_inputs=False)
        design.computeAll()
        if mate.profiles.count != 1:
            raise AssertionError("The second gear must have one closed profile.")
        mate_input = component.features.extrudeFeatures.createInput(
            mate.profiles.item(0),adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        mate_extent = adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByString("10 mm"))
        mate_input.setOneSideExtent(mate_extent,adsk.fusion.ExtentDirections.PositiveExtentDirection)
        mate_extrude = component.features.extrudeFeatures.add(mate_input)
        for module in (.1,.15):
            shared.expression = f"{module} cm"
            design.computeAll()
            for z,gear_sketch,feature in ((24,sketch,extrude),(15,mate,mate_extrude)):
                if feature.healthState != adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState:
                    raise AssertionError("A shared-module Extrude failed: "+feature.errorOrWarningMessage)
                actual_pitch = 2*gear_sketch.sketchCurves.sketchCircles.item(0).geometry.radius
                if not math.isclose(actual_pitch,z*module,rel_tol=1e-8):
                    raise AssertionError("Pitch circle did not follow the shared module.")
                expected = expected_volume(z,module,.004,1.0)
                if not math.isclose(feature.bodies.item(0).volume,expected,rel_tol=VOLUME_TOLERANCE):
                    raise AssertionError("A shared-module gear did not update to the expected volume.")
            results.append(f"Two gears, shared module {module*10:g} mm: OK")
        app.userInterface.messageBox("SketchedGears integration checks passed:\n"+"\n".join(results)
                                    +"\n\nThe new unsaved document remains open for inspection.")
    except Exception:
        app.userInterface.messageBox("SketchedGears integration check failed:\n"+traceback.format_exc()
                                    +"\n\nPassed before the failure:\n"+"\n".join(results))
    finally:
        sys.path.remove(repo)
