"""Fusion integration: independent belt and 12T/200T wheels with persistent Extrudes.

Leaves a NEW unsaved document open. Does not certify physical TPU fit.
"""
import math
from pathlib import Path
import sys
import traceback
import adsk.core
import adsk.fusion


def wheel_area(z,c,m,t,h):
    from SketchedGears.belt_geometry import build_timing_wheel
    g=build_timing_wheel(z,c,m,t,h)
    outline=[]
    for i in range(int(z)):
        a=i*2*math.pi/z;ca,sa=math.cos(a),math.sin(a)
        for p in g.points[:-1]:
            x,y=g.xy(p);outline.append((x*ca-y*sa,x*sa+y*ca))
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(outline,outline[1:]+outline[:1]))/2)


def run(context):
    app=adsk.core.Application.get()
    repo=str(Path(__file__).resolve().parents[2]);sys.path.insert(0,repo)
    try:
        from SketchedGears.belt_backend import create_belt
        from SketchedGears.timing_backend import create_timing_wheel
        from SketchedGears.sketch_storage import load_object,read_inputs,edit_object
        from SketchedGears.belt_geometry import TIMING_WHEEL_INPUT_KEYS
        from SketchedGears.belt_arc_geometry import ARC_BELT_INPUT_KEYS as BELT_INPUT_KEYS
        from fusion_checks.BeltSmoke.BeltSmoke import expected_area
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design=adsk.fusion.Design.cast(app.activeProduct)
        design.designType=adsk.fusion.DesignTypes.ParametricDesignType
        comp=design.rootComponent
        def extrude(sketch,loops):
            profiles=[p for p in sketch.profiles if p.profileLoops.count==loops]
            if len(profiles)!=1:raise AssertionError('Unexpected closed profiles: '+sketch.name)
            inp=comp.features.extrudeFeatures.createInput(profiles[0],adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
            distance=adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByString('3 mm'))
            inp.setOneSideExtent(distance,adsk.fusion.ExtentDirections.PositiveExtentDirection)
            return comp.features.extrudeFeatures.add(inp)
        belt=comp.sketches.add(comp.xYConstructionPlane);belt.name='Timing Belt Definition'
        center=belt.sketchPoints.add(adsk.core.Point3D.create(0,0,0));center.isFixed=True
        initial=(64,.2,.2,.12,math.radians(20))
        create_belt(design,belt,center,initial,{},'TimingBelt')
        design.computeAll();belt_ext=extrude(belt,2)
        metadata=load_object(belt,'TimingBelt');wheels=[]
        for z,x in ((12,20),(200,60)):
            sketch=comp.sketches.add(comp.xYConstructionPlane);sketch.name=f'Timing Pulley {z}'
            point=sketch.sketchPoints.add(adsk.core.Point3D.create(x,0,0));point.isFixed=True
            prefix=f'TimingWheel{z}'
            create_timing_wheel(design,sketch,point,(z,.01,.2,.2,.12),{},prefix)
            design.computeAll();feature=extrude(sketch,1)
            wheels.append((sketch,prefix,z,.01,feature))
        for values in (initial,(96,.15,.15,.09,math.radians(25))):
            edit_object(design,belt,'TimingBelt',{
                k:str(v) if k=='teeth' else f'{v} {"rad" if k=="flank_angle" else "cm"}' for k,v in zip(BELT_INPUT_KEYS,values)})
            design.computeAll()
            if not math.isclose(belt_ext.bodies.item(0).volume,.3*expected_area(values),rel_tol=1e-5):
                raise AssertionError('Wrong linked belt Extrude volume.')
            _,m,t,h,_=values
            for sketch,prefix,z,c,feature in wheels:
                own_values=(z,c,m,t,h)
                edit_object(design,sketch,prefix,{k:str(v) if k=='teeth' else f'{v} cm' for k,v in zip(TIMING_WHEEL_INPUT_KEYS,own_values)})
                design.computeAll()
                if feature.healthState!=adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState:
                    raise AssertionError(prefix+': '+feature.errorOrWarningMessage)
                if not math.isclose(feature.bodies.item(0).volume,.3*wheel_area(z,c,m,t,h),rel_tol=1e-5):
                    raise AssertionError('Independent wheel edit failed: '+prefix)
                own,_=read_inputs(design,sketch,load_object(sketch,prefix))
                if own['teeth']!=z:raise AssertionError('Belt tooth count changed a wheel tooth count.')
            if design.userParameters.count!=0:raise AssertionError('Unexpected User Parameters.')
        sketch,prefix,_,_,feature=wheels[0]
        edit_object(design,sketch,prefix,{'teeth':'20','clearance':'0.2 mm','module':'1.5 mm','thickness':'1.5 mm','tooth_height':'0.9 mm'})
        design.computeAll()
        if not math.isclose(feature.bodies.item(0).volume,.3*wheel_area(20,.02,.15,.15,.09),rel_tol=1e-5):
            raise AssertionError('Timing wheel own inputs did not update.')
        app.userInterface.messageBox('Timing checks passed: belt, 12T/200T wheels, independent inputs and Extrudes.\nNew unsaved document remains open.')
    except Exception:
        app.userInterface.messageBox('Timing check failed:\n'+traceback.format_exc())
    finally:
        sys.path.remove(repo)
