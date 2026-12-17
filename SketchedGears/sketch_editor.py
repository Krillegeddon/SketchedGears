"""Menu-driven editor for persistent sketch-local SketchedGears inputs.

All edits happen in a command transaction. No canvas graphics or global selection
listeners are created; geometry picking is limited to the open edit dialog.
"""
from .timing_pitch import TIMING_KINDS, timing_input, pitch_expression
from .input_expressions import is_valid_expression, evaluate_expression

import traceback

import adsk.core
import adsk.fusion

from .sketch_storage import (ATTRIBUTE_GROUP,objects as stored_objects,load_object,read_inputs,build_edited_shape,
                             edit_object,resolve)

COMMAND_ID = 'SketchedGears_EditSketchObject'
_LABELS = {'spur-gear':'Cogwheel','rack':'Rack','timing-belt':'Timing Belt','timing-cogwheel':'Timing Pulley','internal-gear':'Internal Gear'}
_FIELDS = {'teeth':('Number Of Teeth',''),'module':('Module','mm'),
           'fillet':('Root Fillet Radius','mm'),'pressure_angle':('Pressure Angle','deg'),
           'backlash':('Backlash','mm'),'back_thickness':('Back Thickness','mm'),
           'thickness':('Thickness','mm'),'tooth_height':('Tooth Height','mm'),
           'flank_angle':('Flank Angle','deg'),
           'pitch':('Pitch','mm'),
           'clearance':('Clearance','mm'),
           'belt_teeth':('Belt Number Of Teeth',''),
           'wheel_one_teeth':('Wheel 1 Number Of Teeth',''),
           'wheel_two_teeth':('Wheel 2 Number Of Teeth','')}
_handlers = []
_sessions = []


def objects(sketch):
    # Old native dimensions remain in saved designs, but the retired tool is
    # no longer offered as an editable object.
    return [item for item in stored_objects(sketch) if item['kind'] in _LABELS]


def _log():
    adsk.core.Application.get().log(traceback.format_exc())


def _connect(event,handler,storage):
    event.add(handler)
    storage.append((event,handler))


def _items(collection):
    """Fusion returns arrays as lists, collections with count/item, or None."""
    if collection is None:
        return []
    if hasattr(collection,'count') and hasattr(collection,'item'):
        return [collection.item(i) for i in range(collection.count)]
    return list(collection)


def _tag(entity,allowed):
    attributes = getattr(entity,'attributes',None)
    for attr in (attributes.itemsByGroup(ATTRIBUTE_GROUP) or []) if attributes else []:
        if attr.name in allowed:
            return attr.name
    return None


def _pattern_seeds(sketch,curve):
    """Seed curves of the circular pattern that created `curve` (copies carry no tags).

    Looked up when picking instead of tagging copies at creation: a changed tooth
    count makes Fusion create new, untagged copies.
    """
    cls = getattr(adsk.fusion,'CircularPatternConstraint',None)
    constraints = getattr(sketch,'geometricConstraints',None)
    if cls is None or constraints is None:
        return []
    for constraint in _items(constraints):
        pattern = cls.cast(constraint)
        if pattern and any(created == curve for created in _items(pattern.createdEntities)):
            return _items(pattern.entities)
    return []


def _target_for_entity(entity):
    """Resolve a sketch entity of a SketchedGears object selected before or within the dialog.

    Accepts tagged entities (centre point, master tooth), any curve of a pattern
    copy, any point on such a curve, and a point coincident with an anchor.
    """
    if entity is None:
        return None
    candidates = [entity]
    for name in ('SketchPoint','SketchCurve'):
        cls = getattr(adsk.fusion,name,None)
        if cls:
            typed = cls.cast(entity)
            if typed:
                candidates.append(typed)
    app = adsk.core.Application.get()
    sketch = adsk.fusion.Sketch.cast(app.activeEditObject)
    entity = next((c for c in candidates if getattr(c,'parentSketch',None) is not None),entity)
    parent = getattr(entity,'parentSketch',None)
    native_sketch = getattr(sketch,'nativeObject',None) or sketch
    native_parent = getattr(parent,'nativeObject',None) or parent
    if not sketch or native_parent != native_sketch:
        return None
    available = objects(sketch)
    allowed = {m['prefix'] for m in available}
    prefix = _tag(entity,allowed)
    if prefix:
        return sketch,prefix
    cls = getattr(adsk.fusion,'SketchPoint',None)
    point = cls.cast(entity) if cls else None
    curves = _items(getattr(point,'connectedEntities',None)) if point else [entity]
    for curve in curves:
        prefix = _tag(curve,allowed) or next(
            (found for found in (_tag(seed,allowed) for seed in _pattern_seeds(sketch,curve)) if found),None)
        if prefix:
            return sketch,prefix
    # Accept coincident endpoints when explicitly picking a rack start point.
    if point:
        design = adsk.fusion.Design.cast(app.activeProduct)
        for metadata in available:
            if 'anchorToken' not in metadata:
                continue
            try:
                anchor = resolve(design,sketch,metadata['anchorToken'])
            except ValueError:  # one object with a deleted anchor must not block the others
                continue
            p,a = point.geometry,anchor.geometry
            if (p.x-a.x)**2+(p.y-a.y)**2+(p.z-a.z)**2 <= 1e-12:
                return sketch,metadata['prefix']
    return None


