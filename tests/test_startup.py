"""Load the actual Fusion entrypoint, including failure paths before run()."""
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import ModuleType,SimpleNamespace
import unittest
from unittest.mock import patch


class StartupTests(unittest.TestCase):
    def load(self,core_missing=False,length_missing=False,length_failure=False,package_unset=False):
        self.calls=[];self.messages=[];self.guard_calls=[]
        core,fusion,adsk=(ModuleType(n) for n in ('adsk.core','adsk.fusion','adsk'))
        adsk.core,adsk.fusion=core,fusion
        for name in ('CommandEventHandler','SelectionEventHandler','ValidateInputsEventHandler','CommandCreatedEventHandler'):
            setattr(core,name,type(name,(),{}))
        event=SimpleNamespace(add=lambda handler:None)
        definition=SimpleNamespace(commandCreated=event,deleteMe=lambda:None)
        self.menu_deleted=False
        self.registered_panels=[]
        def delete_menu():self.menu_deleted=True
        menu=SimpleNamespace(controls=SimpleNamespace(itemById=lambda id:None,addCommand=lambda definition:None),deleteMe=delete_menu)
        self.menu=menu
        self.dropdowns=[]
        def add_dropdown(text,resource,id):
            self.dropdowns.append((text,resource,id))
            return menu
        panel=SimpleNamespace(controls=SimpleNamespace(
            itemById=lambda id:menu if self.dropdowns and id=='SketchedGears_Menu' else None,
            addDropDown=add_dropdown))
        ui=SimpleNamespace(allToolbarPanels=SimpleNamespace(itemById=lambda id:panel),
            commandDefinitions=SimpleNamespace(itemById=lambda id:definition),messageBox=self.messages.append)
        app=SimpleNamespace(userInterface=ui,log=lambda message:None)
        core.Application=SimpleNamespace(get=lambda:app)
        shared=ModuleType('SketchedGears.fusion_backend')
        shared.create_gear=lambda *args:None;shared.next_prefix=lambda *args:'GS0001'
        modules={'adsk':adsk,'adsk.core':core,'adsk.fusion':fusion,
                 'SketchedGears.fusion_backend':None if core_missing else shared}
        guard=ModuleType('SketchedGears.recompute_guard')
        guard.register=lambda app:self.guard_calls.append('register')
        guard.unregister=lambda:self.guard_calls.append('unregister')
        modules['SketchedGears.recompute_guard']=guard
        for name in ('rack_command','belt_command','internal_command','sketch_editor','timing_command','length_command'):
            module=ModuleType('SketchedGears.'+name)
            def register(*args,name=name):
                self.calls.append(name)
                self.registered_panels.append(args[1])
                if name=='length_command' and length_failure:raise RuntimeError('Simulated Fusion registration failure')
            module.register=register
            module.unregister=lambda *args:None
            modules['SketchedGears.'+name]=None if name=='length_command' and length_missing else module
        spec=importlib.util.spec_from_file_location('SketchedGears._startup_under_test',
            Path(__file__).resolve().parents[1]/'SketchedGears'/'SketchedGears.py')
        entry=importlib.util.module_from_spec(spec)
        if package_unset:
            entry.__package__=None
        with patch.dict(sys.modules,modules),patch.object(sys.modules['SketchedGears'], 'recompute_guard', guard, create=True),tempfile.TemporaryDirectory() as folder,patch('tempfile.gettempdir',return_value=folder):
            spec.loader.exec_module(entry)
            entry.run(None)
            path=Path(folder)/'SketchedGears-startup.log'
            saved=path.read_text() if path.exists() else ''
            entry.stop(None)
        return saved

    def test_full_startup_registers_all_commands(self):
        self.assertEqual(self.load(),'')
        self.assertEqual(set(self.calls),{'rack_command','belt_command','internal_command','sketch_editor','timing_command','length_command'})
        self.assertEqual(self.messages,[])
        self.assertEqual(self.guard_calls,['register','unregister'])

    def test_commands_share_submenu_and_stop_removes_it(self):
        self.assertEqual(self.load(),'')
        self.assertEqual(self.dropdowns,[('Sketched Gears','','SketchedGears_Menu')])
        self.assertTrue(all(panel is self.menu for panel in self.registered_panels))
        self.assertTrue(self.menu_deleted)

    def test_fusion_loader_without_explicit_package(self):
        self.assertEqual(self.load(package_unset=True),'')
        self.assertEqual(len(self.calls),6)
        self.assertEqual(self.messages,[])

    def test_missing_length_module_keeps_other_commands_and_writes_error(self):
        saved=self.load(length_missing=True)
        self.assertIn('Length Constraint import/registration',saved)
        self.assertIn('Other SketchedGears commands are available',self.messages[0])
        self.assertEqual(len(self.calls),5)

    def test_failed_length_registration_is_reported_persistently(self):
        saved=self.load(length_failure=True)
        self.assertIn('Simulated Fusion registration failure',saved)
        self.assertIn('Saved log:',self.messages[0])

    def test_core_import_failure_is_caught_before_run(self):
        saved=self.load(core_missing=True)
        self.assertIn('Core imports',saved)
        self.assertIn('fusion_backend',saved)
        self.assertEqual(self.calls,[])
        self.assertEqual(len(self.messages),1)
