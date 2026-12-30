import bpy
import re

from math                   import ceil
from itertools              import permutations, product

from mathutils              import Matrix, Vector
from mathutils.bvhtree      import BVHTree
from bpy.types              import Operator
from bpy.props              import BoolProperty, EnumProperty, FloatVectorProperty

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


def get_model_size(scene):
    """Size of the finished model in metres, or None without a model"""

    points = []
    for col in scene.collection.children_recursive:
        if col.seut.col_type == 'main':
            for obj in col.objects:
                if obj.type == 'MESH' and PREVIEW not in obj:
                    world = get_world_matrix(obj)
                    points.extend(world @ v.co for v in obj.data.vertices)

    if not points:
        return None

    return [max(p[i] for p in points) - min(p[i] for p in points) for i in range(3)]


def get_block_size(scene) -> list:
    """Current block size in metres. The bounding box where it fits the model, otherwise the model itself"""

    grid = GRIDS[scene.seut.gridScale]
    box = [scene.seut.bBox_X * grid, scene.seut.bBox_Y * grid, scene.seut.bBox_Z * grid]
    model = get_model_size(scene)

    if model is None or all(abs(model[i] - box[i]) <= box[i] * 0.05 for i in range(3)):
        return box

    # Models overhang their blocks slightly, so snap to the grid when they are close to it
    snapped = [max(1, round(v / grid)) * grid for v in model]
    return [snapped[i] if abs(model[i] - snapped[i]) <= snapped[i] * 0.03 else model[i] for i in range(3)]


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


def update_grid(self, context):
    """Suggests the same number of blocks on the chosen grid"""

    old = GRIDS[context.scene.seut.gridScale]
    self.new_size = [max(1, round(v / old)) * GRIDS[self.grid] for v in self.current_size]


class SEUT_OT_QuickTools_SmartScale(Operator):
    """Resizes the block to a size given in metres, starting from the size of the Main model"""
    bl_idname = "quicktools.smart_scale"
    bl_label = "Smart Scale"
    bl_options = {'REGISTER', 'UNDO'}

    grid: EnumProperty(
        name="Grid",
        items=(('large', 'Large (2.5 m blocks)', ''), ('small', 'Small (0.5 m blocks)', '')),
        update=update_grid
    )
    current_size: FloatVectorProperty(size=3, default=(2.5, 2.5, 2.5), min=0.001, options={'HIDDEN'})
    new_size: FloatVectorProperty(name="New block size (m)", size=3, default=(2.5, 2.5, 2.5), min=0.001, precision=3)
    keep_proportions: BoolProperty(name="Keep proportions (fit inside new size)", default=False)
    all_scenes: BoolProperty(name="All SEUT scenes (incl. subparts)", default=True)
    collision: BoolProperty(name="Rescale external HKT files", default=True)


    @classmethod
    def poll(cls, context):
        return get_model_size(context.scene) is not None


    def invoke(self, context, event):
        self.current_size = get_block_size(context.scene)
        self.grid = context.scene.seut.gridScale
        self.new_size = self.current_size
        return context.window_manager.invoke_props_dialog(self)


    def get_factors(self):
        factors = [self.new_size[i] / self.current_size[i] for i in range(3)]
        return [min(factors)] * 3 if self.keep_proportions else factors


    def draw(self, context):
        layout = self.layout
        factors = self.get_factors()
        model = get_model_size(context.scene)
        grid = GRIDS[self.grid]

        box = layout.box()
        box.label(text="Main model: {:g} x {:g} x {:g} m".format(*[round(v, 3) for v in model]))
        box.label(text="Block now: {:g} x {:g} x {:g} m".format(*[round(v, 3) for v in self.current_size]))

        layout.prop(self, 'grid')
        layout.column().prop(self, 'new_size')
        layout.prop(self, 'keep_proportions')

        layout.label(text="Model after: {:g} x {:g} x {:g} m".format(*[round(model[i] * factors[i], 3) for i in range(3)]))
        blocks = [max(1, ceil(self.current_size[i] * factors[i] / grid - 0.05)) for i in range(3)]
        layout.label(text="Blocks: {} x {} x {} {}".format(*blocks, self.grid))
        if max(factors) > min(factors) * 1.01:
            layout.label(text="Uneven sizes will stretch the model", icon='ERROR')
        layout.prop(self, 'all_scenes')
        layout.prop(self, 'collision')


    def execute(self, context):
        # Without the dialog, the size and grid are read from the scene
        if not self.properties.is_property_set('current_size'):
            self.current_size = get_block_size(context.scene)
        factors = self.get_factors()
        target = self.grid if self.properties.is_property_set('grid') else context.scene.seut.gridScale
        measured = self.current_size
        blocks = [max(1, ceil(measured[i] * factors[i] / GRIDS[target] - 0.05)) for i in range(3)]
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
            if scene.seut.sceneType == 'mainScene':
                scene.seut.bBox_X, scene.seut.bBox_Y, scene.seut.bBox_Z = blocks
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


