"""Recover stale native sketch solves after completed interactive commands.

No polling, parameter rewriting or geometry recreation. Only sketches tagged
with SketchedGears object metadata are inspected. A full rebuild is requested
only when a driving point-to-point dimension disagrees with saved geometry.
"""
import json
import math
import traceback
import uuid
from collections import deque

from .identity import ATTRIBUTE_GROUP

EVENT_ID = 'SketchedGears_CheckNativeSolve'
_controller = None


def dimension_error(orientation, expected, one, two):
    """Return a real mismatch in cm, or None (including harmless roundoff)."""
    dx, dy = two.x-one.x, two.y-one.y
    actual = {'horizontal': abs(dx), 'vertical': abs(dy),
              'aligned': math.hypot(dx, dy)}[orientation]
    if not all(math.isfinite(v) for v in (expected, actual)):
        return None
    if math.isclose(actual, abs(expected), rel_tol=1e-8, abs_tol=1e-6):
        return None
    return actual


def find_mismatches(design, fusion):
    """Read constraints without changing the model or comparing entity tokens."""
    if design.timeline is None:
        return []
    sketches = []
    attributes = []
    for group in (ATTRIBUTE_GROUP, 'SketchedGearsTimingDistance'):
        attributes.extend(design.findAttributes(group, '') or ())
    for attribute in attributes:
        value = attribute.value
        if not value.startswith('{'):
            continue
        try:
            metadata = json.loads(value)
        except ValueError:
            continue
        if not isinstance(metadata, dict) or not metadata.get('kind'):
            continue
        sketch = fusion.Sketch.cast(attribute.parent)
        if sketch is None or not sketch.isValid or sketch.isComputeDeferred:
            continue
        if sketch.timelineObject is None or sketch.timelineObject.index >= design.timeline.markerPosition:
            continue  # Do not inspect features rolled out of the timeline.
        if not any(sketch == previous for previous in sketches):
            sketches.append(sketch)
    orientations = fusion.DimensionOrientations
    names = {orientations.HorizontalDimensionOrientation: 'horizontal',
             orientations.VerticalDimensionOrientation: 'vertical',
             orientations.AlignedDimensionOrientation: 'aligned'}
    result = []
    for sketch in sketches:
        for item in sketch.sketchDimensions:
            dimension = fusion.SketchLinearDimension.cast(item)
            if dimension is None or not dimension.isValid or not dimension.isDriving:
                continue
            orientation = names.get(dimension.orientation)
            one = fusion.SketchPoint.cast(dimension.entityOne)
            two = fusion.SketchPoint.cast(dimension.entityTwo)
            parameter = dimension.parameter
            if orientation is None or one is None or two is None or parameter is None:
                continue
            # Compare positions in the same native sketch coordinate system.
            if one.parentSketch != sketch or two.parentSketch != sketch:
                continue
            expected = parameter.value
            actual = dimension_error(orientation, expected, one.geometry, two.geometry)
            if actual is not None:
                result.append((sketch, parameter.name, expected, actual))
    return result


def _signature(issues):
    return tuple((sketch, name, round(expected, 9), round(actual, 9))
                 for sketch, name, expected, actual in issues)


