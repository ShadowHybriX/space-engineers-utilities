import bpy
import os

from mathutils              import Matrix
from bpy.types              import Operator
from bpy.props              import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty

from .seut_hkt_core         import scale_hkt
from ..seut_utils           import fix_and_show_subparts


def rescale_collection_hkt(col, factor) -> str:
    """Scales a collision collection's external HKT and points the collection at the new file.
    The factor is always relative to the original file, so repeating it never compounds."""

    source = col.get('seut_hkt_source')
    current = bpy.path.abspath(col.seut.hkt_file)
    # A newly picked file becomes the new original
    if source is None or col.get('seut_hkt_output') != current:
        source = current

    if not bpy.data.filepath:
        raise ValueError("Save the .blend file first, the rescaled HKT is saved next to it")

    stem = os.path.splitext(os.path.basename(source))[0]
    folder = os.path.dirname(bpy.data.filepath)
    target, number = os.path.join(folder, f"{stem}_scaled.hkt"), 1
    while os.path.exists(target):
        number += 1
        target = os.path.join(folder, f"{stem}_scaled_{number}.hkt")

    with open(source, 'rb') as file:
        result = scale_hkt(file.read(), tuple(factor))
    with open(target, 'xb') as file:
        file.write(result)

    col.seut.hkt_file = target
    col['seut_hkt_source'] = source
    col['seut_hkt_output'] = target
    col['seut_hkt_factor'] = list(factor)
    return target


def scale_keyframes(obj, factor, done):
    """Scales the location and scale animation of a root object, so keyframes don't undo the resize"""

    animation = obj.animation_data
    if animation is None or animation.action is None:
        return

    for layer in animation.action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(animation.action_slot) if animation.action_slot else None
            for curve in (bag.fcurves if bag else []):
                key = (animation.action.name, animation.action_slot.identifier, curve.data_path, curve.array_index)
                if curve.data_path not in ('location', 'scale') or key in done:
                    continue
                done.add(key)
                for point in curve.keyframe_points:
                    point.co.y *= factor
                    point.handle_left.y *= factor
                    point.handle_right.y *= factor
                curve.update()


class SEUT_OT_QuickTools_HKT_Rescale(Operator):
    """Rescales the external HKT file of the active collision collection. The original file is not changed"""
    bl_idname = "quicktools.rescale_hkt"
    bl_label = "Rescale HKT"
    bl_options = {'REGISTER', 'UNDO'}

    scale: FloatVectorProperty(name="Size vs. original", size=3, default=(1.0, 1.0, 1.0), min=0.001, precision=4)


    @classmethod
    def poll(cls, context):
        col = context.view_layer.active_layer_collection.collection
        return col.seut.col_type == 'hkt' and col.seut.hkt_file != ""


    def invoke(self, context, event):
        col = context.view_layer.active_layer_collection.collection
        factor = context.scene.get('seut_smart_scale', 1.0)
        self.scale = (factor, factor, factor)
        if col.get('seut_hkt_output') == bpy.path.abspath(col.seut.hkt_file) and factor == 1.0:
            self.scale = col['seut_hkt_factor']
        return context.window_manager.invoke_props_dialog(self)


    def execute(self, context):
        col = context.view_layer.active_layer_collection.collection
        try:
            target = rescale_collection_hkt(col, self.scale)
        except (OSError, ValueError) as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}

        self.report({'INFO'}, f"Collision now uses {target}")
        return {'FINISHED'}


