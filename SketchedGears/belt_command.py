"""Sketch > Create > Timing Belt command and dialog."""

from .timing_pitch import timing_input, pitch_expression
from .input_expressions import is_valid_expression, evaluate_expression

import traceback
import math

import adsk.core
import adsk.fusion

from .fusion_backend import next_prefix
from .belt_backend import create_belt
from .belt_geometry import MIN_TEETH, MAX_TEETH
from .belt_arc_geometry import build_arc_belt_from_inputs



COMMAND_ID = "SketchedGears_CreateTimingBelt"
PANEL_ID = "SketchCreatePanel"
_handlers = []
_sessions = []


def _connect(event, handler, storage):
    event.add(handler)
    storage.append(handler)


class Session:
    def __init__(self, command, sketch, design, selected):
        self.command = command
        self.sketch = sketch
        self.design = design
        self.selected = selected
        self.handlers = []
        inputs = command.commandInputs
        self.center = inputs.addSelectionInput("center", "Center Point", "Select a point in the active sketch")
        self.center.addSelectionFilter("SketchPoints")
        self.center.setSelectionLimits(1, 1)
        self.teeth = inputs.addValueInput("teeth", "Number Of Teeth", "", adsk.core.ValueInput.createByString("64"))
        self.module = inputs.addValueInput("module", "Pitch", "mm", adsk.core.ValueInput.createByString("5 mm"))
        self.pitch_info = inputs.addTextBoxCommandInput("pitchInfo", "Pitch Diameter", "—", 1, True)
        self.thickness = inputs.addValueInput("thickness", "Thickness", "mm", adsk.core.ValueInput.createByString("2 mm"))
        self.tooth_height = inputs.addValueInput("tooth_height", "Tooth Height", "mm", adsk.core.ValueInput.createByString("1.2 mm"))
        self.flank_angle = inputs.addValueInput("flank_angle", "Flank Angle", "deg", adsk.core.ValueInput.createByString("20 deg"))
        self.thickness.tooltip = "Backing material thickness, excluding teeth. Pitch line is assumed at its midline."
        self.tooth_height.tooltip = "Radial tooth height below the backing inner surface. Must leave a positive tip arc."
        self.flank_angle.tooltip = "Angle between a straight flank and the inward radius at its root. Defaults to 20 degrees."
        inputs.addTextBoxCommandInput("fixed", "Tooth Profile", "Two circular arcs and two straight flanks\nRoot and land each occupy half a tooth pitch.", 2, True)
        self.status = inputs.addTextBoxCommandInput("status", "", "", 3, True)
        self.teeth.tooltip = f"Integer {MIN_TEETH}–{MAX_TEETH}. Sets belt pitch length, not the mating wheel size."
        self.module.tooltip = "Distance between teeth along the pitch line. Match the pulley pitch; default 5 mm."
        self.pitch_info.tooltip = "Diameter at the backing midline in the circular print layout."
        _connect(command.activate, Activate(self), self.handlers)
        _connect(command.preSelect, PreSelect(self), self.handlers)
        _connect(command.validateInputs, Validate(self), self.handlers)
        _connect(command.execute, Execute(self), self.handlers)
        _connect(command.destroy, Destroy(self), self.handlers)

    def read(self):
        name = next_prefix(self.design)
        if self.center.selectionCount != 1:
            raise ValueError("Select one center point in the active sketch.")
        center = adsk.fusion.SketchPoint.cast(self.center.selection(0).entity)
        if not center or center.parentSketch != self.sketch:
            raise ValueError("The center point must belong to the active sketch.")
        if abs(center.geometry.z) > 1e-6:
            raise ValueError("Select a center point on the sketch plane.")
        units = self.design.unitsManager
        values, expressions = [], {}
        for key, entry, unit in (("teeth", self.teeth, ""), ("module", self.module, "mm"),
                                 ("thickness", self.thickness, "mm"), ("tooth_height", self.tooth_height, "mm"),
                                 ("flank_angle", self.flank_angle, "deg")):
            if not entry.isValidExpression or not is_valid_expression(units,entry.expression, unit):
                raise ValueError(f"Enter a valid expression for {entry.name}.")
            value, expression = timing_input(key, evaluate_expression(units,entry.expression, unit), entry.expression)
            values.append(value)
            expressions[key] = expression
        tooth = build_arc_belt_from_inputs(values, prefix=name)
        return center, values, expressions, tooth


