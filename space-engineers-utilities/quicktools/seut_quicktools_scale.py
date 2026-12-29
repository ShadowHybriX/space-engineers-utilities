import bpy
import re

from mathutils              import Matrix, Vector
from bpy.types              import Operator
from bpy.props              import BoolProperty, EnumProperty, IntVectorProperty

from .seut_quicktools_collision import PREVIEW, clear_preview, get_hkt_state, rescale_collection_hkt
from ..seut_utils           import get_world_matrix, update_subparts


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


GRIDS = {'large': 2.5, 'small': 0.5}


def get_block_count(scene) -> list:
    """Size of the main model in blocks of the scene's grid"""

    size = GRIDS[scene.seut.gridScale]
    points = []
    for col in scene.collection.children_recursive:
        if col.seut.col_type == 'main':
            for obj in col.objects:
                if obj.type == 'MESH' and not obj.seut.linked:
                    world = get_world_matrix(obj)
                    points.extend(world @ Vector(c) for c in obj.bound_box)

    if not points:
        return [1, 1, 1]

    return [max(1, round((max(p[i] for p in points) - min(p[i] for p in points)) / size)) for i in range(3)]


def get_axis_factors(rotation, factors) -> Vector:
    """How much each local axis of a rotated object grows when the world axes grow by the factors"""

    m = rotation.to_matrix()
    return Vector([sum(abs(m[row][col]) * factors[row] for row in range(3)) / sum(abs(m[row][col]) for row in range(3))
        for col in range(3)])


def stretch_scene(scene, factors):
    """Resizes by different amounts per axis. Positions and shapes are baked, so rotations stay and nothing shears"""

    stretch = Matrix.Diagonal((*factors, 1))
    objects = [o for o in scene.objects if not o.seut.linked and PREVIEW not in o]
    old = {o: get_world_matrix(o) for o in objects}
    new = {}

    for obj in objects:
        location, rotation, scale = old[obj].decompose()
        if obj.type == 'EMPTY':
            # An empty's scale is its size in game
            axes = get_axis_factors(rotation, factors)
            scale = Vector([scale[i] * axes[i] for i in range(3)])
        new[obj] = Matrix.LocRotScale(stretch @ location, rotation, scale)

    for obj in objects:
        if obj.type == 'MESH':
            if obj.data.users > 1:
                obj.data = obj.data.copy()
            obj.data.transform(new[obj].inverted() @ stretch @ old[obj], shape_keys=True)

    for obj in objects:
        if obj.parent is None:
            obj.matrix_basis = new[obj]
        elif obj.parent in new:
            obj.matrix_parent_inverse = new[obj.parent].inverted() @ new[obj] @ obj.matrix_basis.inverted_safe()


