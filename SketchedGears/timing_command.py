"""Timing Pulley: centre + independent timing profile inputs."""
from .timing_pitch import timing_input, pitch_expression
from .input_expressions import is_valid_expression, evaluate_expression

import traceback
import adsk.core
import adsk.fusion
from .fusion_backend import next_prefix

from .timing_backend import create_timing_wheel
from .pulley_geometry import build_pulley_from_inputs,PULLEY_INPUT_KEYS

COMMAND_ID = 'SketchedGears_CreateTimingCogwheel'
_handlers = []
_sessions = []


def connect(event,handler,storage):
    event.add(handler);storage.append(handler)


def log():
    adsk.core.Application.get().log(traceback.format_exc())


class Session:
    def __init__(self,command,sketch,design,selected):
        self.command,self.sketch,self.design,self.selected = command,sketch,design,selected
        self.handlers = []
        inputs = command.commandInputs
        command.setDialogInitialSize(410,520)
        self.center = inputs.addSelectionInput('center','Center Point','Select the timing pulley centre in the active sketch')
        self.center.addSelectionFilter('SketchPoints');self.center.setSelectionLimits(1,1)
        self.entries = {}
        for key,label,unit,default in (
                ('teeth','Number Of Teeth','','12'),
                ('module','Pitch','mm','5 mm'),
                ('thickness','Belt Thickness','mm','2 mm'),
                ('tooth_height','Tooth Height','mm','1.2 mm'),
                ('flank_angle','Flank Angle','deg','20 deg'),
                ('clearance','Clearance','mm','0.1 mm')):
            self.entries[key] = inputs.addValueInput(key,label,unit,adsk.core.ValueInput.createByString(default))
        self.entries['thickness'].tooltip = 'Backing thickness, excluding teeth. Match the belt: half this value offsets the wheel lands below the pitch circle.'
        self.entries['flank_angle'].tooltip = "The belt's Flank Angle: angle between a straight belt flank and the inward radius at its root."
        self.entries['clearance'].tooltip = 'Radial clearance plus per-side groove widening on the pitch line.'
        inputs.addTextBoxCommandInput('profile','','Arcs and straight flanks · Matches Timing Belt.\nMatch Pitch, Belt Thickness, Tooth Height and Flank Angle to your belt. User Parameter expressions are supported.',3,True)
        self.status = inputs.addTextBoxCommandInput('status','','',4,True)
        connect(command.activate,Activate(self),self.handlers)
        connect(command.preSelect,PreSelect(self),self.handlers)
        connect(command.validateInputs,Validate(self),self.handlers)
        connect(command.inputChanged,Changed(self),self.handlers)
        connect(command.execute,Execute(self),self.handlers)
        connect(command.destroy,Destroy(self),self.handlers)

    def read(self):
        name = next_prefix(self.design)
        if self.center.selectionCount != 1:
            raise ValueError('Select a centre point in the active sketch.')
        center = adsk.fusion.SketchPoint.cast(self.center.selection(0).entity)
        if not center or center.parentSketch != self.sketch or abs(center.geometry.z)>1e-6:
            raise ValueError('Select a centre point on the active sketch plane.')
        values,expressions = [],{}
        for key in PULLEY_INPUT_KEYS:
            entry = self.entries[key]
            unit = {'teeth':'','flank_angle':'deg'}.get(key,'mm')
            if not entry.isValidExpression or not is_valid_expression(self.design.unitsManager,entry.expression,unit):
                raise ValueError('Enter a valid expression for '+entry.name+'.')
            value, expression = timing_input(key, evaluate_expression(self.design.unitsManager,entry.expression,unit), entry.expression)
            values.append(value)
            expressions[key] = expression
        shape = build_pulley_from_inputs(values,prefix=name)
        return center,values,expressions,shape

    def validate(self):
        try:
            _,_,_,shape = self.read()
            self.status.text = (f"Pitch: {shape.values[shape.name('linear_pitch')]*10:.6g} mm\n"
                f"Pitch Diameter: {shape.values[shape.name('pitch')]*10:.6g} mm")
            return True
        except ValueError as error:
            self.status.text = str(error)
        except Exception:
            self.status.text = 'Could not validate timing pulley. Check the Fusion log.';log()
        return False


class Activate(adsk.core.CommandEventHandler):
    def __init__(self,s):super().__init__();self.s=s
    def notify(self,args):
        if self.s.selected and self.s.selected.isValid and self.s.center.selectionCount == 0:
            self.s.center.addSelection(self.s.selected)
        self.s.selected = None


class PreSelect(adsk.core.SelectionEventHandler):
    def __init__(self,s):super().__init__();self.s=s
    def notify(self,args):
        p = adsk.fusion.SketchPoint.cast(args.selection.entity)
        args.isSelectable = bool(p and p.parentSketch == self.s.sketch)


class Validate(adsk.core.ValidateInputsEventHandler):
    def __init__(self,s):super().__init__();self.s=s
    def notify(self,args):args.areInputsValid=self.s.validate()


class Changed(adsk.core.InputChangedEventHandler):
    def __init__(self,s):super().__init__();self.s=s
    def notify(self,args):
        if args.input and args.input.id in ('module','thickness','tooth_height','flank_angle','teeth','clearance','center','name'):
            self.s.validate()


class Execute(adsk.core.CommandEventHandler):
    def __init__(self,s):super().__init__();self.s=s
    def notify(self,args):
        try:
            center,values,expressions,shape = self.s.read()
            create_timing_wheel(self.s.design,self.s.sketch,center,values,expressions,shape.prefix)
        except Exception as error:
            args.executeFailed=True;args.executeFailedMessage=str(error);log()


class Destroy(adsk.core.CommandEventHandler):
    def __init__(self,s):super().__init__();self.s=s
    def notify(self,args):
        if self.s in _sessions:_sessions.remove(self.s)
        self.s.handlers.clear()


class Created(adsk.core.CommandCreatedEventHandler):
    def notify(self,args):
        try:
            app=adsk.core.Application.get()
            sketch=adsk.fusion.Sketch.cast(app.activeEditObject);design=adsk.fusion.Design.cast(app.activeProduct)
            if not sketch or not design:
                raise ValueError('Start editing a sketch before creating a Timing Pulley.')
            if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
                raise ValueError('Enable Capture Design History first.')
            active=app.userInterface.activeSelections
            selected=adsk.fusion.SketchPoint.cast(active.item(0).entity) if active.count==1 else None
            if selected and selected.parentSketch != sketch:selected=None
            _sessions.append(Session(args.command,sketch,design,selected))
        except Exception as error:
            args.command.isOKButtonVisible=False
            args.command.commandInputs.addTextBoxCommandInput('error','',str(error),4,True);log()


def register(ui,panel):
    definition=ui.commandDefinitions.itemById(COMMAND_ID)
    if not definition:
        definition=ui.commandDefinitions.addButtonDefinition(COMMAND_ID,'Timing Pulley','Create a standalone timing pulley that matches a Timing Belt.')
    definition.name = 'Timing Pulley'
    connect(definition.commandCreated,Created(),_handlers)
    if not panel.controls.itemById(COMMAND_ID):panel.controls.addCommand(definition)


def unregister(ui,panel):
    if panel:
        control=panel.controls.itemById(COMMAND_ID)
        if control:control.deleteMe()
    definition=ui.commandDefinitions.itemById(COMMAND_ID)
    if definition:definition.deleteMe()
    _sessions.clear();_handlers.clear()