class Controller:
    def __init__(self, app, fusion, core=None):
        self.app, self.fusion, self.core = app, fusion, core
        self.event_id = EVENT_ID + '_' + uuid.uuid4().hex
        self.last_design = None
        self.last_revision = None
        self.queue_failed = False
        self.trace = deque(maxlen=64)
        self.enabled = False
        self.queued = False
        self.running = False
        self.connections = []
        self.custom = None
        self.failed_design = None
        self.failed_signature = None

    def log(self, message):
        try:
            self.app.log('SketchedGears automatic recompute: '+message)
        except Exception:
            pass  # The application may already be closing.

    @staticmethod
    def revision(design):
        # Child sketches can change without changing the root component.
        try:
            return tuple((component.id, component.revisionId)
                         for component in design.allComponents)
        except AttributeError:
            return None

    def command_ended(self, command_id):
        name = command_id.casefold()
        if name in ('pan', 'pancommand', 'orbit', 'orbitcommand',
                    'zoom', 'zoomcommand', 'viewcube', 'selectcommand',
                    'select', 'fit', 'fitview', 'lookat'):
            return
        self.trace.append({'stage': 'command-ended', 'command': command_id})
        self.request()

    def request(self):
        if not self.enabled or self.queued or self.running or self.queue_failed:
            self.trace.append({'stage': 'request-skipped', 'enabled': self.enabled,
                               'queued': self.queued, 'running': self.running,
                               'queue_failed': self.queue_failed})
            return
        design = self.fusion.Design.cast(self.app.activeProduct)
        if design is None:
            return
        revision = self.revision(design)
        if (revision is not None and design == self.last_design
                and revision == self.last_revision):
            self.trace.append({'stage': 'revision-unchanged'})
            return
        if not any(design.findAttributes(group, '')
                   for group in (ATTRIBUTE_GROUP, 'SketchedGearsTimingDistance')):
            self.last_design, self.last_revision = design, revision
            self.trace.append({'stage': 'no-tagged-objects'})
            return
        self.queued = True
        self.trace.append({'stage': 'queue-requested'})
        try:
            if self.app.fireCustomEvent(self.event_id) is False:
                self.queued = False
                self.queue_failed = True
                self.trace.append({'stage': 'queue-failed'})
                self.log('could not queue the consistency check; automatic recovery paused until add-in restart.')
        except Exception:
            self.queued = False
            self.queue_failed = True
            self.log(traceback.format_exc())

    def process(self):
        self.trace.append({'stage': 'event-received'})
        self.queued = False
        if not self.enabled or self.running:
            return
        ui = self.app.userInterface
        if ui.activeCommand not in ('', 'SelectCommand'):
            self.trace.append({'stage': 'deferred-active-command', 'command': ui.activeCommand})
            return  # A later commandTerminated event retries; never cancel a tool.
        if self.fusion.Sketch.cast(self.app.activeEditObject) is not None:
            self.trace.append({'stage': 'deferred-sketch-edit'})
            return  # Wait for Finish Sketch; never rebuild a live sketch edit.
        design = self.fusion.Design.cast(self.app.activeProduct)
        if design is not None:
            revision = self.revision(design)
            if (revision is not None and design == self.last_design
                    and revision == self.last_revision):
                return
            status = self.check_design(design)
            self.trace.append({'stage': 'check-finished', 'status': status})
            self.last_design = design
            self.last_revision = self.revision(design)

    def sync_profiles(self, design):
        if self.core is None:
            return 0
        from .belt_profiles import sync_belt_profiles
        result = sync_belt_profiles(design, self.fusion, self.core)
        self.trace.append({'stage': 'belt-profiles', **result})
        for error in result['errors']:
            self.log('belt profile: '+error)
        if result['rebound']:
            if design.computeAll() is False:
                raise RuntimeError('Belt profile refresh did not complete its rebuild.')
            self.log(f"refreshed {result['rebound']} bound belt ring profiles.")
        return -1 if result['errors'] else result['rebound']

    def check_design(self, design):
        """Also callable by the Fusion regression script on its new documents."""
        if self.running:
            return 'busy'
        self.running = True
        try:
            issues = find_mismatches(design, self.fusion)
            if not issues:
                self.failed_design = self.failed_signature = None
                refreshed = self.sync_profiles(design)
                return 'profile-error' if refreshed < 0 else 'profiles-rebound' if refreshed else 'consistent'
            signature = _signature(issues)
            if design == self.failed_design and signature == self.failed_signature:
                return 'unresolved'  # Do not rebuild on every click if repair failed.
            try:
                completed = design.computeAll()
                remaining = find_mismatches(design, self.fusion)
            except Exception:
                self.failed_design, self.failed_signature = design, signature
                raise
            if completed is False or remaining:
                self.failed_design = design
                self.failed_signature = _signature(remaining) if remaining else signature
                self.log(f'rebuild did not resolve all mismatches ({len(remaining)} remain).')
                return 'unresolved'
            self.failed_design = self.failed_signature = None
            self.log(f'rebuilt after detecting {len(issues)} stale driving dimensions.')
            return 'profile-error' if self.sync_profiles(design) < 0 else 'recomputed'
        except Exception:
            self.log(traceback.format_exc())
            return 'error'
        finally:
            self.running = False

    def stop(self):
        self.enabled = False
        self.queued = False
        for event, handler in reversed(self.connections):
            try:
                event.remove(handler)
            except Exception:
                self.log(traceback.format_exc())
        self.connections.clear()
        if self.custom is not None:
            try:
                self.app.unregisterCustomEvent(self.event_id)
            except Exception:
                self.log(traceback.format_exc())
            self.custom = None
        self.failed_design = self.failed_signature = None


def register(app):
    """Schedule read-only inspection after commands/document activation."""
    global _controller
    import adsk.core
    import adsk.fusion
    unregister()
    controller = Controller(app, adsk.fusion, adsk.core)

    class CommandEnded(adsk.core.ApplicationCommandEventHandler):
        def __init__(self):
            super().__init__()
        def notify(self, args):
            controller.command_ended(getattr(args, 'commandId', ''))

    class DocumentActivated(adsk.core.DocumentEventHandler):
        def __init__(self):
            super().__init__()
        def notify(self, args):
            controller.request()

    class CheckReady(adsk.core.CustomEventHandler):
        def __init__(self):
            super().__init__()
        def notify(self, args):
            controller.process()

    try:
        controller.custom = app.registerCustomEvent(controller.event_id)
        if controller.custom is None:
            raise RuntimeError('Could not register the native-solve consistency event.')
        for event, handler in ((controller.custom, CheckReady()),
                               (app.userInterface.commandTerminated, CommandEnded()),
                               (app.documentActivated, DocumentActivated())):
            if event.add(handler) is False:
                raise RuntimeError('Could not attach a native-solve consistency handler.')
            controller.connections.append((event, handler))
        controller.enabled = True
        _controller = controller
        controller.request()
    except Exception:
        controller.stop()
        raise


def unregister():
    global _controller
    if _controller is not None:
        _controller.stop()
        _controller = None
