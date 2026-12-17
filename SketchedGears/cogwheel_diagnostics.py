"""Self-diagnosis when Fusion fails to build a cogwheel.

Called from the Cogwheel command after a build error, inside the same (failed)
command transaction, so Fusion rolls everything back afterwards. Rebuilds the
same values in temporary sketches on a free point:

1. without deferred sketch compute: Fusion then reports the step that really
   fails (with deferred compute an error can surface several steps later);
2. without deferred compute, stopped just before that step: where Fusion has
   put the points the step depends on, against the computed positions;
3. with deferred compute (as the command does), stopped just before the step
   the command reported.

Every driven dimension is logged with its computed value and the value Fusion
evaluated from its expression. The report is written as JSON to the temp folder.
"""

import json
import math
from pathlib import Path
import tempfile
import traceback

import adsk.core

from .fusion_backend import create_gear, StepProbe, ProbeStop, LEFT, RIGHT

REPORT_NAME = "SketchedGears-cogwheel-diagnosis.json"
MISMATCH_CM = 1e-6


def _mm(point, origin):
    g = point.geometry
    return [round((g.x-origin.x)*10, 5), round((g.y-origin.y)*10, 5)]


def _describe(point, origin, expected=None, start=None):
    """Position relative to the centre now; `expected` was computed from the centre at `start`."""
    row = {"at_mm": _mm(point, origin), "fully_constrained": getattr(point, "isFullyConstrained", None)}
    if expected is not None:
        row["expected_mm"] = [round((v-o)*10, 5) for v, o in zip((expected.x, expected.y), (start.x, start.y))]
        row["error_mm"] = round(math.hypot(row["at_mm"][0]-row["expected_mm"][0],
                                           row["at_mm"][1]-row["expected_mm"][1]), 6)
    return row


def _sketch_state(sketch):
    return {"health": str(getattr(sketch, "healthState", None)),
            "message": getattr(sketch, "errorOrWarningMessage", "") or "",
            "fully_constrained": getattr(sketch, "isFullyConstrained", None)}


def inspect(builder):
    """Where Fusion has put the points of the master tooth, against the computed positions."""
    origin, start = builder.center.geometry, builder.origin
    rows = {"centre moved_mm": [round((origin.x-start.x)*10, 6), round((origin.y-start.y)*10, 6)],
            "centre fixed": getattr(builder.center, "isFixed", None)}
    for side, name in ((LEFT, "left"), (RIGHT, "right")):
        flank = builder.flanks.get(side)
        if not flank:
            continue
        spline = flank["spline"]
        for key, point in flank["points"].items():
            rows[f"{name} {key}"] = _describe(point, origin, builder.position(key, side), start)
        rows[f"{name} Q (spline end)"] = _describe(spline.endSketchPoint, origin, builder.position("Q", side), start)
        for key, (mode, end) in flank.get("handles", {}).items():
            rows[f"{name} handle at {key} ({mode}), dimensioned end"] = _describe(end, origin)
        rows[f"{name} spline"] = {"fit_points": spline.fitPoints.count,
                                  "fully_constrained": getattr(spline, "isFullyConstrained", None)}
    tip = getattr(builder, "tip", None)
    if tip:
        rows["tip arc"] = {"start": _describe(tip.startSketchPoint, origin),
                           "end": _describe(tip.endSketchPoint, origin),
                           "centre": _describe(tip.centerSketchPoint, origin),
                           "radius_mm": round(tip.radius*10, 5)}
    try:
        collection = builder.sketch.sketchCurves.sketchLines
        lines = []
        for index in range(collection.count):
            line = collection.item(index)
            if line.isConstruction:
                lines.append({"start": _mm(line.startSketchPoint, origin), "end": _mm(line.endSketchPoint, origin),
                              "length_mm": round(line.length*10, 5),
                              "fully_constrained": getattr(line, "isFullyConstrained", None)})
        rows["construction lines (centreline, handles)"] = lines
    except Exception as error:
        rows["construction lines (centreline, handles)"] = repr(error)
    values = builder.tooth.values
    rows["computed"] = {key: round(values[builder.tooth.name(key)]*10, 6)
                        for key in ("ra", "rS", "rb", "rf", "handle_length")}
    return rows


def _build(design, component, values, limit, deferred):
    sketch = component.sketches.add(component.xYConstructionPlane)
    center = sketch.sketchPoints.add(adsk.core.Point3D.create(3, 2, 0))
    probe = StepProbe(limit)
    result = {"deferred": deferred}
    build = create_gear if deferred else create_gear.__wrapped__
    try:
        build(design, sketch, center, values, {}, None, probe=probe)
        result["completed"] = True
    except ProbeStop as stop:
        result["stopped_before"] = str(stop)
    except Exception as error:
        result["error"] = str(error)
    result["steps"] = len(probe.trace)
    result["last_step"] = probe.trace[-1] if probe.trace else None
    result["sketch"] = _sketch_state(sketch)
    mismatches = [row for row in probe.dimensions if row["fusion_cm"] is not None
                  and abs(row["fusion_cm"]-row["computed_cm"]) > MISMATCH_CM]
    result["dimension mismatches"] = mismatches
    return sketch, probe, result


def _inspected(design, component, values, limit, deferred):
    sketch, probe, result = _build(design, component, values, limit, deferred)
    try:
        result["entities"] = inspect(probe.builder) if probe.builder else None
    except Exception:
        result["entities"] = traceback.format_exc()
    result["dimensions"] = probe.dimensions
    return sketch, result


def _reported_step(message):
    """'Cogwheel — tip arc to left Q: ...' -> 'tip arc to left Q'."""
    head = message.split(" — ", 1)[-1]
    return head.split(":", 1)[0].strip()


def diagnose(design, sketch, values, error):
    """Rebuild in temporary sketches; return (summary lines, report path or None)."""
    report = {"values": list(values), "command error": str(error)}
    summary, sketches = [], []
    try:
        component = sketch.parentComponent
        temp, probe, full = _build(design, component, values, None, deferred=False)
        sketches.append(temp)
        report["1 undeferred full build"] = full
        report["trace"] = probe.trace
        if full.get("completed"):
            summary.append("Without deferred compute the cogwheel builds fine.")
        else:
            summary.append(f"Without deferred compute it fails at '{full['last_step']}'.")
            temp, before = _inspected(design, component, values, len(probe.trace)-1, deferred=False)
            sketches.append(temp)
            report["2 undeferred, stopped before failing step"] = before
        if full["dimension mismatches"]:
            summary.append(f"{len(full['dimension mismatches'])} dimension(s) evaluate differently in Fusion.")
        reported, trace = _reported_step(str(error)), probe.trace
        if reported not in trace:  # the undeferred build stopped earlier
            temp, deferred_probe, _ = _build(design, component, values, None, deferred=True)
            sketches.append(temp)
            trace = deferred_probe.trace
        if reported in trace:
            temp, deferred = _inspected(design, component, values, trace.index(reported), deferred=True)
            sketches.append(temp)
            report["3 deferred, stopped before reported step"] = deferred
    except Exception:
        report["diagnosis error"] = traceback.format_exc()
        summary.append("The diagnosis itself failed (see report).")
    finally:
        for temp in sketches:
            try:
                temp.deleteMe()
            except Exception:
                pass
    path = Path(tempfile.gettempdir()) / REPORT_NAME
    try:
        path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    except Exception:
        path = None
    try:
        adsk.core.Application.get().log(json.dumps(report, default=str))
    except Exception:
        pass
    return summary, path
