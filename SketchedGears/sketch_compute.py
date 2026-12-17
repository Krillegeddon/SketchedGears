"""Batch sketch creation while keeping downstream features out of the solve."""

from contextlib import contextmanager
from functools import wraps


@contextmanager
def deferred_sketch_compute(design, sketch):
    """Restore compute before restoring downstream timeline features, even on failure.

    Fusion already rolls back the timeline during normal sketch editing. API
    callers can also pass a sketch with downstream features still active; follow
    Autodesk's documented rollback procedure in that case.
    """
    if sketch.isComputeDeferred:
        # A surrounding batch owns recomputation and timeline restoration.
        yield
        return

    timeline = design.timeline
    original_marker = timeline.markerPosition
    after_sketch = sketch.timelineObject.index + 1
    if original_marker < after_sketch:
        raise ValueError('The timeline must include the sketch before modifying its geometry.')
    moved = original_marker > after_sketch
    try:
        if moved:
            timeline.markerPosition = after_sketch
        try:
            sketch.isComputeDeferred = True
            yield
        finally:
            sketch.isComputeDeferred = False
    finally:
        if moved:
            timeline.markerPosition = original_marker


def batched_sketch_compute(operation):
    """Apply the same compute/timeline lifetime to every mutating entry point."""
    @wraps(operation)
    def run(design, sketch, *args, **kwargs):
        with deferred_sketch_compute(design, sketch):
            return operation(design, sketch, *args, **kwargs)
    return run


@contextmanager
def pinned(point):
    """Hold a free centre point still while a tooth is built.

    Every dimension is measured from the centre. Left free, Fusion's solver may
    move the centre instead of the point being dimensioned (seen in 0.18.0: about
    0.1 mm). Fully determined points follow rigidly, but points with one free
    coordinate (Q', L') stay behind: Q' then no longer reaches the tip arc and
    L' can jump to its other solution. A point that is already fixed or
    constrained is left as it is.
    """
    pin = False
    try:
        if not point.isFixed and not point.isFullyConstrained:
            point.isFixed = True
            pin = True
    except Exception:
        pin = False
    try:
        yield
    finally:
        if pin:
            point.isFixed = False
