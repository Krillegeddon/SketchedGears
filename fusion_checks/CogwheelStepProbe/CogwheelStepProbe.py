"""Fusion-only diagnostic: why does a cogwheel fail to close at "tip arc to left Q"?

Creates a NEW unsaved document. For a failing value set (the dialog defaults) and
one that works (12 teeth, module 2 mm), each in a fresh sketch on a free point,
WITHOUT deferred sketch compute:

1. builds the complete cogwheel and records any error;
2. builds again and stops just before "tip arc to left Q", then records where
   Fusion has actually put the points that the closing arc depends on (Q, Q',
   the tip arc, both tangent handles at Q and at S) against the computed
   positions, and which of them Fusion already reports as fully constrained.

Shows a summary, logs the report to Text Commands and writes
SketchedGears-cogwheel-probe.json to the operating system temp folder.
"""
import json
import math
from pathlib import Path
import sys
import tempfile
import traceback

import adsk.core
import adsk.fusion

CASES = {"defaults 24T m1": (24, .1, .015, math.radians(20), 0),
         "works 12T m2": (12, .2, .015, math.radians(20), 0)}
STOP_BEFORE = "tip arc to left Q"


def mm(point, origin):
    g = point.geometry
    return [round((g.x-origin.x)*10, 5), round((g.y-origin.y)*10, 5)]


def describe(point, origin, expected=None):
    row = {"at_mm": mm(point, origin), "fully_constrained": getattr(point, "isFullyConstrained", None)}
    if expected is not None:
        row["expected_mm"] = [round(v*10, 5) for v in expected]
        row["error_mm"] = round(math.hypot(row["at_mm"][0]-row["expected_mm"][0],
                                           row["at_mm"][1]-row["expected_mm"][1]), 6)
    return row


def sketch_state(sketch):
    return {"health": str(getattr(sketch, "healthState", None)),
            "message": getattr(sketch, "errorOrWarningMessage", "") or "",
            "fully_constrained": getattr(sketch, "isFullyConstrained", None)}


def build(design, component, values, limit):
    from SketchedGears.fusion_backend import create_gear, StepProbe, ProbeStop
    sketch = component.sketches.add(component.xYConstructionPlane)
    center = sketch.sketchPoints.add(adsk.core.Point3D.create(3, 2, 0))
    probe = StepProbe(limit)
    result = {}
    try:
        create_gear.__wrapped__(design, sketch, center, values, {}, None, probe=probe)
        result["completed"] = True
    except ProbeStop as stop:
        result["stopped_before"] = str(stop)
    except Exception as error:
        result["error"] = str(error)
    result["steps"] = len(probe.trace)
    result["last_step"] = probe.trace[-1] if probe.trace else None
    return sketch, center, probe, result


def inspect(builder, center):
    """Where are the entities the closing arc depends on?"""
    from SketchedGears.fusion_backend import LEFT, RIGHT
    tooth, origin = builder.tooth, center.geometry
    rows = {}
    for side, name in ((LEFT, "left"), (RIGHT, "right")):
        flank = builder.flanks.get(side)
        if not flank:
            continue
        spline = flank["spline"]
        rows[name+" Q (spline end)"] = describe(spline.endSketchPoint, origin, tooth.position("Q", side))
        rows[name+" S (spline start)"] = describe(spline.startSketchPoint, origin, tooth.position("S", side))
        for key, (mode, end) in flank["handles"].items():
            rows[f"{name} handle at {key} ({mode}), dimensioned end"] = describe(end, origin)
        fit = spline.fitPoints
        rows[name+" spline"] = {"fit_points": fit.count,
                                "fully_constrained": getattr(spline, "isFullyConstrained", None)}
    tip = getattr(builder, "tip", None)
    if tip:
        rows["tip arc"] = {"start": describe(tip.startSketchPoint, origin),
                           "end": describe(tip.endSketchPoint, origin),
                           "centre": describe(tip.centerSketchPoint, origin),
                           "radius_mm": round(tip.radius*10, 5),
                           "expected_radius_mm": round(tooth.values[tooth.name("ra")]*10, 5)}
    handles = []
    for line in builder.sketch.sketchCurves.sketchLines:
        if line.isConstruction and line != getattr(builder, "centreline", None):
            handles.append({"start": mm(line.startSketchPoint, origin), "end": mm(line.endSketchPoint, origin),
                            "length_mm": round(line.length*10, 5),
                            "fully_constrained": getattr(line, "isFullyConstrained", None)})
    rows["construction lines (handles)"] = handles
    rows["expected handle length_mm"] = round(tooth.values[tooth.name("handle_length")]*10, 5)
    return rows


def run(context):
    app = adsk.core.Application.get()
    repo = str(Path(__file__).resolve().parents[2])
    sys.path.insert(0, repo)
    report, summary = {}, []
    try:
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        component = design.rootComponent
        for label, values in CASES.items():
            case = report[label] = {"values": values}
            sketch, center, probe, full = build(design, component, values, None)
            full["sketch"] = sketch_state(sketch)
            case["full build"] = full
            trace = probe.trace
            summary.append(f"{label}: " + ("completed" if full.get("completed") else
                                           f"FAILED at '{full['last_step']}': {full.get('error')}"))
            if STOP_BEFORE in trace:
                limit = trace.index(STOP_BEFORE)
                sketch, center, probe, partial = build(design, component, values, limit)
                partial["sketch"] = sketch_state(sketch)
                partial["entities"] = inspect(probe.builder, center) if probe.builder else None
                case["stopped before closing"] = partial
                right_q = (partial["entities"] or {}).get("right Q (spline end)", {})
                summary.append(f"   before closing: right Q' fully constrained = {right_q.get('fully_constrained')}, "
                               f"off by {right_q.get('error_mm')} mm")
            case["trace"] = trace
    except Exception:
        report["probe error"] = traceback.format_exc()
        summary.append("Probe failed:\n" + traceback.format_exc())
    finally:
        sys.path.remove(repo)
    path = Path(tempfile.gettempdir()) / "SketchedGears-cogwheel-probe.json"
    try:
        path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        saved = "\n\nSaved: " + str(path)
    except Exception:
        saved = ""
    app.log(json.dumps(report, default=str))
    app.userInterface.messageBox("Cogwheel step probe\n\n" + "\n".join(summary) + saved)