class SEUT_OT_QuickTools_SmartScale(Operator):
    """Resizes the block to a size given in Space Engineers blocks"""
    bl_idname = "quicktools.smart_scale"
    bl_label = "Smart Scale"
    bl_options = {'REGISTER', 'UNDO'}

    preset: EnumProperty(
        name="Resize",
        items=(
            ('to_small', 'Large to Small', 'Same block count on the 0.5 m grid'),
            ('to_large', 'Small to Large', 'Same block count on the 2.5 m grid'),
            ('custom_large', 'Custom to Large', 'Any size in large blocks'),
            ('custom_small', 'Custom to Small', 'Any size in small blocks')
            ),
        default='custom_large'
    )
    current_grid: EnumProperty(name="Current grid", items=(('large', 'Large (2.5 m)', ''), ('small', 'Small (0.5 m)', '')))
    current_blocks: IntVectorProperty(name="Current blocks", size=3, default=(1, 1, 1), min=1)
    new_blocks: IntVectorProperty(name="New blocks", size=3, default=(1, 1, 1), min=1)
    all_scenes: BoolProperty(name="All SEUT scenes (incl. subparts)", default=True)
    collision: BoolProperty(name="Rescale external HKT files", default=True)


    def invoke(self, context, event):
        self.current_grid = context.scene.seut.gridScale
        self.current_blocks = get_block_count(context.scene)
        self.new_blocks = self.current_blocks
        return context.window_manager.invoke_props_dialog(self)


    def get_grids(self):
        if self.preset == 'to_small':
            return 'large', 'small'
        if self.preset == 'to_large':
            return 'small', 'large'
        return self.current_grid, self.preset.split('_')[1]


    def get_factors(self):
        source, target = self.get_grids()
        if not self.preset.startswith('custom'):
            return [GRIDS[target] / GRIDS[source]] * 3
        return [self.new_blocks[i] * GRIDS[target] / (self.current_blocks[i] * GRIDS[source]) for i in range(3)]


    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'preset')
        source, target = self.get_grids()

        if self.preset.startswith('custom'):
            layout.prop(self, 'current_grid')
            layout.row().prop(self, 'current_blocks')
            layout.row().prop(self, 'new_blocks')

        size = [self.current_blocks[i] * GRIDS[source] for i in range(3)]
        result = [size[i] * f for i, f in enumerate(self.get_factors())]
        layout.label(text="Now: {:g} x {:g} x {:g} m".format(*size))
        layout.label(text="After: {:g} x {:g} x {:g} m (X, Y, Z up)".format(*result))
        layout.prop(self, 'all_scenes')
        layout.prop(self, 'collision')


    def execute(self, context):
        factors = self.get_factors()
        target = self.get_grids()[1]
        uniform = max(factors) - min(factors) < 1e-6
        current = context.window.scene
        scenes = [s for s in bpy.data.scenes if 'SEUT' in s.view_layers] if self.all_scenes else [current]
        done, curves, problems = set(), set(), []

        # A subpart can sit rotated in the block, so its own axes may need the factors swapped
        local = {}
        for scene in scenes:
            for obj in scene.objects:
                linked = obj.seut.linkedScene if obj.type == 'EMPTY' and not obj.seut.linked else None
                if linked is not None and linked not in local:
                    local[linked] = list(get_axis_factors(get_world_matrix(obj).decompose()[1], factors))

        for scene in scenes:
            own = local.get(scene, factors)
            if uniform:
                matrix = Matrix.Scale(factors[0], 4)
                for obj in scene.objects:
                    # Children follow their parents, so only the roots are touched
                    if obj.parent is None and obj not in done and PREVIEW not in obj:
                        done.add(obj)
                        obj.matrix_basis = matrix @ obj.matrix_basis
                        scale_keyframes(obj, factors[0], curves)
            else:
                stretch_scene(scene, own)
                if any(o.animation_data and o.animation_data.action for o in scene.objects if not o.seut.linked):
                    problems.append(f"{scene.name}: check the animations, uneven scaling doesn't change keyframes")

            # Collected first, because clearing a preview removes a collection
            hkt_cols = [c for c in scene.collection.children_recursive if c.seut.col_type == 'hkt' and c.seut.hkt_file]
            for col in hkt_cols:
                clear_preview(col)
                col.seut.hkt_size = (0, 0, 0)
                if not self.collision:
                    continue
                try:
                    _, have = get_hkt_state(col)
                    rescale_collection_hkt(col, [have[i] * own[i] for i in range(3)])
                except (OSError, ValueError) as error:
                    problems.append(f"{col.name}: {error}")

        for scene in scenes:
            context.window.scene = scene
            scene.seut.gridScale = target
            if scene.seut.linkSubpartInstances:
                update_subparts(self, context, scene)
        context.window.scene = current

        if problems:
            self.report({'WARNING'}, "; ".join(problems))
        else:
            self.report({'INFO'}, "Scaled by {:.3g} x {:.3g} x {:.3g}".format(*factors))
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

        meshes = [o for o in context.selected_objects if o.type == 'MESH' and not o.seut.linked and PREVIEW not in o]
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
            update_subparts(self, context, context.scene)
            context.view_layer.objects.active = selected

        if len(targets) < len(meshes):
            self.report({'WARNING'}, f"Applied scale on {len(targets)} meshes, skipped {len(meshes) - len(targets)} animated ones")
        else:
            self.report({'INFO'}, f"Applied scale on {len(targets)} meshes")
        return {'FINISHED'}


class SEUT_OT_QuickTools_MatchStages(Operator):
    """Gives objects in the BS and LOD collections the transforms of the Main object with the same name"""
    bl_idname = "quicktools.match_stages"
    bl_label = "Match Hidden Stages To Main"
    bl_options = {'REGISTER', 'UNDO'}


    def execute(self, context):
        cols = context.scene.collection.children_recursive
        base = lambda name: re.sub(r"\.\d{3}$", "", name)
        main = {base(o.name): o for c in cols if c.seut.col_type == 'main' for o in c.objects if not o.seut.linked}

        count = 0
        for col in cols:
            if col.seut.col_type not in ['bs', 'lod']:
                continue
            for obj in col.objects:
                source = main.get(base(obj.name))
                if source is None or source == obj or obj.seut.linked or source.type != obj.type:
                    continue
                world = get_world_matrix(source)
                parent = get_world_matrix(obj.parent) @ obj.matrix_parent_inverse if obj.parent else Matrix.Identity(4)
                obj.matrix_basis = parent.inverted_safe() @ world
                count += 1

        self.report({'INFO'}, f"Matched {count} objects to Main")
        return {'FINISHED'}
