"""Verify batch lifetime and restoration order, not Fusion solver performance."""
from types import SimpleNamespace
import unittest
from SketchedGears.sketch_compute import deferred_sketch_compute


class State:
    def __init__(self, marker=8, deferred=False, fail_solve=False):
        self.events = []
        self.marker = marker
        self.deferred = deferred
        self.fail_solve = fail_solve
        self.timelineObject = SimpleNamespace(index=2)
        self.timeline = self

    @property
    def markerPosition(self):
        return self.marker

    @markerPosition.setter
    def markerPosition(self, value):
        self.events.append(('marker', value))
        self.marker = value

    @property
    def isComputeDeferred(self):
        return self.deferred

    @isComputeDeferred.setter
    def isComputeDeferred(self, value):
        self.events.append(('deferred', value))
        self.deferred = value
        if not value and self.fail_solve:
            raise RuntimeError('solver failed')


class SketchComputeTests(unittest.TestCase):
    def test_downstream_features_restored_after_recompute(self):
        state = State()
        with deferred_sketch_compute(state, state):
            state.events.append(('build', state.isComputeDeferred))
        self.assertEqual(state.events, [('marker', 3), ('deferred', True),
            ('build', True), ('deferred', False), ('marker', 8)])

    def test_creation_failure_restores_both_states(self):
        state = State()
        with self.assertRaisesRegex(RuntimeError, 'creation failed'):
            with deferred_sketch_compute(state, state):
                raise RuntimeError('creation failed')
        self.assertFalse(state.isComputeDeferred)
        self.assertEqual(state.markerPosition, 8)
        self.assertEqual(state.events[-2:], [('deferred', False), ('marker', 8)])

    def test_recompute_failure_still_restores_timeline(self):
        state = State(fail_solve=True)
        with self.assertRaisesRegex(RuntimeError, 'solver failed'):
            with deferred_sketch_compute(state, state):
                pass
        self.assertEqual(state.markerPosition, 8)

    def test_normal_sketch_edit_does_not_move_timeline(self):
        state = State(marker=3)
        with deferred_sketch_compute(state, state):
            pass
        self.assertEqual(state.events, [('deferred', True), ('deferred', False)])

    def test_outer_batch_keeps_ownership(self):
        state = State(deferred=True)
        with deferred_sketch_compute(state, state):
            pass
        self.assertTrue(state.isComputeDeferred)
        self.assertEqual(state.events, [])

    def test_sketch_beyond_marker_is_rejected_before_mutation(self):
        state = State(marker=2)
        with self.assertRaises(ValueError):
            with deferred_sketch_compute(state, state):
                self.fail('must not build a suppressed sketch')
        self.assertEqual(state.events, [])


class BatchedOperationTests(unittest.TestCase):
    def test_decorator_batches_keyword_calls_and_preserves_return_value(self):
        from SketchedGears.sketch_compute import batched_sketch_compute
        state = State()

        @batched_sketch_compute
        def operation(design, sketch, *, value):
            self.assertTrue(sketch.isComputeDeferred)
            self.assertEqual(design.timeline.markerPosition, 3)
            return value

        self.assertEqual(operation(design=state, sketch=state, value=42), 42)
        self.assertFalse(state.isComputeDeferred)
        self.assertEqual(state.markerPosition, 8)

    def test_nested_operations_recompute_only_once(self):
        from SketchedGears.sketch_compute import batched_sketch_compute
        state = State()

        @batched_sketch_compute
        def inner(design, sketch):
            self.assertTrue(sketch.isComputeDeferred)

        @batched_sketch_compute
        def outer(design, sketch):
            inner(design, sketch)
            self.assertTrue(sketch.isComputeDeferred)

        outer(state, state)
        self.assertEqual(state.events, [('marker', 3), ('deferred', True),
                                        ('deferred', False), ('marker', 8)])

    def test_all_mutating_entry_points_use_shared_batch(self):
        import ast
        from pathlib import Path
        root = Path(__file__).resolve().parents[1] / 'SketchedGears'
        expected = {'fusion_backend.py': {'create_gear'},
                    'timing_backend.py': {'create_timing_wheel'},
                    'internal_backend.py': {'create_internal_gear'}, 'belt_backend.py': {'create_belt'},
                    'rack_backend.py': {'create_rack'},
                    'distance_backend.py': {'create_distance_line'},
                    'sketch_storage.py': {'edit_object'}}
        for file, names in expected.items():
            functions = {node.name: node for node in ast.parse((root/file).read_text()).body
                         if isinstance(node, ast.FunctionDef)}
            for name in names:
                self.assertIn('batched_sketch_compute',
                    [ast.unparse(d) for d in functions[name].decorator_list], (file, name))
