"""Fusion entry points and the Sketch > Create > SketchedGears command."""

import traceback
import math

import adsk.core
import adsk.fusion

# Keep module-import failures inside our own persistent diagnostics. Fusion can
# otherwise show a transient error before run() has a chance to report it.
_core_import_error = None
_length_command = None
_recompute_guard = None
try:
    from .input_expressions import is_valid_expression, evaluate_expression
    from .fusion_backend import create_gear, next_prefix
    from .geometry import build_tooth_from_inputs, MIN_TEETH, MAX_TEETH

    from . import rack_command
    from . import belt_command
    from . import internal_command
    from . import sketch_editor
    from . import timing_command
except Exception:
    _core_import_error = traceback.format_exc()
    try:
        # Deployment diagnostics: what Python actually finds in the add-in folder.
        from pathlib import Path as _Path
        _rows = []
        for _file in sorted(_Path(__file__).resolve().parent.glob('*.py')):
            _data = _file.read_bytes()
            _rows.append(f'  {_file.name}: {len(_data)} bytes' + (' — CONTAINS NULL BYTES' if b'\0' in _data else ''))
        _core_import_error += f'\nPython files in {_Path(__file__).resolve().parent}:\n' + '\n'.join(_rows)
    except Exception:
        _core_import_error += '\nCould not list the add-in folder:\n' + traceback.format_exc()


COMMAND_ID = "SketchedGears_Create"
PANEL_ID = "SketchCreatePanel"
MENU_ID = "SketchedGears_Menu"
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
        self.teeth = inputs.addValueInput("teeth", "Number Of Teeth", "", adsk.core.ValueInput.createByString("24"))
        self.module = inputs.addValueInput("module", "Module", "mm", adsk.core.ValueInput.createByString("1 mm"))
        self.pitch_info = inputs.addTextBoxCommandInput("pitchInfo", "Pitch Diameter", "—", 1, True)
        self.fillet = inputs.addValueInput("fillet", "Root Fillet Radius", "mm", adsk.core.ValueInput.createByString("0.15 mm"))
        self.pressure = inputs.addValueInput("pressure_angle", "Pressure Angle", "deg", adsk.core.ValueInput.createByString("20 deg"))
        self.backlash = inputs.addValueInput("backlash", "Backlash", "mm", adsk.core.ValueInput.createByString("0 mm"))
        inputs.addTextBoxCommandInput("fixed", "", "Sketch-local inputs · Edit via Edit Object\nBacklash = total for the gear pair (each gear thinned by half).", 2, True)
        self.status = inputs.addTextBoxCommandInput("status", "", "", 3, True)
        self.teeth.tooltip = f"Integer {MIN_TEETH}–{MAX_TEETH}. Inputs are stored in this sketch. Edit via Edit Object."
        self.module.tooltip = "Metric module in mm. Pitch Diameter = Module × Number Of Teeth. Expressions may reference a shared module parameter."
        self.pitch_info.tooltip = "Calculated reference diameter. Controlled by Module and Number Of Teeth."
        self.fillet.tooltip = "Exact radius of the tangent root fillet arc between the root circle and the flank. Must fit the tooth space."
        self.pressure.tooltip = "Greater than 0° and less than 45°. Must leave a valid tooth tip and root for this tooth count."
        self.backlash.tooltip = "TOTAL circular backlash of the gear pair. Each gear is thinned by half of this value along the pitch circle, split equally between both flanks. Use the same value (or a shared parameter) on both gears. Zero or greater."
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
                                 ("pressure_angle", self.pressure, "deg"), ("backlash", self.backlash, "mm")):
            if not entry.isValidExpression or not is_valid_expression(units,entry.expression, unit):
                raise ValueError(f"Enter a valid expression for {entry.name}.")
            values.append(evaluate_expression(units,entry.expression, unit))
            expressions[key] = entry.expression
        tooth = build_tooth_from_inputs(values, prefix=name)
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
            self.session.status.text = f"Root fillet must be below {limit:.4g} mm.\nArc root and fillet, involute fitted spline per flank."
            if values[0] < 2 / math.sin(values[3])**2:
                self.session.status.text += "\nLow tooth count: generated undercut is not modelled."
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
            create_gear(s.design, s.sketch, center, values, expressions, name=tooth.prefix)
        except Exception as error:
            # Aborts the entire Fusion command transaction, including any user
            # parameters created before an API/solver failure.
            args.executeFailed = True
            message = str(error)
            adsk.core.Application.get().log(traceback.format_exc())
            if message.startswith("Cogwheel — "):
                # A Fusion build failure (not an input error): rebuild in
                # temporary sketches to find the real cause. Rolled back too.
                try:
                    from .cogwheel_diagnostics import diagnose
                    summary, path = diagnose(s.design, s.sketch, values, error)
                    message += "\n\n" + "\n".join(summary)
                    if path:
                        message += f"\n\nPlease send this report: {path}"
                except Exception:
                    adsk.core.Application.get().log(traceback.format_exc())
            args.executeFailedMessage = message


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
                raise ValueError("Start editing a sketch before running SketchedGears.")
            if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
                raise ValueError("Enable Capture Design History before running SketchedGears.")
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


