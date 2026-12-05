"""Native API boundary tests, including the user's saved mismatch values.

These verify detection/dispatch; they do not execute Fusion's solver.
"""
import json
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from SketchedGears import recompute_guard as guard


class Point:
    def __init__(self, x, y, sketch):
        self.geometry = NS(x=x, y=y)
        self.parentSketch = sketch


class Dimension:
    def __init__(self, sketch, one, two, value, orientation='horizontal'):
        self.entityOne, self.entityTwo = one, two
        self.parameter = NS(name='d2323', value=value)
        self.orientation = orientation
        self.isValid = self.isDriving = True


class Sketch:
    def __init__(self):
        self.isValid = True
        self.isComputeDeferred = False
        self.timelineObject = NS(index=3)
        self.sketchDimensions = []


class Design:
    def __init__(self, stale=True):
        self.sketch = Sketch()
        self.timeline = NS(markerPosition=10)
        # Actual values read from the user's saved .f3d, in cm.
        one = Point(10.238865269901359, 0, self.sketch)
        two = Point(6.626328634915194 if stale else one.geometry.x+.7317305487164,
                    .422464829275686, self.sketch)
        self.dimension = Dimension(self.sketch, one, two, .7317305487164)
        self.sketch.sketchDimensions = [self.dimension]
        self.attributes = [NS(value=json.dumps({'kind':'timing-cogwheel'}), parent=self.sketch)]
        self.computes = 0
        self.repair = True
        self.completed = True
        self.on_compute = lambda:None

    def findAttributes(self, group, name):
        return self.attributes

    def computeAll(self):
        self.computes += 1
        self.on_compute()
        if self.repair:
            self.dimension.entityTwo.geometry.x = (
                self.dimension.entityOne.geometry.x+self.dimension.parameter.value)
        return self.completed


def fusion_types():
    def cast(cls):
        return NS(cast=lambda value:value if isinstance(value,cls) else None)
    return NS(Sketch=cast(Sketch), SketchPoint=cast(Point),
              SketchLinearDimension=cast(Dimension), Design=cast(Design),
              DimensionOrientations=NS(HorizontalDimensionOrientation='horizontal',
                  VerticalDimensionOrientation='vertical', AlignedDimensionOrientation='aligned'))


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.design = Design()
        self.logs = []
        self.events = []
        self.app = NS(log=self.logs.append, fireCustomEvent=lambda id:self.events.append(id),
            userInterface=NS(activeCommand='SelectCommand'),activeEditObject=None,activeProduct=self.design)
        self.controller = guard.Controller(self.app,fusion_types())
        self.controller.enabled = True

    def test_saved_user_mismatch_triggers_one_rebuild_and_verifies_repair(self):
        issues = guard.find_mismatches(self.design,fusion_types())
        self.assertEqual(len(issues),1)
        self.assertAlmostEqual(issues[0][3]*10,36.12536634986164)
        self.assertEqual(self.controller.check_design(self.design),'recomputed')
        self.assertEqual(self.design.computes,1)
        self.assertEqual(self.controller.check_design(self.design),'consistent')
        self.assertEqual(self.design.computes,1)

    def test_consistent_geometry_never_rebuilds(self):
        design = Design(stale=False)
        self.assertEqual(self.controller.check_design(design),'consistent')
        self.assertEqual(design.computes,0)

    def test_events_are_coalesced_and_never_mutate_model_in_command_callback(self):
        self.controller.request();self.controller.request()
        self.assertEqual(self.events,[self.controller.event_id])
        self.assertEqual(self.design.computes,0)
        self.controller.process()
        self.assertEqual(self.design.computes,1)
        self.assertFalse(self.controller.queued)

    def test_live_command_and_sketch_edit_are_left_alone(self):
        self.app.userInterface.activeCommand = 'SketchLine'
        self.controller.process()
        self.app.userInterface.activeCommand = 'SelectCommand'
        self.app.activeEditObject = self.design.sketch
        self.controller.process()
        self.assertEqual(self.design.computes,0)
        self.app.activeEditObject = None
        self.controller.process()
        self.assertEqual(self.design.computes,1)

    def test_unrelated_document_and_untagged_sketch_are_ignored(self):
        self.app.activeProduct = object()
        self.controller.process()
        self.design.attributes = [NS(value='master-tooth',parent=self.design.sketch)]
        self.assertEqual(self.controller.check_design(self.design),'consistent')
        self.assertEqual(self.design.computes,0)

    def test_deferred_and_suppressed_sketches_are_not_checked(self):
        self.design.sketch.isComputeDeferred = True
        self.controller.check_design(self.design)
        self.design.sketch.isComputeDeferred = False
        self.design.timeline.markerPosition = 3
        self.controller.check_design(self.design)
        self.assertEqual(self.design.computes,0)

    def test_driven_dimensions_and_other_entity_types_are_not_checked(self):
        self.design.dimension.isDriving = False
        self.controller.check_design(self.design)
        self.design.dimension.isDriving = True
        self.design.dimension.entityOne = object()
        self.controller.check_design(self.design)
        self.assertEqual(self.design.computes,0)

    def test_failed_repair_is_not_repeated_until_geometry_changes(self):
        self.design.repair = False
        self.assertEqual(self.controller.check_design(self.design),'unresolved')
        self.assertEqual(self.controller.check_design(self.design),'unresolved')
        self.assertEqual(self.design.computes,1)
        self.design.dimension.entityTwo.geometry.x += 1
        self.controller.check_design(self.design)
        self.assertEqual(self.design.computes,2)

    def test_rebuild_exception_does_not_break_other_commands_or_loop(self):
        def fail():
            raise RuntimeError('Native rebuild failed')
        self.design.on_compute = fail
        self.assertEqual(self.controller.check_design(self.design),'error')
        self.assertFalse(self.controller.running)
        self.assertEqual(self.controller.check_design(self.design),'unresolved')
        self.assertEqual(self.design.computes,1)
        self.assertIn('Native rebuild failed',self.logs[-1])

    def test_compute_notifications_do_not_reenter_or_queue_another_check(self):
        self.design.on_compute = lambda:(self.controller.request(),self.controller.process())
        self.controller.process()
        self.assertEqual(self.design.computes,1)
        self.assertEqual(self.events,[])

    def test_navigation_does_not_read_model_or_queue_even_with_objects(self):
        with patch.object(self.design, 'findAttributes', side_effect=AssertionError('scan')):
            for command in ('Pan', 'PanCommand', 'Orbit', 'Zoom', 'SelectCommand'):
                self.controller.command_ended(command)
        self.assertEqual(self.events, [])
        self.assertEqual(self.design.computes, 0)

    def test_unchanged_revision_skips_unknown_commands_and_child_changes_trigger(self):
        root, child = NS(id='root', revisionId='1'), NS(id='child', revisionId='1')
        self.design.allComponents = [root, child]
        self.controller.request()
        self.controller.process()
        self.events.clear()
        with patch.object(self.design, 'findAttributes', side_effect=AssertionError('scan')):
            for _ in range(100):
                self.controller.command_ended('SomeOtherUICommand')
        self.assertEqual(self.events, [])
        child.revisionId = '2'
        self.controller.command_ended('EditParameters')
        self.assertEqual(self.events, [self.controller.event_id])

    def test_empty_document_does_not_queue_but_new_geometry_can_trigger(self):
        self.design.attributes = []
        self.design.allComponents = [NS(id='root', revisionId='1')]
        self.controller.request()
        self.assertEqual(self.events, [])
        self.design.attributes = [NS(value='metadata', parent=self.design.sketch)]
        self.design.allComponents[0].revisionId = '2'
        self.controller.request()
        self.assertEqual(self.events, [self.controller.event_id])

    def test_queue_failure_is_reported_once_and_not_retried_on_every_command(self):
        self.app.fireCustomEvent = lambda event_id: False
        for _ in range(100):
            self.controller.request()
        self.assertEqual(len(self.logs), 1)
        self.assertFalse(self.controller.queued)

    def test_instances_have_independent_event_ids(self):
        other = guard.Controller(self.app, fusion_types())
        self.assertNotEqual(other.event_id, self.controller.event_id)

    def test_friday_files_before_and_after_compute_all(self):
        # Read-only F3D comparison: both saved dimension values are unchanged.
        # Native event scheduling is deliberately NOT simulated by this test.
        for center, before, after, expected in (
                (9.518473517352119, 4.515997510258626,
                 8.83004423882494, .6884292785271781),
                (-9.518473517352119, -5.8427980351874265,
                 -7.50324371389614, 2.015229803455979)):
            anchor = NS(x=center, y=0)
            self.assertIsNotNone(guard.dimension_error(
                'horizontal', expected, anchor, NS(x=before, y=0)))
            self.assertIsNone(guard.dimension_error(
                'horizontal', expected, anchor, NS(x=after, y=0)))

    def test_horizontal_vertical_aligned_and_roundoff(self):
        a,b = NS(x=0,y=0),NS(x=3,y=4)
        for orientation,value in (('horizontal',3),('vertical',4),('aligned',5)):
            self.assertIsNone(guard.dimension_error(orientation,value,a,b))
        self.assertIsNone(guard.dimension_error('horizontal',3+1e-8,a,b))
        self.assertEqual(guard.dimension_error('vertical',3,a,b),4)