class Activate(adsk.core.CommandEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        s = self.session
        if s.selected and s.selected.isValid and s.center.selectionCount == 0:
            s.center.addSelection(s.selected)
        s.selected = None


class PreSelect(adsk.core.SelectionEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        point = adsk.fusion.SketchPoint.cast(args.selection.entity)
        args.isSelectable = bool(point and point.parentSketch == self.session.sketch)


class Validate(adsk.core.ValidateInputsEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        try:
            # Keep the read-only diameter current even before a point is selected.
            s = self.session
            s.pitch_info.text = "—"
            if s.teeth.isValidExpression and s.module.isValidExpression:
                units = s.design.unitsManager
                teeth = evaluate_expression(units,s.teeth.expression, "")
                module = evaluate_expression(units,s.module.expression, "mm") / math.pi
                diameter = teeth * module
                if math.isfinite(diameter) and teeth > 0 and module > 0:
                    s.pitch_info.text = f"{diameter*10:.6g} mm"
            _, values, _, tooth = self.session.read()
            pitch = math.pi*values[1]*10
            length = pitch*values[0]
            self.session.status.text = f"Pitch: {pitch:.6g} mm · Pitch length: {length:.6g} mm.\nBacking midline assumption; TPU fit requires a test print."
            args.areInputsValid = True
        except ValueError as error:
            self.session.status.text = str(error)
            args.areInputsValid = False
        except Exception:
            self.session.status.text = "Could not validate inputs. Check the Fusion Text Commands log."
            adsk.core.Application.get().log(traceback.format_exc())
            args.areInputsValid = False


class Execute(adsk.core.CommandEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        try:
            s = self.session
            center, values, expressions, tooth = s.read()
            create_belt(s.design, s.sketch, center, values, expressions, name=tooth.prefix)
        except Exception as error:
            # Aborts the entire Fusion command transaction, including any user
            # parameters created before an API/solver failure.
            args.executeFailed = True
            args.executeFailedMessage = str(error)
            adsk.core.Application.get().log(traceback.format_exc())


class Destroy(adsk.core.CommandEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        if self.session in _sessions:
            _sessions.remove(self.session)
        self.session.handlers.clear()


class CommandCreated(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            app = adsk.core.Application.get()
            sketch = adsk.fusion.Sketch.cast(app.activeEditObject)
            design = adsk.fusion.Design.cast(app.activeProduct)
            if not sketch or not design:
                raise ValueError("Start editing a sketch before running Timing Belt.")
            if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
                raise ValueError("Enable Capture Design History before running Timing Belt.")
            selected = None
            selections = app.userInterface.activeSelections
            if selections.count == 1:
                candidate = adsk.fusion.SketchPoint.cast(selections.item(0).entity)
                if candidate and candidate.parentSketch == sketch:
                    selected = candidate
            _sessions.append(Session(args.command, sketch, design, selected))
        except Exception as error:
            args.command.isOKButtonVisible = False
            args.command.commandInputs.addTextBoxCommandInput("error", "", str(error), 4, True)
            adsk.core.Application.get().log(traceback.format_exc())



def register(ui,panel):
    definition = ui.commandDefinitions.itemById(COMMAND_ID)
    if not definition:
        definition = ui.commandDefinitions.addButtonDefinition(COMMAND_ID,"Timing Belt","Create a custom trapezoidal timing belt definition and circular print layout.")
    definition.name = 'Timing Belt'
    _connect(definition.commandCreated,CommandCreated(),_handlers)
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