def get_orientations():
    """The 48 ways a model can be turned or mirrored by quarter turns. Unchanged first, mirrored ones last"""

    matrices = []
    for order in permutations(range(3)):
        for signs in product((1, -1), repeat=3):
            matrix = Matrix(((0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 1)))
            for row in range(3):
                matrix[row][order[row]] = signs[row]
            matrices.append(matrix)

    return sorted(matrices, key=lambda m: (m != Matrix.Identity(4), m.determinant() < 0))


class SEUT_OT_QuickTools_MatchStages(Operator):
    """Aligns BS and LOD models with the finished model in the Main collection, which is found automatically.
    Meshes are turned until they overlap the Main model, empties take the transform of their Main namesake"""
    bl_idname = "quicktools.match_stages"
    bl_label = "Match Hidden Stages To Main"
    bl_options = {'REGISTER', 'UNDO'}


    def execute(self, context):
        scene = context.scene

        # Subpart copies are part of what Main looks like
        if scene.seut.linkSubpartInstances:
            update_subparts(self, context, scene)

        cols = scene.collection.children_recursive
        base = lambda name: re.sub(r"\.\d{3}$", "", name)
        main = [o for c in cols if c.seut.col_type == 'main' for o in c.objects]
        points, faces = [], []
        for o in main:
            if o.type == 'MESH':
                world, offset = get_world_matrix(o), len(points)
                points.extend(world @ v.co for v in o.data.vertices)
                faces.extend([offset + i for i in polygon.vertices] for polygon in o.data.polygons)

        if not faces:
            self.report({'ERROR'}, "There is no model in the Main collection to match to")
            return {'CANCELLED'}

        # Distance to the surfaces, because a LOD has fewer and differently placed vertices
        tree = BVHTree.FromPolygons(points, faces)
        tolerance = max(max(p[i] for p in points) - min(p[i] for p in points) for i in range(3)) * 0.008

        empties = {base(o.name): o for o in main if o.type == 'EMPTY' and not o.seut.linked}
        targets = {o for c in cols if c.seut.col_type in ['bs', 'lod'] for o in c.objects if not o.seut.linked}
        orientations = get_orientations()

        def depth(obj):
            return 0 if obj.parent is None else 1 + depth(obj.parent)

        turned, moved, unsure = 0, 0, []
        # Parents first, because moving a parent also moves its children
        for obj in sorted(targets, key=lambda o: (depth(o), o.name)):
            current = get_world_matrix(obj)
            parent = get_world_matrix(obj.parent) @ obj.matrix_parent_inverse if obj.parent else Matrix.Identity(4)

            if obj.type == 'EMPTY':
                source = empties.get(base(obj.name))
                if source is not None and source != obj:
                    obj.matrix_basis = parent.inverted_safe() @ get_world_matrix(source)
                    moved += 1
                continue

            if obj.type != 'MESH' or not obj.data.vertices:
                continue

            step = max(1, len(obj.data.vertices) // 500)
            sample = [v.co for v in list(obj.data.vertices)[::step]]

            # Very low detail meshes are only a rough version of the shape
            reach = tolerance if len(obj.data.vertices) >= 24 else tolerance * 4

            def overlap(matrix):
                return sum(tree.find_nearest(matrix @ co, reach)[0] is not None for co in sample) / len(sample)

            unchanged = overlap(current)
            if unchanged >= 0.95:
                continue

            # A mesh can also have been moved off its parent's origin
            starts = [current]
            if obj.parent is not None:
                home = current.copy()
                home.translation = get_world_matrix(obj.parent).translation
                starts.append(home)

            best, result = unchanged, None
            # Unturned is tried from every start first. A tiny mesh fits many surfaces, so it is never turned
            for orientation in (orientations if len(obj.data.vertices) >= 24 else orientations[:1]):
                for start in starts:
                    matrix = orientation @ start
                    score = overlap(matrix)
                    if score > best + 0.01:
                        best, result = score, matrix

            # Only act on a clear match, construction scaffolding often looks nothing like the finished block
            if result is not None and best >= 0.6 and best - unchanged >= 0.15:
                obj.matrix_basis = parent.inverted_safe() @ result
                turned += 1
            elif best < 0.6:
                unsure.append(obj.name)

        for name in unsure:
            print(f"SEUT: Not enough in common with Main to align {name}")

        mirrored = [o.name for o in main if o.parent is None and o.type == 'MESH' and get_world_matrix(o).determinant() < 0]
        if mirrored:
            self.report({'WARNING'}, f"Aligned {turned} meshes and {moved} empties. Note: {mirrored[0]} is mirrored (negative scale)")
        else:
            self.report({'INFO'}, f"Aligned {turned} meshes and {moved} empties, {len(unsure)} too different to judge")
        return {'FINISHED'}
