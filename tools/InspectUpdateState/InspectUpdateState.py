"""Standalone, read-only diagnosis using the add-in modules Fusion has loaded."""
import json
from pathlib import Path
import sys
import tempfile
import traceback

import adsk.core
import adsk.fusion


def run(context):
    app = adsk.core.Application.get()
    target = Path(tempfile.gettempdir()) / 'SketchedGears-update-state.json'
    report = {'running_controllers': [], 'mismatches': [], 'belt_extrudes': []}
    modules = []
    for name, module in list(sys.modules.items()):
        if not name.endswith('.recompute_guard'):
            continue
        controller = getattr(module, '_controller', None)
        if controller is not None:
            modules.append((name, module))
            report['running_controllers'].append({
                'module': name, 'path': getattr(module, '__file__', None),
                'trace': list(getattr(controller, 'trace', ())),
                **{key: getattr(controller, key, None) for key in
                   ('enabled', 'queued', 'running', 'queue_failed', 'event_id')}})
    try:
        design = adsk.fusion.Design.cast(app.activeProduct)
        if design is None:
            raise ValueError('Open the affected design first.')
        report['document'] = app.activeDocument.name
        report['active_command'] = app.userInterface.activeCommand
        report['editing_sketch'] = adsk.fusion.Sketch.cast(app.activeEditObject) is not None
        if len(modules) != 1:
            raise ValueError(f'Expected one running recovery controller; found {len(modules)}.')
        name, guard = modules[0]
        for sketch, parameter, expected, actual in guard.find_mismatches(design, adsk.fusion):
            report['mismatches'].append({'sketch': sketch.name, 'parameter': parameter,
                'expected_cm': expected, 'actual_cm': actual})
        profiles = sys.modules.get(name.rsplit('.', 1)[0]+'.belt_profiles')
        report['profile_module_loaded'] = profiles is not None
        # Report ALL extrudes, including failures/unrecognized profiles.
        for component in design.allComponents:
            for feature in component.features.extrudeFeatures:
                row = {'feature': feature.name, 'component': component.name}
                report['belt_extrudes'].append(row)
                try:
                    row.update(solid=feature.isSolid, operation=str(feature.operation))
                    binding = feature.attributes.itemByName('SketchedGearsBeltExtrude', 'ring-profile-v1')
                    row['binding'] = json.loads(binding.value) if binding else None
                    profile = adsk.fusion.Profile.cast(feature.profile)
                    collection = adsk.core.ObjectCollection.cast(feature.profile)
                    if collection is not None:
                        row['selection_count'] = collection.count
                        if collection.count == 1:
                            profile = adsk.fusion.Profile.cast(collection.item(0))
                    if profile is not None:
                        row.update(sketch=profile.parentSketch.name,
                                   profile_loops=profile.profileLoops.count)
                        if profiles is not None:
                            prefix = profiles._outer_prefix(profile)
                            row['belt_prefix'] = prefix
                            if prefix is not None:
                                row['master_found'] = profiles._has_master(profile, prefix)
                    else:
                        row['profile_type'] = getattr(feature.profile, 'objectType', None)
                except Exception:
                    row['error'] = traceback.format_exc()
    except Exception:
        report['error'] = traceback.format_exc()
    target.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    app.log('SketchedGears update state: '+json.dumps(report, ensure_ascii=False))
    app.userInterface.messageBox(f'Update inspection saved to:\n{target}\n\n'
        'The report is also in Text Commands. No geometry, parameters or features were changed.')