class Event:
    def __init__(self):
        self.handlers = []
    def add(self, handler):
        self.handlers.append(handler)
        return True
    def remove(self, handler):
        self.handlers.remove(handler)
    def fire(self):
        for handler in list(self.handlers):
            handler.notify(NS())


class LifecycleTests(unittest.TestCase):
    def test_registration_queue_document_switch_and_stop_use_real_handlers(self):
        import sys
        from types import ModuleType
        core, fusion, adsk = (ModuleType(n) for n in ('adsk.core','adsk.fusion','adsk'))
        adsk.core, adsk.fusion = core, fusion
        for name in ('ApplicationCommandEventHandler','DocumentEventHandler','CustomEventHandler'):
            setattr(core,name,type(name,(),{}))
        for name,value in vars(fusion_types()).items():
            setattr(fusion,name,value)
        commands, activated, ready = Event(), Event(), Event()
        queued, logs, removed = [], [], []
        design = Design()
        app = NS(log=logs.append,activeEditObject=None,activeProduct=design,
            userInterface=NS(activeCommand='SelectCommand', commandTerminated=commands),
            documentActivated=activated, registerCustomEvent=lambda id:ready,
            unregisterCustomEvent=removed.append, fireCustomEvent=queued.append)
        with patch.dict(sys.modules,{'adsk':adsk,'adsk.core':core,'adsk.fusion':fusion}):
            try:
                guard.register(app)
                self.assertEqual(len(commands.handlers),1)
                commands.fire();activated.fire()
                self.assertEqual(len(queued),1)
                self.assertEqual(design.computes,0)
                ready.fire()
                self.assertEqual(design.computes,1)
                other = Design(stale=False)
                app.activeProduct = other
                activated.fire();ready.fire()
                self.assertEqual(other.computes,0)
                guard.unregister()
                self.assertEqual(commands.handlers,[])
                self.assertEqual(activated.handlers,[])
                self.assertEqual(ready.handlers,[])
                self.assertEqual(removed,queued[:1])
                commands.fire();activated.fire();ready.fire()
                self.assertEqual(design.computes,1)
            finally:
                guard.unregister()