def _selection_target(selections):
    if len(selections) != 1:
        return None
    entity = getattr(selections[0],'entity',selections[0])
    return _target_for_entity(entity)


class Session:
    def __init__(self,command,sketch,design,preferred):
        self.command,self.sketch,self.design = command,sketch,design
        self.handlers = []
        self.entries = {}  # input key -> the command input currently showing it
        self.inputs = {}  # field id -> command input, created once each
        self.loading = False
        self.available = objects(sketch)
        if not self.available:
            raise ValueError('No sketch-local SketchedGears objects in this sketch. Create a new object with this experimental version first.')
        inputs = command.commandInputs
        command.setDialogInitialSize(410,560)
        self.chooser = inputs.addDropDownCommandInput('object',f'Object ({len(self.available)})',adsk.core.DropDownStyles.TextListDropDownStyle)
        self.chooser.tooltip = 'Choose the cogwheel, rack, timing object or internal gear to edit.'
        for i,metadata in enumerate(self.available):
            selected = metadata['prefix'] == preferred if preferred else i == 0
            self.chooser.listItems.add(metadata['name']+' — '+_LABELS[metadata['kind']],selected)
        self.pick = inputs.addSelectionInput('pickObject','Pick Object','Select a centre/start point or tagged SketchedGears geometry')
        for selection_filter in ('SketchPoints','SketchCurves'):
            self.pick.addSelectionFilter(selection_filter)
        self.pick.setSelectionLimits(0,1)
        inputs.addTextBoxCommandInput('localInfo','','Choose an object above or pick its centre/start point in the sketch.\nInputs belong to this sketch.',2,True)
        self.status = inputs.addTextBoxCommandInput('editStatus','','',3,True)
        self.load_fields()
        _connect(command.preSelect,PreSelect(self),self.handlers)
        _connect(command.select,Picked(self),self.handlers)
        _connect(command.inputChanged,InputChanged(self),self.handlers)
        _connect(command.validateInputs,Validate(self),self.handlers)
        _connect(command.execute,Execute(self),self.handlers)
        _connect(command.destroy,Destroy(self),self.handlers)

    def current(self):
        selected = self.chooser.selectedItem
        if not selected:
            raise ValueError('Select an object.')
        return load_object(self.sketch,self.available[selected.index]['prefix'])

    def choose(self,prefix):
        for i,metadata in enumerate(self.available):
            if metadata['prefix'] == prefix:
                self.loading = True
                try:
                    self.chooser.listItems.item(i).isSelected = True
                finally:
                    self.loading = False
                self.load_fields()
                return
        raise ValueError('The selected object is no longer available.')

    def load_fields(self):
        self.loading = True
        try:
            metadata = self.current()
            _,expressions = read_inputs(self.design,self.sketch,metadata)
            timing = metadata['kind'] in TIMING_KINDS
            if timing:
                expressions['module'] = pitch_expression(expressions['module'])
            # Fusion can reject deleting and recreating identical input ids in
            # inputChanged, and a command input's name is read-only. Create each
            # field once (timing objects show Pitch instead of Module as a
            # separate field) and only switch visibility.
            fields = {key:('pitch' if timing and key == 'module' else key) for key in metadata['inputRecords']}
            for field,entry in self.inputs.items():
                entry.isVisible = field in fields.values()
            self.entries = {}
            for key,field in fields.items():
                if field in self.inputs:
                    self.inputs[field].expression = expressions[key]
                else:
                    label,unit = _FIELDS[field]
                    self.inputs[field] = self.command.commandInputs.addValueInput('edit_'+field,label,unit,
                        adsk.core.ValueInput.createByString(expressions[key]))
                    if field == 'pitch':
                        self.inputs[field].tooltip = 'Distance between teeth along the pitch line.'
                    elif field == 'module':
                        self.inputs[field].tooltip = 'Metric gear module.'
                self.entries[key] = self.inputs[field]
            if 'backlash' in self.entries:
                self.entries['backlash'].tooltip = (
                    'TOTAL circular backlash of the gear pair; this cogwheel is thinned by half of it.'
                    if metadata['kind'] in ('spur-gear', 'internal-gear') else 'Tooth thinning for this object.')
            self.validate()
        finally:
            self.loading = False

    def read(self):
        metadata = self.current()
        values,expressions = {},{}
        for key in metadata['inputRecords']:
            entry = self.entries[key]
            unit = _FIELDS[key][1]
            units = self.design.unitsManager
            if not entry.isValidExpression or not is_valid_expression(units,entry.expression,unit):
                raise ValueError('Enter a valid expression for '+entry.name+'.')
            value = evaluate_expression(units,entry.expression,unit)
            expression = units.standardizeExpression(entry.expression,unit) if unit else entry.expression
            if metadata['kind'] in TIMING_KINDS:
                value, expression = timing_input(key, value, expression)
            values[key] = value
            expressions[key] = expression
        shape = build_edited_shape(self.design,self.sketch,metadata,values)
        return metadata,expressions,shape

    def validate(self):
        try:
            metadata,_,shape = self.read()
            if metadata['kind'] == 'rack':
                span = shape.values[shape.name('linear_pitch')]*shape.values[shape.name('teeth')]*10
                text = f'Pattern span: {span:.6g} mm.'
            else:
                text = f"Pitch Diameter: {shape.values[shape.name('pitch')]*10:.6g} mm."
            if shape.name('fillet_limit') in shape.values:
                text += f"\nRoot fillet must be below {shape.values[shape.name('fillet_limit')]*10:.5g} mm."
            if metadata['kind'] == 'timing-cogwheel':
                text += ('\nArcs and straight flanks · Matches Timing Belt'
                         if 'flank_angle' in metadata['inputRecords'] else
                         '\nTrapezoidal · Independent timing profile inputs')
            elif metadata['kind'] == 'timing-belt':
                text += ('\nTwo arcs / two straight flanks · Backing midline pitch'
                         if 'flank_angle' in metadata['inputRecords'] else
                         '\nTrapezoidal · Backing midline pitch')
            self.status.text = text
            return True
        except ValueError as error:
            self.status.text = str(error)
        except Exception:
            self.status.text = 'Could not validate this object. Check the Fusion Text Commands log.'
            _log()
        return False