class SEUT_OT_QuickTools_SmartScale(Operator):
    """Scales models about the block centre, keeping every part in proportion"""
    bl_idname = "quicktools.smart_scale"
    bl_label = "Smart Scale"
    bl_options = {'REGISTER', 'UNDO'}

    preset: EnumProperty(
        name="Preset",
        items=(('0.2', 'Large to Small (0.2x)', ''), ('5.0', 'Small to Large (5x)', ''), ('custom', 'Custom', '')),
        default='custom'
    )
    factor: FloatProperty(name="Factor", default=1.0, min=0.001, precision=4)
    all_scenes: BoolProperty(name="All SEUT scenes (incl. subparts)", default=True)
    collision: BoolProperty(name="Rescale external HKT files", default=True)


    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'preset')
        if self.preset == 'custom':
            layout.prop(self, 'factor')
        layout.prop(self, 'all_scenes')
        layout.prop(self, 'collision')


    def execute(self, context):
        factor = self.factor if self.preset == 'custom' else float(self.preset)
        scenes = [s for s in bpy.data.scenes if 'SEUT' in s.view_layers] if self.all_scenes else [context.scene]
        matrix = Matrix.Scale(factor, 4)
        done, curves, problems = set(), set(), []

        for scene in scenes:
            for obj in scene.objects:
                # Children follow their parents, so only the roots are touched
                if obj.parent is None and obj not in done:
                    done.add(obj)
                    obj.matrix_basis = matrix @ obj.matrix_basis
                    scale_keyframes(obj, factor, curves)

            total = scene.get('seut_smart_scale', 1.0) * factor
            scene['seut_smart_scale'] = total

            if not self.collision:
                continue
            for col in scene.collection.children_recursive:
                if col.seut.col_type == 'hkt' and col.seut.hkt_file:
                    try:
                        rescale_collection_hkt(col, (total, total, total))
                    except (OSError, ValueError) as error:
                        problems.append(f"{col.name}: {error}")

        current = context.window.scene
        for scene in scenes:
            context.window.scene = scene
            if scene.seut.linkSubpartInstances:
                fix_and_show_subparts(self, context, scene)
        context.window.scene = current

        if problems:
            self.report({'WARNING'}, "; ".join(problems))
        else:
            self.report({'INFO'}, f"Scaled {len(done)} root objects by {factor:g}")
        return {'FINISHED'}


class SEUT_OT_QuickTools_ApplyScale(Operator):
    """Applies the scale of the selected meshes without moving or resizing anything"""
    bl_idname = "quicktools.apply_scale"
    bl_label = "Apply Scale (Keep Places)"
    bl_options = {'REGISTER', 'UNDO'}


    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and any(o.type == 'MESH' for o in context.selected_objects)


    def execute(self, context):

        def world(obj):
            if obj.parent is None:
                return obj.matrix_basis.copy()
            return world(obj.parent) @ obj.matrix_parent_inverse @ obj.matrix_basis

        meshes = [o for o in context.selected_objects if o.type == 'MESH' and not o.seut.linked]
        # Keyframes would put the old scale straight back, so animated objects are left alone
        targets = [o for o in meshes if o.animation_data is None or o.animation_data.action is None]
        before = {o: world(o) for o in context.scene.objects}
        after = {}

        for obj in targets:
            location, rotation, _ = before[obj].decompose()
            after[obj] = Matrix.LocRotScale(location, rotation, None)

        for obj in targets:
            bake = after[obj].inverted() @ before[obj]
            if obj.data.users > 1:
                obj.data = obj.data.copy()
            obj.data.transform(bake, shape_keys=True)
            if bake.determinant() < 0:
                obj.data.flip_normals()

            if obj.parent is None:
                obj.matrix_basis = after[obj]
                continue

            # Scale 1 locally as well; the parent inverse holds whatever keeps the object in place
            location, rotation, _ = obj.matrix_basis.decompose()
            basis = Matrix.LocRotScale(location, rotation, None)
            parent_world = after.get(obj.parent, before[obj.parent])
            obj.matrix_basis = basis
            obj.matrix_parent_inverse = parent_world.inverted() @ after[obj] @ basis.inverted()

        # Children of changed objects get a new parent inverse, so they stay where they are
        for obj, matrix in before.items():
            if obj.parent in after and obj not in after:
                obj.matrix_parent_inverse = after[obj.parent].inverted() @ matrix @ obj.matrix_basis.inverted_safe()

        if context.scene.seut.linkSubpartInstances:
            selected = context.view_layer.objects.active
            fix_and_show_subparts(self, context, context.scene)
            context.view_layer.objects.active = selected

        if len(targets) < len(meshes):
            self.report({'WARNING'}, f"Applied scale on {len(targets)} meshes, skipped {len(meshes) - len(targets)} animated ones")
        else:
            self.report({'INFO'}, f"Applied scale on {len(targets)} meshes")
        return {'FINISHED'}
