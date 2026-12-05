"""Length Constraint: four inputs, one normal sketch length expression."""
import traceback
import adsk.core
import adsk.fusion
from .input_expressions import is_valid_expression, evaluate_expression
from .length_geometry import INPUT_KEYS, centre_distance
from .length_backend import constrain_length
from .line_dimension import check_line

COMMAND_ID = 'SketchedGears_LengthConstraint'
BELT_ID = 'SketchedGears_CreateTimingBelt'
_handlers = []
_sessions = []


def connect(event, handler, storage):
    event.add(handler)
    storage.append(handler)


def log():
    adsk.core.Application.get().log(traceback.format_exc())


class Session:
    def __init__(self, command, sketch, design, selected):
        self.command, self.sketch, self.design, self.selected = command, sketch, design, selected
        self.handlers = []
        command.setDialogInitialSize(450, 480)
        inputs = command.commandInputs
        self.line = inputs.addSelectionInput('line', 'Line', 'Select a locally drawn line to dimension')
        self.line.addSelectionFilter('SketchLines')
        self.line.setSelectionLimits(1, 1)
        self.entries = {}
        for key, label, unit, default in (
                ('pitch', 'Pitch', 'mm', '5 mm'),
                ('belt_teeth', 'Belt Number Of Teeth', '', '64'),
                ('wheel_one_teeth', 'Pulley 1 Number Of Teeth', '', '12'),
                ('wheel_two_teeth', 'Pulley 2 Number Of Teeth', '', '24'),
                ('adjustment', 'Length Adjustment', 'mm', '0 mm')):
            self.entries[key] = inputs.addValueInput(key, label, unit, adsk.core.ValueInput.createByString(default))
        self.entries['adjustment'].tooltip = 'Added to the centre distance. Negative reduces distance for more slack; positive increases distance. Accepts User Parameter expressions.'
        inputs.addTextBoxCommandInput('model', '',
            'Approximate centre distance for an open belt around two pulleys.\n'
            'Use shared User Parameters to keep the length linked to your design.\n'
            'Negative adjustment: closer / more slack. Positive: farther apart.\n'
            'No automatic allowance for stretch or pretension.', 4, True)
        self.status = inputs.addTextBoxCommandInput('status', '', 'Select a line and enter pitch and tooth counts.', 3, True)
        for event, handler in ((command.activate, Activate(self)), (command.preSelect, PreSelect(self)),
                               (command.inputChanged, Changed(self)), (command.validateInputs, Validate(self)),
                               (command.execute, Execute(self)), (command.destroy, Destroy(self))):
            connect(event, handler, self.handlers)

    def read(self):
        if self.line.selectionCount != 1:
            raise ValueError('Select a line in the active sketch.')
        line = adsk.fusion.SketchLine.cast(self.line.selection(0).entity)
        if line is None:
            raise ValueError('Select a straight sketch line.')
        check_line(self.sketch, line)
        values, expressions = [], {}
        units = self.design.unitsManager
        for key in (*INPUT_KEYS, 'adjustment'):
            entry = self.entries[key]
            unit = 'mm' if key in ('pitch', 'adjustment') else ''
            if not entry.isValidExpression or not is_valid_expression(units, entry.expression, unit):
                raise ValueError('Enter a valid expression for '+entry.name+'.')
            values.append(evaluate_expression(units, entry.expression, unit))
            expressions[key] = entry.expression
        return line, values, expressions, centre_distance(values)

    def validate(self):
        try:
            _, _, _, result = self.read()
            self.status.text = f'Approximate Centre Distance: {result*10:.6g} mm\nThe formula is stored directly in the line length dimension.'
            return True
        except ValueError as error:
            self.status.text = str(error)
        except Exception:
            self.status.text = 'Could not validate the length. Check Text Commands.'
            log()
        return False


class Activate(adsk.core.CommandEventHandler):
    def __init__(self, session): super().__init__(); self.s = session
    def notify(self, args):
        selected, self.s.selected = self.s.selected, None
        if selected and selected.isValid and self.s.line.selectionCount == 0:
            self.s.line.addSelection(selected)
        self.s.validate()


class PreSelect(adsk.core.SelectionEventHandler):
    def __init__(self, session): super().__init__(); self.s = session
    def notify(self, args):
        line = adsk.fusion.SketchLine.cast(args.selection.entity)
        args.isSelectable = bool(line and line.parentSketch == self.s.sketch and not line.isReference)


class Changed(adsk.core.InputChangedEventHandler):
    def __init__(self, session): super().__init__(); self.s = session
    def notify(self, args): self.s.validate()


class Validate(adsk.core.ValidateInputsEventHandler):
    def __init__(self, session): super().__init__(); self.s = session
    def notify(self, args): args.areInputsValid = self.s.validate()


class Execute(adsk.core.CommandEventHandler):
    def __init__(self, session): super().__init__(); self.s = session
    def notify(self, args):
        try:
            line, values, expressions, _ = self.s.read()
            constrain_length(self.s.design, self.s.sketch, line, values, expressions)
        except Exception as error:
            args.executeFailed = True
            args.executeFailedMessage = str(error)
            log()


class Destroy(adsk.core.CommandEventHandler):
    def __init__(self, session): super().__init__(); self.s = session
    def notify(self, args):
        if self.s in _sessions:
            _sessions.remove(self.s)
        self.s.handlers.clear()


class Created(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            app = adsk.core.Application.get()
            sketch = adsk.fusion.Sketch.cast(app.activeEditObject)
            design = adsk.fusion.Design.cast(app.activeProduct)
            if sketch is None or design is None:
                raise ValueError('Start editing a sketch before using Length Constraint.')
            if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
                raise ValueError('Enable Capture Design History first.')
            active = app.userInterface.activeSelections
            selected = adsk.fusion.SketchLine.cast(active.item(0).entity) if active.count == 1 else None
            if selected and selected.parentSketch != sketch:
                selected = None
            _sessions.append(Session(args.command, sketch, design, selected))
        except Exception as error:
            args.command.isOKButtonVisible = False
            args.command.commandInputs.addTextBoxCommandInput('error', '', str(error), 4, True)
            log()


def register(ui, panel):
    definition = ui.commandDefinitions.itemById(COMMAND_ID)
    if not definition:
        definition = ui.commandDefinitions.addButtonDefinition(COMMAND_ID, 'Length Constraint',
            'Set an ordinary line length dimension from pitch and belt/pulley tooth counts.')
    connect(definition.commandCreated, Created(), _handlers)
    # Reinsert to correct an existing control's position after upgrading.
    existing = panel.controls.itemById(COMMAND_ID)
    if existing:
        existing.deleteMe()
    panel.controls.addCommand(definition, BELT_ID, False)


def unregister(ui, panel):
    if panel:
        control = panel.controls.itemById(COMMAND_ID)
        if control:
            control.deleteMe()
    definition = ui.commandDefinitions.itemById(COMMAND_ID)
    if definition:
        definition.deleteMe()
    _sessions.clear()
    _handlers.clear()