class PreSelect(adsk.core.SelectionEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        try:
            args.isSelectable = _target_for_entity(args.selection.entity) is not None
        except Exception:
            args.isSelectable = False
            _log()


class Picked(adsk.core.SelectionEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        if self.session.loading:
            return
        try:
            target = _target_for_entity(args.selection.entity)
            if target and target[0] == self.session.sketch:
                self.session.choose(target[1])
                self.session.pick.clearSelection()
        except Exception:
            _log()


class InputChanged(adsk.core.InputChangedEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        if self.session.loading:
            return
        try:
            if args.input and args.input.id == 'object':
                self.session.load_fields()
            elif args.input and args.input.id.startswith('edit_'):
                self.session.validate()
        except Exception:
            _log()


class Validate(adsk.core.ValidateInputsEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        args.areInputsValid = False if self.session.loading else self.session.validate()


class Execute(adsk.core.CommandEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        try:
            metadata,expressions,_ = self.session.read()
            edit_object(self.session.design,self.session.sketch,metadata['prefix'],expressions)
        except Exception as error:
            args.executeFailed = True
            args.executeFailedMessage = str(error)
            _log()


class Destroy(adsk.core.CommandEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        if self.session in _sessions:
            _sessions.remove(self.session)
        for event,handler in self.session.handlers:
            event.remove(handler)
        self.session.handlers.clear()


class Created(adsk.core.CommandCreatedEventHandler):
    def notify(self,args):
        try:
            app = adsk.core.Application.get()
            sketch = adsk.fusion.Sketch.cast(app.activeEditObject)
            design = adsk.fusion.Design.cast(app.activeProduct)
            if not sketch or not design:
                raise ValueError('Start editing a sketch before editing a SketchedGears object.')
            if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
                raise ValueError('Enable Capture Design History to edit a SketchedGears object.')
            active = app.userInterface.activeSelections
            target = _selection_target([active.item(i) for i in range(active.count)])
            preferred = target[1] if target and target[0] == sketch else None
            _sessions.append(Session(args.command,sketch,design,preferred))
        except Exception as error:
            args.command.isOKButtonVisible = False
            args.command.commandInputs.addTextBoxCommandInput('editError','',str(error),4,True)
            _log()


def register(ui,panel):
    definition = ui.commandDefinitions.itemById(COMMAND_ID)
    if not definition:
        definition = ui.commandDefinitions.addButtonDefinition(COMMAND_ID,'Edit Object',
            'Edit a cogwheel, rack, timing belt, timing pulley or internal gear.')
    definition.name = 'Edit Object'
    _connect(definition.commandCreated,Created(),_handlers)
    if not panel.controls.itemById(COMMAND_ID):
        panel.controls.addCommand(definition)


def unregister(ui,panel):
    for session in list(_sessions):
        for event,handler in session.handlers:
            event.remove(handler)
        session.handlers.clear()
    _sessions.clear()
    for event,handler in _handlers:
        event.remove(handler)
    _handlers.clear()
    if panel:
        control = panel.controls.itemById(COMMAND_ID)
        if control:
            control.deleteMe()
    definition = ui.commandDefinitions.itemById(COMMAND_ID)
    if definition:
        definition.deleteMe()
