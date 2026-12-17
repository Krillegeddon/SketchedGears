"""Sketch > Create > Internal Gear command and dialog."""

from .input_expressions import is_valid_expression, evaluate_expression

import traceback
import math

import adsk.core
import adsk.fusion

from .fusion_backend import next_prefix
from .internal_backend import create_internal_gear
from .geometry import MAX_TEETH
from .internal_geometry import MIN_INTERNAL_TEETH as MIN_TEETH
from .internal_geometry import build_internal_gear_from_inputs, minimum_teeth



COMMAND_ID = "SketchedGears_CreateInternalGear"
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
        self.module = inputs.addValueInput("module", "Module", "mm", adsk.core.ValueInput.createByString("1 mm"))
        self.pitch_info = inputs.addTextBoxCommandInput("pitchInfo", "Pitch Diameter", "—", 1, True)
        self.fillet = inputs.addValueInput("fillet", "Root Fillet Radius", "mm", adsk.core.ValueInput.createByString("0.15 mm"))
        self.pressure = inputs.addValueInput("pressure_angle", "Pressure Angle", "deg", adsk.core.ValueInput.createByString("20 deg"))
        self.backlash = inputs.addValueInput("backlash", "Backlash", "mm", adsk.core.ValueInput.createByString("0 mm"))
        self.back_thickness = inputs.addValueInput("back_thickness", "Back Thickness", "mm", adsk.core.ValueInput.createByString("2 mm"))
        self.back_thickness.tooltip = "Radial material thickness outside the tooth roots. Not the extrusion width."
        inputs.addTextBoxCommandInput("fixed", "", "Internal involute · No profile shift · Fitted spline flanks\nMatch Module and Pressure Angle to the pinion.", 3, True)
        self.status = inputs.addTextBoxCommandInput("status", "", "", 3, True)
        self.teeth.tooltip = f"Integer {MIN_TEETH}–{MAX_TEETH}. Inputs are stored in this sketch. Edit via Edit Object."
        self.module.tooltip = "Metric module in mm. Pitch Diameter = Module × Number Of Teeth. Expressions may reference a shared module parameter."
        self.pitch_info.tooltip = "Calculated reference diameter. Controlled by Module and Number Of Teeth."
        self.fillet.tooltip = "Exact radius of the tangent root fillet arc between the root circle and the flank. The dialog shows the largest radius that fits."
        self.pressure.tooltip = "Greater than 0° and less than 45°. Must leave a valid tooth tip and root for this tooth count."
        self.backlash.tooltip = "TOTAL circular backlash of the gear pair: this internal gear is thinned by half of it, like a Cogwheel. Use the same value on the pinion. Zero or greater."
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
        for key, entry, unit in (("teeth", self.teeth, ""), ("module", self.module, "mm"), ("fillet", self.fillet, "mm"),
                                 ("pressure_angle", self.pressure, "deg"), ("backlash", self.backlash, "mm"), ("back_thickness", self.back_thickness, "mm")):
            if not entry.isValidExpression or not is_valid_expression(units,entry.expression, unit):
                raise ValueError(f"Enter a valid expression for {entry.name}.")
            values.append(evaluate_expression(units,entry.expression, unit))
            expressions[key] = entry.expression
        tooth = build_internal_gear_from_inputs(values, prefix=name)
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
                module = evaluate_expression(units,s.module.expression, "mm")
                diameter = teeth * module
                if math.isfinite(diameter) and teeth > 0 and module > 0:
                    s.pitch_info.text = f"{diameter*10:.6g} mm"
            _, values, _, tooth = self.session.read()
            limit = tooth.values[tooth.name("fillet_limit")] * 10
            minimum = minimum_teeth(values[3])
            self.session.status.text = (f"Root fillet must be below {limit:.4g} mm.\n"
                                        f"Tip outside the base circle: at least {minimum} teeth at this pressure angle.\n"
                                        "Mating-pinion interference is not checked.")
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
            create_internal_gear(s.design, s.sketch, center, values, expressions, name=tooth.prefix)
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
                raise ValueError("Start editing a sketch before running Internal Gear.")
            if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
                raise ValueError("Enable Capture Design History before running Internal Gear.")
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
        definition = ui.commandDefinitions.addButtonDefinition(COMMAND_ID,"Internal Gear","Create an internal involute ring gear around a sketch point.")
    definition.name = 'Internal Gear'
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
