"""Ordinary sketch line validation and native aligned dimension lookup."""
import adsk.fusion


def check_line(sketch,line):
    if line.parentSketch!=sketch or abs(line.startSketchPoint.geometry.z)>1e-6 or abs(line.endSketchPoint.geometry.z)>1e-6:
        raise ValueError('Choose a straight line on the active sketch plane.')
    if line.isFixed or (line.startSketchPoint.isFixed and line.endSketchPoint.isFixed):
        raise ValueError('The line is fixed. Release its fixed length/position before linking its length.')
    if line.isReference:
        raise ValueError('A projected/reference line cannot be driven. Choose a locally drawn line.')
    if line.length<=1e-6:raise ValueError('Choose a nonzero-length line.')


def _length_dimension(sketch,line):
    aligned=adsk.fusion.DimensionOrientations.AlignedDimensionOrientation
    for dimension in sketch.sketchDimensions:
        linear=adsk.fusion.SketchLinearDimension.cast(dimension)
        if linear and linear.isDriving:
            a,b=linear.entityOne,linear.entityTwo
            start,end=line.startSketchPoint,line.endSketchPoint
            if (a==start and b==end) or (a==end and b==start):
                if linear.orientation==aligned:return linear
                raise ValueError('Remove the existing horizontal/vertical endpoint dimension first; this command needs an aligned length dimension.')
    return sketch.sketchDimensions.addDistanceDimension(line.startSketchPoint,line.endSketchPoint,
                                                       aligned,line.endSketchPoint.geometry,True)

