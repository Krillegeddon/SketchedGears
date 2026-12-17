"""Menu editor regression tests at the Python/API boundary."""
import importlib.util
from pathlib import Path
import sys
from types import ModuleType,SimpleNamespace
import unittest
from unittest.mock import patch


class Handler:
    pass


class EditorTests(unittest.TestCase):
    def setUp(self):
        adsk,core,fusion = (ModuleType(n) for n in ('adsk','adsk.core','adsk.fusion'))
        adsk.core,adsk.fusion = core,fusion
        for name in ('CustomEventHandler','ActiveSelectionEventHandler','ApplicationCommandEventHandler',
                     'DocumentEventHandler','InputChangedEventHandler','ValidateInputsEventHandler',
                     'CommandEventHandler','CommandCreatedEventHandler','SelectionEventHandler'):
            setattr(core,name,Handler)
        self.sketch = SimpleNamespace(isValid=True)
        self.anchor = SimpleNamespace(geometry=SimpleNamespace(x=1,y=2,z=0))
        self.app = SimpleNamespace(activeEditObject=self.sketch,activeProduct=object(),log=lambda t:None)
        core.Application = SimpleNamespace(get=lambda:self.app)
        fusion.Sketch = SimpleNamespace(cast=lambda value:value)
        fusion.Design = SimpleNamespace(cast=lambda value:value)
        store = ModuleType('SketchedGears.sketch_storage')
        store.ATTRIBUTE_GROUP = 'SketchedGears'
        store.objects = lambda sketch:[{'anchorToken':'token','prefix':'Cog','name':'Cog','kind':'spur-gear'}]
        store.resolve = lambda *a:self.anchor
        for name in ('load_object','read_inputs','build_edited_shape','edit_object'):
            setattr(store,name,lambda *a:None)
        spec = importlib.util.spec_from_file_location('SketchedGears._editor_under_test',
            Path(__file__).resolve().parents[1]/'SketchedGears'/'sketch_editor.py')
        self.editor = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'adsk':adsk,'adsk.core':core,'adsk.fusion':fusion,
                                    'SketchedGears.sketch_storage':store}):
            spec.loader.exec_module(self.editor)






    def make_session(self,arc_belt=False):
        e = self.editor
        from test_local_parameters import calculate
        class Event:
            def add(self,handler):
                pass
            def remove(self,handler):
                pass
        class Entry:
            def __init__(self,name='',expression=''):
                self._name,self.expression = name,expression
                self.isValidExpression = True
                self.isVisible = True
                self.text = ''
            @property
            def name(self):
                # Read-only, like Fusion's CommandInput.name.
                return self._name
            def deleteMe(self):
                raise AssertionError('Switching objects must reuse command inputs.')
        class Items:
            def __init__(self):
                self.items = []
            def add(self,name,selected):
                owner = self
                class Item:
                    def __init__(self):
                        self.index = len(owner.items)
                        self.name = name
                        self._selected = False
                    @property
                    def isSelected(self):
                        return self._selected
                    @isSelected.setter
                    def isSelected(self,value):
                        if value:
                            for other in owner.items:
                                other._selected = False
                        self._selected = value
                item = Item();self.items.append(item);item.isSelected = selected
                return item
            def item(self,index):
                return self.items[index]
        class Chooser:
            def __init__(self):
                self.listItems = Items()
            @property
            def selectedItem(self):
                return next((v for v in self.listItems.items if v.isSelected),None)
        class Inputs:
            def __init__(self):
                self.created = {}
            def addDropDownCommandInput(self,*args):
                self.chooser = Chooser();return self.chooser
            def addSelectionInput(self,*args):
                return SimpleNamespace(addSelectionFilter=lambda s:None,setSelectionLimits=lambda a,b:None,
                                       clearSelection=lambda:None)
            def addTextBoxCommandInput(self,*args):
                return Entry()
            def addValueInput(self,id,name,unit,value):
                if id in self.created:
                    raise AssertionError('Duplicate command input id: '+id)
                entry = Entry(name,value);self.created[id] = entry;return entry
        core = e.adsk.core
        core.ValueInput = SimpleNamespace(createByString=lambda s:s)
        core.DropDownStyles = SimpleNamespace(TextListDropDownStyle=0)
        keys = ['teeth','module','fillet','pressure_angle','backlash']
        metadata = [dict(name='Cog',prefix='Cog',kind='spur-gear',inputRecords={k:{} for k in keys}),
                    dict(name='Rack',prefix='Rack',kind='rack',inputRecords={k:{} for k in keys if k != 'fillet'}),
                    dict(name='Belt',prefix='Belt',kind='timing-belt',inputRecords={k:{} for k in ('teeth','module','thickness','tooth_height')}),
                    dict(name='Ring',prefix='Ring',kind='internal-gear',inputRecords={k:{} for k in keys+['back_thickness']}),
                    dict(name='Wheel',prefix='Wheel',kind='timing-cogwheel',inputRecords={k:{} for k in ('teeth','clearance','module','thickness','tooth_height')}),
                    dict(name='Distance',prefix='TimingDistanceExample',kind='timing-distance-line',inputRecords={k:{} for k in ('module','belt_teeth','wheel_one_teeth','wheel_two_teeth')})]
        if arc_belt:
            metadata[2]['inputRecords']['flank_angle']={}
        e.stored_objects = lambda sketch:metadata
        e.load_object = lambda sketch,prefix:next(m for m in metadata if m['prefix'] == prefix)
        sources = dict(teeth='12',module='1 mm',fillet='0.15 mm',pressure_angle='20 deg',backlash='0 mm',back_thickness='2 mm',thickness='2 mm',tooth_height='1 mm',clearance='0.1 mm',belt_teeth='64',wheel_one_teeth='12',wheel_two_teeth='24',flank_angle='20 deg')
        e.read_inputs = lambda design,sketch,m:({}, {k:sources[k] for k in m['inputRecords']})
        self.values_seen = []
        def build(design,sketch,m,values):
            self.values_seen.append((m['prefix'],values))
            return SimpleNamespace(name=lambda k:m['prefix']+'_'+k,
                values={m['prefix']+'_centre_distance':14.4,m['prefix']+'_teeth':values.get('teeth',0),m['prefix']+'_pitch':values.get('teeth',0)*values.get('module',.1),
                        m['prefix']+'_linear_pitch':3.14159*values.get('module',.1)})
        e.build_edited_shape = build
        design = SimpleNamespace(unitsManager=SimpleNamespace(isValidExpression=lambda s,u:True,
                evaluateExpression=lambda s,u:calculate(s,{}),standardizeExpression=lambda s,u:s))
        command = SimpleNamespace(commandInputs=Inputs(),setDialogInitialSize=lambda w,h:None,
            **{k:Event() for k in ('preSelect','select','inputChanged','validateInputs','execute','destroy')})
        session = e.Session(command,self.sketch,design,None)
        return e,session,command

    def test_dropdown_switches_cogwheel_rack_belt_ring_without_duplicate_input_ids(self):
        e,s,command = self.make_session()
        fillet = s.entries['fillet']
        s.chooser.listItems.item(1).isSelected = True
        e.InputChanged(s).notify(SimpleNamespace(input=SimpleNamespace(id='object')))
        metadata,expressions,_ = s.read()
        self.assertEqual(metadata['prefix'],'Rack')
        self.assertNotIn('fillet',expressions)
        self.assertFalse(fillet.isVisible)
        self.assertIn('Pattern span',s.status.text)
        s.choose('Belt')
        self.assertFalse(fillet.isVisible)
        self.assertIn('thickness',s.read()[1])
        s.choose('Ring');s.choose('Cog');s.choose('Rack');s.choose('Belt')
        # Eight input fields plus Pitch, shown instead of Module for timing objects.
        self.assertEqual(len(command.commandInputs.created),9)
        self.assertIs(s.inputs['fillet'],fillet)

    def test_selecting_rack_point_inside_dialog_changes_object_and_execute_target(self):
        e,s,_ = self.make_session()
        point = SimpleNamespace(parentSketch=self.sketch,attributes=SimpleNamespace(
            itemByName=lambda group,name:None,itemsByGroup=lambda group:[SimpleNamespace(name='Rack',value='rack-start')]))
        e.Picked(s).notify(SimpleNamespace(selection=SimpleNamespace(entity=point)))
        self.assertEqual(s.current()['prefix'],'Rack')
        calls = []
        e.edit_object = lambda *args:calls.append(args)
        args = SimpleNamespace(executeFailed=False)
        e.Execute(s).notify(args)
        self.assertFalse(args.executeFailed)
        self.assertEqual(calls[0][2],'Rack')
        self.assertNotIn('fillet',calls[0][3])


    def test_timing_cogwheel_editor_only_exposes_own_inputs(self):
        _,s,_ = self.make_session()
        s.choose('Belt');s.choose('Wheel')
        self.assertEqual(set(s.read()[1]),{'teeth','clearance','module','thickness','tooth_height'})
        self.assertTrue(s.entries['module'].isVisible)
        self.assertTrue(s.entries['thickness'].isVisible)
        self.assertTrue(s.entries['tooth_height'].isVisible)
        self.assertIn('Independent',s.status.text)

    def test_arc_belt_exposes_flank_angle_and_hides_it_for_other_objects(self):
        import math
        _,s,_=self.make_session(arc_belt=True)
        s.choose('Belt')
        entry=s.entries['flank_angle']
        self.assertEqual(entry.name,'Flank Angle')
        self.assertTrue(entry.isVisible)
        entry.expression='25 deg'
        _,expressions,_=s.read()
        self.assertEqual(expressions['flank_angle'],'25 deg')
        self.assertAlmostEqual(self.values_seen[-1][1]['flank_angle'],math.radians(25))
        self.assertIn('Two arcs',s.status.text)
        s.choose('Wheel')
        self.assertFalse(entry.isVisible)
        self.assertNotIn('flank_angle',s.read()[1])
        s.choose('Belt')
        self.assertIs(s.entries['flank_angle'],entry)
        self.assertTrue(entry.isVisible)

    def test_retired_distance_line_is_not_offered_in_editor(self):
        e,s,_ = self.make_session()
        self.assertNotIn('timing-distance-line', e._LABELS)
        self.assertFalse(any(item['kind'] == 'timing-distance-line' for item in e.objects(self.sketch)))

    def test_registration_only_adds_menu_command_without_global_events_or_graphics(self):
        e = self.editor
        class Event:
            def __init__(self):self.handlers=[]
            def add(self,h):self.handlers.append(h)
            def remove(self,h):self.handlers.remove(h)
        event=Event();deleted=[]
        definition=SimpleNamespace(commandCreated=event,deleteMe=lambda:deleted.append('definition'))
        # No selection/document/custom events exist on this fake UI/Application.
        ui=SimpleNamespace(commandDefinitions=SimpleNamespace(itemById=lambda id:definition))
        added=[]
        control=SimpleNamespace(deleteMe=lambda:deleted.append('control'))
        panel=SimpleNamespace(controls=SimpleNamespace(itemById=lambda id:control if added else None,
                                                       addCommand=lambda d:added.append(d)))
        e.register(ui,panel)
        self.assertEqual(len(event.handlers),1)
        self.assertEqual(added,[definition])
        e.unregister(ui,panel)
        self.assertEqual(event.handlers,[])
        self.assertEqual(deleted,['control','definition'])

    def test_preselection_resolves_tagged_object_without_canvas_graphics(self):
        e=self.editor
        point=SimpleNamespace(parentSketch=self.sketch,attributes=SimpleNamespace(
            itemByName=lambda group,name:None,itemsByGroup=lambda group:[SimpleNamespace(name='Cog',value='center')]))
        self.assertEqual(e._selection_target([SimpleNamespace(entity=point)]),(self.sketch,'Cog'))

    def test_pattern_copies_and_their_points_pick_the_gear(self):
        e = self.editor
        fusion = e.adsk.fusion
        untagged = lambda: SimpleNamespace(itemsByGroup=lambda group: [])
        seed = SimpleNamespace(parentSketch=self.sketch, attributes=SimpleNamespace(
            itemsByGroup=lambda group: [SimpleNamespace(name='Cog', value='tooth-contour')]))
        copy = SimpleNamespace(parentSketch=self.sketch, attributes=untagged())
        stranger = SimpleNamespace(parentSketch=self.sketch, attributes=untagged())
        point = SimpleNamespace(kind='point', parentSketch=self.sketch, attributes=untagged(),
                                connectedEntities=[copy], geometry=SimpleNamespace(x=9, y=9, z=0))
        pattern = SimpleNamespace(kind='pattern', entities=[seed], createdEntities=[copy, copy])
        self.sketch.geometricConstraints = SimpleNamespace(count=2, item=lambda i: [object(), pattern][i])
        fusion.CircularPatternConstraint = SimpleNamespace(
            cast=lambda c: c if getattr(c, 'kind', None) == 'pattern' else None)
        fusion.SketchPoint = SimpleNamespace(cast=lambda c: c if getattr(c, 'kind', None) == 'point' else None)
        try:
            self.assertEqual(e._target_for_entity(copy), (self.sketch, 'Cog'))
            self.assertEqual(e._target_for_entity(point), (self.sketch, 'Cog'))
            self.assertEqual(e._target_for_entity(seed), (self.sketch, 'Cog'))
            self.assertIsNone(e._target_for_entity(stranger))
        finally:
            del fusion.CircularPatternConstraint, fusion.SketchPoint

    def test_pitch_labels_and_conversion_switch_without_changing_gear_module(self):
        import math
        _, s, _ = self.make_session()
        for prefix in ('Belt', 'Wheel'):
            s.choose(prefix)
            self.assertEqual(s.entries['module'].name, 'Pitch')
            # Existing stored module 1 mm is displayed as pitch PI mm.
            self.assertAlmostEqual(self.values_seen[-1][1]['module'], .1)
            s.entries['module'].expression = '5 mm'
            _, expressions, _ = s.read()
            self.assertEqual(expressions['module'], '(5 mm) / PI')
            self.assertAlmostEqual(self.values_seen[-1][1]['module'], .5/math.pi)
        s.choose('Cog')
        self.assertEqual(s.entries['module'].name, 'Module')
        self.assertEqual(s.entries['module'].expression, '1 mm')
        self.assertTrue(s.entries['module'].isVisible)
        self.assertFalse(s.inputs['pitch'].isVisible)
