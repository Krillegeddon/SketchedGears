"""Preserve a confirmed belt-ring selection when native pattern topology changes.

Only single-profile, solid New Body extrusions are tracked. An unbound disk is
never silently converted into a ring: the user must explicitly repair/reselect
it once, because its original selection intent is no longer available.
"""
import json
from .identity import ATTRIBUTE_GROUP

BINDING_GROUP = 'SketchedGearsBeltExtrude'
BINDING_KEY = 'ring-profile-v1'


def _native(entity):
    return getattr(entity, 'nativeObject', None) or entity


def _single_profile(feature, fusion, core):
    selected = feature.profile
    profile = fusion.Profile.cast(selected)
    if profile is not None:
        return profile
    collection = core.ObjectCollection.cast(selected)
    if collection is not None and collection.count == 1:
        return fusion.Profile.cast(collection.item(0))
    return None


def _outer_prefix(profile):
    if profile is None:
        return None
    for loop in profile.profileLoops:
        if not loop.isOuter:
            continue
        for curve in loop.profileCurves:
            entity = curve.sketchEntity
            if entity is None:
                continue
            for attribute in entity.attributes.itemsByGroup(ATTRIBUTE_GROUP) or ():
                if attribute.value == 'outer-circle':
                    return attribute.name
    return None


def _metadata(sketch, prefix):
    attribute = sketch.attributes.itemByName(ATTRIBUTE_GROUP, prefix)
    if attribute is None:
        return None
    data = json.loads(attribute.value)
    return data if data.get('kind') == 'timing-belt' else None


def _has_master(profile, prefix):
    for loop in profile.profileLoops:
        if loop.isOuter:
            continue
        for curve in loop.profileCurves:
            entity = curve.sketchEntity
            if entity is not None:
                tag = entity.attributes.itemByName(ATTRIBUTE_GROUP, prefix)
                if tag and tag.value == 'timing-belt-master-tooth':
                    return True
    return False


def _fingerprint(design, sketch, metadata):
    result = []
    keys = ('teeth', 'module', 'thickness', 'tooth_height')
    if 'flank_angle' in metadata['inputRecords']:
        keys += ('flank_angle',)
    for key in keys:
        record = metadata['inputRecords'][key]
        dimensions = design.findEntityByToken(record['dimensionToken']) or ()
        dimension = next((d for d in dimensions if d.isValid and
                          _native(getattr(d, 'parentSketch', None)) == _native(sketch)), None)
        if dimension is None or dimension.parameter is None:
            raise ValueError('A belt input dimension is unavailable: '+key)
        value = (dimension.parameter.value-record['offset'])/record['scale']
        result.append(round(value, 9))
    return result


def _store(feature, sketch, prefix, fingerprint):
    feature.attributes.add(BINDING_GROUP, BINDING_KEY, json.dumps({
        'sketchToken': sketch.entityToken, 'prefix': prefix, 'inputs': fingerprint}))


def _ring(sketch, prefix):
    matches = [p for p in sketch.profiles if p.profileLoops.count == 2
               and _outer_prefix(p) == prefix and _has_master(p, prefix)]
    if len(matches) != 1:
        raise ValueError('Expected exactly one belt ring bounded by its outer circle and master tooth.')
    return matches[0]


def rebind_ring(design, feature, sketch, prefix):
    """Explicit repair or previously confirmed intent; retain the same feature."""
    metadata = _metadata(sketch, prefix)
    if metadata is None:
        raise ValueError('The selected profile is not a SketchedGears timing belt.')
    fingerprint = _fingerprint(design, sketch, metadata)
    marker = design.timeline.markerPosition
    try:
        design.timeline.markerPosition = feature.timelineObject.index
        feature.profile = _ring(sketch, prefix)
    finally:
        design.timeline.markerPosition = marker
    _store(feature, sketch, prefix, fingerprint)


def _features(design):
    components = getattr(design, 'allComponents', None)
    if components is None:
        root = getattr(design, 'rootComponent', None)
        components = [root] if root is not None else ()
    for component in components:
        for feature in component.features.extrudeFeatures:
            yield feature


def sync_belt_profiles(design, fusion, core):
    """Capture valid ring intent; refresh only when its belt inputs changed.

    If the user changes a selection without changing belt inputs, forget the
    old binding. Multiple-profile and non-NewBody features are left alone.
    """
    result = {'captured': 0, 'rebound': 0, 'detached': 0, 'errors': []}
    for feature in _features(design):
        try:
            if not feature.isValid or feature.timelineObject.index >= design.timeline.markerPosition:
                continue
            binding = feature.attributes.itemByName(BINDING_GROUP, BINDING_KEY)
            eligible = feature.isSolid and feature.operation == fusion.FeatureOperations.NewBodyFeatureOperation
            if not eligible:
                if binding:
                    binding.deleteMe()
                    result['detached'] += 1
                continue
            selection = core.ObjectCollection.cast(feature.profile)
            if selection is not None and selection.count != 1:
                if binding:
                    binding.deleteMe()
                    result['detached'] += 1
                continue
            profile = _single_profile(feature, fusion, core)
            if binding is None:
                prefix = _outer_prefix(profile)
                if profile is None or profile.profileLoops.count != 2 or prefix is None:
                    continue
                sketch = profile.parentSketch
                metadata = _metadata(sketch, prefix)
                if metadata is None or not _has_master(profile, prefix):
                    continue
                _store(feature, sketch, prefix, _fingerprint(design, sketch, metadata))
                result['captured'] += 1
                continue
            data = json.loads(binding.value)
            sketches = design.findEntityByToken(data['sketchToken']) or ()
            sketch = next((fusion.Sketch.cast(s) for s in sketches
                           if fusion.Sketch.cast(s) is not None and s.isValid), None)
            metadata = _metadata(sketch, data['prefix']) if sketch is not None else None
            if metadata is None:
                continue
            fingerprint = _fingerprint(design, sketch, metadata)
            if fingerprint != data['inputs']:
                # A known belt's inputs changed. Its original ring intent was
                # captured before the topology change, not inferred from a disk.
                rebind_ring(design, feature, sketch, data['prefix'])
                result['rebound'] += 1
            elif (profile is None or profile.profileLoops.count != 2 or
                  _native(profile.parentSketch) != _native(sketch) or
                  _outer_prefix(profile) != data['prefix']):
                binding.deleteMe()
                result['detached'] += 1
        except Exception as error:
            result['errors'].append(str(error))
    return result


def repair_candidates(design, fusion, core):
    """For an explicitly invoked repair script, not automatic recovery."""
    result = []
    for feature in _features(design):
        if not feature.isSolid or feature.operation != fusion.FeatureOperations.NewBodyFeatureOperation:
            continue
        profile = _single_profile(feature, fusion, core)
        prefix = _outer_prefix(profile)
        if profile is not None and prefix is not None and _metadata(profile.parentSketch, prefix):
            result.append((feature, profile.parentSketch, prefix))
    return result
