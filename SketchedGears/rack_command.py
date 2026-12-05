"""Rack command, registered alongside Cogwheel."""

from .input_expressions import is_valid_expression, evaluate_expression

import math
import traceback

import adsk.core
import adsk.fusion

from .fusion_backend import next_prefix

from .rack_backend import create_rack,read_references
from .rack_geometry import build_rack_from_inputs,MIN_RACK_TEETH,MAX_RACK_TEETH
from .selection_flow import next_rack_selection


COMMAND_ID = "SketchedGears_CreateRack"
_handlers = []
_sessions = []


def _connect(event,handler,storage):
    event.add(handler)
    storage.append(handler)


def _direction(vector):
    x,y = vector
    if abs(y) < 1e-6:
        return "right" if x > 0 else "left"
    if abs(x) < 1e-6:
        return "up" if y > 0 else "down"
    return f"{math.degrees(math.atan2(y,x)):.1f}° from sketch X"


class Session:
    def __init__(self,command,sketch,design,preselected):
        self.command,self.sketch,self.design = command,sketch,design
        self.preselected = preselected
        self.handlers = []
        self.restoring_selections = True
        self.handling_input = False
        inputs = command.commandInputs
        self.pitch_line = inputs.addSelectionInput("pitchLine","Pitch Line","Select a straight line in the active sketch")
        self.pitch_line.addSelectionFilter("SketchLines")
        self.start = inputs.addSelectionInput("startPoint","Start Point","Select the first tooth's pitch crossing on the line")
        self.start.addSelectionFilter("SketchPoints")
        self.back = inputs.addSelectionInput("backPoint","Back Point","Select a point on the back side, ahead of or behind the start")
        self.back.addSelectionFilter("SketchPoints")
        for selection in (self.pitch_line,self.start,self.back):
            selection.setSelectionLimits(1,1)
        self.teeth = inputs.addValueInput("teeth","Number Of Teeth","",adsk.core.ValueInput.createByString("10"))
        self.module = inputs.addValueInput("module","Module","mm",adsk.core.ValueInput.createByString("1 mm"))
        self.pressure = inputs.addValueInput("pressure_angle","Pressure Angle","deg",adsk.core.ValueInput.createByString("20 deg"))
        self.backlash = inputs.addValueInput("backlash","Backlash","mm",adsk.core.ValueInput.createByString("0 mm"))
        self.teeth.tooltip = f"Integer {MIN_RACK_TEETH}–{MAX_RACK_TEETH}. The first tooth counts as one."
        self.start.tooltip = "The selected point is where the first rising flank crosses the pitch line. The sharp root extends slightly behind this point."
        self.back.tooltip = "Distance from the line sets the backing. Position along the line chooses travel direction. Teeth face away from this point."
        self.backlash.tooltip = "Tooth thickness reduction along the pitch line for this rack, split equally between its two flanks."
        inputs.addTextBoxCommandInput("instructions","","Sketch-local inputs · Edit via Edit Object\nBack Point chooses travel, backing height and the side opposite the teeth.",3,True)
        self.status = inputs.addTextBoxCommandInput("status","","Select the three references.",4,True)
        _connect(command.activate,Activate(self),self.handlers)
        _connect(command.preSelect,PreSelect(self),self.handlers)
        _connect(command.inputChanged,InputChanged(self),self.handlers)
        _connect(command.validateInputs,Validate(self),self.handlers)
        _connect(command.execute,Execute(self),self.handlers)
        _connect(command.destroy,Destroy(self),self.handlers)

    def focus_missing_selection(self,changed=None):
        fields = {entry.id:entry for entry in (self.pitch_line,self.start,self.back)}
        target = next_rack_selection({key:entry.selectionCount for key,entry in fields.items()},changed)
        if target:
            fields[target].hasFocus = True

    def update_status(self):
        try:
            _,_,_,frame,values,_,rack = self.read()
            pitch = rack.values[rack.name("linear_pitch")]*10
            self.status.text = (f"Travel: {_direction(frame.travel)}. Teeth: {_direction(frame.tooth_side)}.\n"
                f"Pitch: {pitch:.5g} mm · Pattern span: {pitch*values[0]:.5g} mm\n"
                f"Pitch line to back: {frame.back_height*10:.5g} mm\nSharp tooth roots.")
            return True
        except ValueError as error:
            self.status.text = str(error)
        except Exception:
            self.status.text = "Could not validate rack inputs. Check the Fusion Text Commands log."
            adsk.core.Application.get().log(traceback.format_exc())
        return False

    def read(self):
        name = next_prefix(self.design)
        for selection in (self.pitch_line,self.start,self.back):
            if selection.selectionCount != 1:
                raise ValueError("Select Pitch Line, Start Point and Back Point in the active sketch.")
        line = adsk.fusion.SketchLine.cast(self.pitch_line.selection(0).entity)
        start = adsk.fusion.SketchPoint.cast(self.start.selection(0).entity)
        back = adsk.fusion.SketchPoint.cast(self.back.selection(0).entity)
        if not line or not start or not back:
            raise ValueError("Select a sketch line and two sketch points.")
        frame = read_references(self.sketch,line,start,back)
        values,expressions = [],{}
        units = self.design.unitsManager
        for key,entry,unit in (("teeth",self.teeth,""),("module",self.module,"mm"),
                               ("pressure_angle",self.pressure,"deg"),
                               ("backlash",self.backlash,"mm")):
            if not entry.isValidExpression or not is_valid_expression(units,entry.expression,unit):
                raise ValueError("Enter a valid expression for "+entry.name+".")
            values.append(evaluate_expression(units,entry.expression,unit))
            expressions[key] = entry.expression
        rack = build_rack_from_inputs(values,frame.back_height,name)
        return line,start,back,frame,values,expressions,rack