def _report_startup_error(app,stage,details,partial=False):
    """A modal message plus a persistent log, even for module import failures."""
    import tempfile
    from pathlib import Path
    from datetime import datetime
    message = "SketchedGears startup error — " + stage + "\n\n" + details
    if partial:
        message = "Timing Distance Line could not start. Other SketchedGears commands are available.\n\n" + message
    try:
        path = Path(tempfile.gettempdir()) / 'SketchedGears-startup.log'
        with path.open('a',encoding='utf-8') as stream:
            stream.write("\n" + datetime.now().isoformat(timespec='seconds') + "\n" + message + "\n")
        message += "\n\nSaved log: " + str(path)
    except Exception:
        message += "\n\nThe startup log could not be saved."
    try:
        app.log(message)
    except Exception:
        pass
    app.userInterface.messageBox(message)


def run(context):
    global _length_command, _recompute_guard
    app = adsk.core.Application.get()
    if _core_import_error:
        _report_startup_error(app,'Core imports',_core_import_error)
        return
    try:
        ui = app.userInterface
        panel = ui.allToolbarPanels.itemById(PANEL_ID)
        if not panel:
            raise RuntimeError("Fusion's Sketch Create panel could not be found.")
        menu = panel.controls.itemById(MENU_ID)
        if not menu:
            menu = panel.controls.addDropDown('Sketched Gears','',MENU_ID)
        if not menu:
            raise RuntimeError('Fusion could not create the Sketched Gears submenu.')
        panel = menu
        # Remove the retired command from an earlier installation in this session.
        retired = 'SketchedGears_TimingDistanceLine'
        control = panel.controls.itemById(retired)
        if control:
            control.deleteMe()
        old_definition = ui.commandDefinitions.itemById(retired)
        if old_definition:
            old_definition.deleteMe()
        definition = ui.commandDefinitions.itemById(COMMAND_ID)
        if not definition:
            definition = ui.commandDefinitions.addButtonDefinition(COMMAND_ID, "Cogwheel", "Create a parametric metric cogwheel around a sketch point.")
        definition.name = "Cogwheel"
        _connect(definition.commandCreated, CommandCreated(), _handlers)
        if not panel.controls.itemById(COMMAND_ID):
            panel.controls.addCommand(definition)
        rack_command.register(ui,panel)
        belt_command.register(ui,panel)
        timing_command.register(ui,panel)
        internal_command.register(ui,panel)
        sketch_editor.register(ui,panel)
    except Exception:
        _report_startup_error(app,'Command registration',traceback.format_exc())
        return
    try:
        from . import length_command
        _length_command = length_command
        _length_command.register(ui,panel)
    except Exception:
        details = traceback.format_exc()
        if _length_command:
            try:
                _length_command.unregister(ui,panel)
            except Exception:
                pass
        _length_command = None
        _report_startup_error(app,'Length Constraint import/registration',details,partial=True)
    try:
        from . import recompute_guard
        _recompute_guard = recompute_guard
        _recompute_guard.register(app)
    except Exception:
        _report_startup_error(app,'Automatic recompute recovery',traceback.format_exc())



def stop(context):
    global _length_command, _recompute_guard
    if _recompute_guard is not None:
        _recompute_guard.unregister()
        _recompute_guard = None
    if _core_import_error:
        return
    ui = adsk.core.Application.get().userInterface
    panel = ui.allToolbarPanels.itemById(PANEL_ID)
    panel = panel.controls.itemById(MENU_ID) if panel else None
    if _length_command:
        _length_command.unregister(ui,panel)
        _length_command = None
    sketch_editor.unregister(ui,panel)
    internal_command.unregister(ui,panel)
    timing_command.unregister(ui,panel)
    belt_command.unregister(ui,panel)
    rack_command.unregister(ui,panel)
    if panel:
        control = panel.controls.itemById(COMMAND_ID)
        if control:
            control.deleteMe()
    definition = ui.commandDefinitions.itemById(COMMAND_ID)
    if definition:
        definition.deleteMe()
    if panel:
        panel.deleteMe()
    _sessions.clear()
    _handlers.clear()
