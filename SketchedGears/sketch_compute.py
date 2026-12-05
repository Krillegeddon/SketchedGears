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