class Activate(adsk.core.CommandEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        s = self.session
        if s.preselected is None:
            return
        preselected = s.preselected
        # Latch before changing selections: nested activate/input events must
        # never clear the user's selections a second time.
        s.preselected = None
        s.restoring_selections = True
        # Classify selections ourselves during activate. Avoid the Preview-only
        # isUseCurrentSelections setting and its automatic assignment of points.
        try:
            for selection in (s.pitch_line,s.start,s.back):
                selection.clearSelection()
            line = next((adsk.fusion.SketchLine.cast(e) for e in preselected if adsk.fusion.SketchLine.cast(e)),None)
            if line and line.isValid and line.parentSketch == s.sketch:
                s.pitch_line.addSelection(line)
                a,b = line.startSketchPoint.geometry,line.endSketchPoint.geometry
                length = math.hypot(b.x-a.x,b.y-a.y)
                for entity in preselected:
                    point = adsk.fusion.SketchPoint.cast(entity)
                    if not point or point.parentSketch != s.sketch or length <= 1e-6:
                        continue
                    p = point.geometry
                    distance = abs((p.x-a.x)*(b.y-a.y)-(p.y-a.y)*(b.x-a.x))/length
                    target = s.start if distance <= 1e-6 else s.back
                    if target.selectionCount == 0:
                        target.addSelection(point)
        except Exception:
            adsk.core.Application.get().log(traceback.format_exc())
        finally:
            s.restoring_selections = False
            s.focus_missing_selection()
            s.update_status()


class PreSelect(adsk.core.SelectionEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        entity = args.selection.entity
        s = self.session
        args.isSelectable = entity.parentSketch == s.sketch
        active = args.activeInput
        if not args.isSelectable or not active or active.id == "pitchLine":
            return
        if s.pitch_line.selectionCount != 1:
            return
        point = adsk.fusion.SketchPoint.cast(entity)
        line = adsk.fusion.SketchLine.cast(s.pitch_line.selection(0).entity)
        if not point or not line:
            args.isSelectable = False
            return
        a,b,p = line.startSketchPoint.geometry,line.endSketchPoint.geometry,point.geometry
        length = math.hypot(b.x-a.x,b.y-a.y)
        if length <= 1e-6 or abs(p.z)>1e-6:
            args.isSelectable = False
            return
        distance = abs((p.x-a.x)*(b.y-a.y)-(p.y-a.y)*(b.x-a.x))/length
        args.isSelectable = distance <= 1e-6 if active.id == "startPoint" else distance > 1e-6


class InputChanged(adsk.core.InputChangedEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        s = self.session
        if s.restoring_selections or s.handling_input or not args.input:
            return
        changed = args.input.id
        # Updating text boxes also fires inputChanged. Exclude output fields and
        # guard reentrancy so focusing Back Point cannot bounce to Pitch Line.
        if changed not in ("pitchLine","startPoint","backPoint","teeth","module","pressure_angle","backlash"):
            return
        s.handling_input = True
        try:
            s.focus_missing_selection(changed)
            s.update_status()
        except Exception:
            adsk.core.Application.get().log(traceback.format_exc())
        finally:
            s.handling_input = False


class Validate(adsk.core.ValidateInputsEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        args.areInputsValid = self.session.update_status()


class Execute(adsk.core.CommandEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        try:
            s = self.session
            line,start,back,_,values,expressions,rack = s.read()
            create_rack(s.design,s.sketch,line,start,back,values,expressions,rack.prefix)
        except Exception as error:
            args.executeFailed = True
            args.executeFailedMessage = str(error)
            adsk.core.Application.get().log(traceback.format_exc())


class Destroy(adsk.core.CommandEventHandler):
    def __init__(self,session):
        super().__init__()
        self.session = session

    def notify(self,args):
        if self.session in _sessions:
            _sessions.remove(self.session)
        self.session.handlers.clear()


class Created(adsk.core.CommandCreatedEventHandler):
    def notify(self,args):
        try:
            app = adsk.core.Application.get()
            sketch = adsk.fusion.Sketch.cast(app.activeEditObject)
            design = adsk.fusion.Design.cast(app.activeProduct)
            if not sketch or not design:
                raise ValueError("Start editing a sketch before running Rack.")
            if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
                raise ValueError("Enable Capture Design History before running Rack.")
            selected = [selection.entity for selection in app.userInterface.activeSelections]
            _sessions.append(Session(args.command,sketch,design,selected))
        except Exception as error:
            args.command.isOKButtonVisible = False
            args.command.commandInputs.addTextBoxCommandInput("error","",str(error),4,True)
            adsk.core.Application.get().log(traceback.format_exc())


def register(ui,panel):
    definition = ui.commandDefinitions.itemById(COMMAND_ID)
    if not definition:
        definition = ui.commandDefinitions.addButtonDefinition(COMMAND_ID,"Rack","Create a parametric rack from a pitch line, start point and back point.")
    definition.name = 'Rack'
    _connect(definition.commandCreated,Created(),_handlers)
    if not panel.controls.itemById(COMMAND_ID):
        panel.controls.addCommand(definition)


def unregister(ui,panel):
    if panel:
        control = panel.controls.itemById(COMMAND_ID)
        if control:
            control.deleteMe()
    definition = ui.commandDefinitions.itemById(COMMAND_ID)
    if definition:
        definition.deleteMe()
    _sessions.clear()
    _handlers.clear()
