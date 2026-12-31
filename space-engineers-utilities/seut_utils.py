import bpy
import blf
import math
import sys
import os

from bpy.types      import Operator
from math           import pi
from mathutils      import Matrix, Vector

from .seut_collections              import get_collections, get_cols_by_type
from .seut_errors                   import check_collection, get_abs_path, seut_report


class SEUT_OT_UpdateSubpartInstances(Operator):
    """Updates the subpart instances in the scene"""
    bl_idname = "scene.update_subpart_instances"
    bl_label = "Update Subparts"
    bl_options = {'REGISTER', 'UNDO'}


    def execute(self, context):

        scene = context.scene

        if not scene.seut.linkSubpartInstances:
            scene.seut.linkSubpartInstances = True

        count, missing = update_subparts(self, context, scene)

        if missing:
            seut_report(self, context, 'WARNING', True, 'W022',
                f"Updated {count} subparts. No scene was found for: {', '.join(sorted(set(missing)))}.",
                "Import each into its own scene with type Subpart, named like the file, then update again.")
        else:
            seut_report(self, context, 'INFO', True, 'I024', f"Update Subparts succeeded for {count} subparts.")

        return {'FINISHED'}


def link_subpart_scene(self, origin_scene, empty, target_collection):
    """Adds linked copies of the subpart scene's objects as children of the empty"""

    context = bpy.context
    current_scene = context.window.scene
    subpart_scene = empty.seut.linkedScene
    subpart_collections = get_collections(subpart_scene)

    col_type = target_collection.seut.col_type
    type_index = target_collection.seut.type_index

    # A subpart scene need not have every BS and LOD that the main scene has
    try:
        if col_type == 'bs':
            subpart_col = get_cols_by_type(subpart_scene, col_type)[type_index]
        elif col_type == 'lod':
            ref_col = get_parent_collection(context, empty).seut.ref_col
            subpart_col = get_cols_by_type(subpart_scene, col_type, ref_col)[type_index]
        elif col_type == 'mirroring':
            subpart_col = subpart_collections['main'][0]
        else:
            subpart_col = subpart_collections[col_type][0]
    except (KeyError, IndexError, TypeError):
        return

    # Nothing to show. The empty keeps its reference, so export is not affected
    if subpart_col is None or len(subpart_col.objects) == 0:
        return

    # Checks whether collection exists, is excluded or is empty
    if not check_collection(self, context, subpart_scene, subpart_col, False) == {'CONTINUE'}:
        return

    # This prevents instancing loops.
    for obj in subpart_col.objects:
        if obj is not None and obj.type == 'EMPTY' and obj.seut.linkedScene == origin_scene:
            seut_report(self, context, 'ERROR', False, 'E005', subpart_scene.name, current_scene.name)
            empty.seut.linkedScene = None
            empty['file'] = None
            return

    # Removes the collection instance used by earlier builds
    empty.instance_type = 'NONE'
    empty.instance_collection = None

    subpart_scene.view_layers[0].update()

    for source in list(subpart_col.objects):
        if source.seut.linked:
            continue

        # The copy shares its data with the source, so nothing gets applied or baked
        instance = source.copy()
        instance.name = source.name + " (L)"
        instance.seut.linked = True
        target_collection.objects.link(instance)

        instance.parent = empty
        # Cancels the empty's scale, which the source objects already carry themselves
        # Only the parent inverse is changed, so animation on the source keeps working.
        # World scale, so that a resized parent doesn't shrink or grow the subpart a second time
        cancel_scale = Matrix.Diagonal((*(1 / v if v else 1 for v in get_world_matrix(empty).to_scale()), 1))
        instance.matrix_parent_inverse = (cancel_scale @ get_import_turn_correction(source)
            @ source.matrix_world @ source.matrix_basis.inverted_safe())
        instance.hide_viewport = False
        lock_object(instance)

        if instance.type == 'EMPTY' and instance.seut.linkedScene is not None and origin_scene.seut.linkSubpartInstances:
            link_subpart_scene(self, origin_scene, instance, target_collection)


def get_world_matrix(obj):
    """World matrix from the hierarchy, also for objects the depsgraph has not evaluated"""

    if obj.parent is None:
        return obj.matrix_basis.copy()

    return get_world_matrix(obj.parent) @ obj.matrix_parent_inverse @ obj.matrix_basis


def get_import_turn_correction(obj):
    """Returns a matrix that undoes the 180 degree turn of an FBX which was imported as a main model"""

    while obj.parent is not None:
        obj = obj.parent

    # Decided once and remembered, so that rotating the object later shows up in the preview
    if obj.seut.import_turn == 'unknown':
        turned = (
            obj.type == 'MESH'
            and abs(abs(obj.rotation_euler.z) - math.pi) < 0.001
            and abs(obj.scale.x - 0.01) < 0.0001
        )
        obj.seut.import_turn = 'turned' if turned else 'normal'

    return Matrix.Rotation(math.pi, 4, 'Z') if obj.seut.import_turn == 'turned' else Matrix.Identity(4)


def update_subparts(self, context, scene):
    """Rebuilds and shows the subpart copies of every subpart empty. Returns (count, missing names)"""

    # Changing linkedScene acts on the active object, so there must be none meanwhile
    context.view_layer.objects.active = None
    count, missing = 0, []

    for empty in [o for o in scene.objects if o.type == 'EMPTY' and not o.seut.linked]:
        if empty.seut.linkedScene is None:
            name = empty.get('file')
            if not name:
                continue
            match = next((s for s in bpy.data.scenes if s != scene and name in (s.name, s.seut.subtypeId)), None)
            if match is None:
                missing.append(str(name))
                continue
            empty.seut.linkedScene = match

        unlink_subpart_scene(empty)
        if not empty.users_collection or empty.users_collection[0].seut.col_type in ['none', '']:
            continue

        link_subpart_scene(self, scene, empty, empty.users_collection[0])
        if any(child.seut.linked for child in empty.children):
            count += 1

        for child in empty.children_recursive:
            if child.seut.linked and child.name in context.view_layer.objects:
                child.hide_set(False)

    return count, missing


def unlink_subpart_scene(empty):
    """Removes all subpart copies from an empty"""

    empty.instance_type = 'NONE'
    empty.instance_collection = None

    for obj in list(empty.children):
        if obj.seut.linked:
            unlink_objects_in_hierarchy(obj)


def unlink_objects_in_hierarchy(obj):
    """Unlinks all objects in hierarchy of an object"""

    for child in list(obj.children):
        unlink_objects_in_hierarchy(child)

    bpy.data.objects.remove(obj, do_unlink=True)


def get_parent_collection(context, obj):
    scene = context.scene
    collections = get_collections(scene)

    for col_type in collections.values():
        if col_type is None:
            continue
        for col in col_type:
            if obj.name in col.objects:
                return col

    return None


def to_radians(number):
    """Converts degrees to radians"""
    return pi * number / 180


def get_addon():
    return sys.modules.get(__package__)


def get_preferences():
    """Returns the preferences of the addon"""

    if __package__.find(".") == -1:
        addon = __package__
    else:
        addon = __package__[:__package__.find(".")]

    return bpy.context.preferences.addons.get(addon).preferences


def prep_context(context):
    """Prep context for doing larger alterations, returns previous area"""

    try:
        current_area = context.area.type
        context.area.type = 'VIEW_3D'
        bpy.ops.object.mode_set(mode='OBJECT')
    except:
        context.area.type = 'VIEW_3D'
        current_area = context.area.type

    clear_selection(context)

    return current_area


def clear_selection(context):
    """Deselects object and sets active object to None."""

    if context is not None and context.object is not None:
        context.object.select_set(False)
        context.view_layer.objects.active = None


def toggle_scene_modes(context, mirroring, mountpoints, icon_render):
    """Sets modes in all scenes."""

    original_scene = context.scene

    for scn in bpy.data.scenes:
        context.window.scene = scn

        if scn == original_scene:
            if scn.seut.mirroringToggle != mirroring:
                scn.seut.mirroringToggle = mirroring
            if scn.seut.mountpointToggle != mountpoints:
                scn.seut.mountpointToggle = mountpoints
            if scn.seut.renderToggle != icon_render:
                scn.seut.renderToggle = icon_render

        else:
            if scn.seut.mirroringToggle == 'on':
                scn.seut.mirroringToggle = 'off'
            if scn.seut.mountpointToggle == 'on':
                scn.seut.mountpointToggle = 'off'
            if scn.seut.renderToggle == 'on':
                scn.seut.renderToggle = 'off'

    context.window.scene = original_scene


def lock_object(target):
    """Locks the specified object's location, rotation and scale"""

    target.lock_location = (True, True, True)
    target.lock_rotation = (True, True, True)
    target.lock_scale = (True, True, True)


def create_relative_path(path: str, folder_name: str):
    """Returns the path capped off before the last occurrence of the foldername, returns False if foldername is not found in path"""

    path = get_abs_path(path)
    offset = path.rfind("\\" + folder_name + "\\")

    if offset == -1:
        if path.endswith("\\" + folder_name):
            return path[path.rfind("\\" + folder_name) + 1:]
        else:
            return False
    else:
        return path[offset + 1:]


def wrap_text(text: str, width: int):
    """Returns a list of lines that fit. In the sidebar the width of the text is measured, elsewhere
    the given number of characters is used, both following the interface scale"""

    # 0 until a window has been drawn
    ui_scale = bpy.context.preferences.system.ui_scale or 1.0
    blf.size(0, 11 * ui_scale)
    region = bpy.context.region
    if region is not None and region.type == 'UI' and region.width > 100:
        limit = region.width - 45 * ui_scale
    else:
        limit = max(int(width), 10) * 6 * ui_scale
    fits = lambda value: blf.dimensions(0, value)[0] <= limit

    lines = []
    for line in text.splitlines():
        while not fits(line):
            # The longest part that fits, found by halving
            low, high = 1, len(line)
            while low < high:
                middle = (low + high + 1) // 2
                low, high = (middle, high) if fits(line[:middle]) else (low, middle - 1)
            # Break after a space or a path separator, and cut a long word only as a last resort
            cut = max(line.rfind(" ", 1, low + 1), line.rfind("\\", 0, low) + 1)
            cut = cut if cut > 0 else low
            lines.append(line[:cut].rstrip())
            line = line[cut:].lstrip(" ")
        lines.append(line)

    return lines


def get_enum_items(rna_type, property: str, id: str = None) -> dict:
    """Returns a dict of the enum's items with the IDs as its key. If ID is provided, only that item's info is returned."""

    output = {}
    prop = rna_type.bl_rna.properties[property]
    for p in prop.enum_items:
        output[p.identifier] = [p.name, p.description]

    if id is not None:
        return output[id]

    return output


def check_vanilla_texture(path: str) -> bool:
    """Returns whether a texture is a vanilla texture."""

    preferences = get_preferences()
    assets_textures = os.path.join(preferences.asset_path, "Textures")

    if assets_textures in path and os.path.join(assets_textures, "Custom") not in path:
        return True
    else:
        return False


def get_seut_blend_data():
    """"""

    if '.seut-data' not in bpy.data.texts:
        data = bpy.data.texts.new('.seut-data')
    else:
        data = bpy.data.texts['.seut-data']

    return data


def link_material(name: str, source: str = None, link: bool = True) -> bpy.types.Material:
    """Links a material from a specified source blend file in the Materials folder to the current file"""

    if name in bpy.data.materials:
        if link and bpy.data.materials[name].library is not None:
            return bpy.data.materials[name]
        elif not link and bpy.data.materials[name].library is None:
            return bpy.data.materials[name]

    preferences = get_preferences()
    materials_path = os.path.join(get_abs_path(preferences.asset_path), 'Materials')

    if source is None:
        blends = []
        for file in os.listdir(materials_path):
            if file is not None and file.endswith(".blend"):
                blends.append(file)

        if blends == []:
            seut_report(None, bpy.context, 'ERROR', True, 'E021', materials_path)
            return

        for file in blends:
            with bpy.data.libraries.load(os.path.join(materials_path, file), link=link) as (data_from, data_to):
                if name in data_from.materials:
                    data_to.materials = [data_from.materials[data_from.materials.index(name)]]
                    break

    else:
        with bpy.data.libraries.load(os.path.join(materials_path, source), link=link) as (data_from, data_to):
            if name in data_from.materials:
                data_to.materials = [data_from.materials[data_from.materials.index(name)]]

    for mat in bpy.data.materials:
        if link and mat.name == name and mat.library is not None:
            material = mat
            break
        elif not link and mat.name == name and mat.library is None:
            material = mat
            material.asset_clear()
            break
        else:
            material = None

    return material


def link_node_tree(name: str, source: str = None, link: bool = True) -> bpy.types.NodeTree:
    """Links a node tree from a specified source blend file"""

    if name in bpy.data.node_groups:
        if link and bpy.data.node_groups[name].library is not None:
            return bpy.data.node_groups[name]
        elif not link and bpy.data.node_groups[name].library is None:
            return bpy.data.node_groups[name]

    preferences = get_preferences()
    nt_path = os.path.join(get_abs_path(preferences.asset_path), 'NodeTrees')

    if source is None:
        blends = []
        for file in os.listdir(nt_path):
            if file is not None and file.endswith(".blend"):
                blends.append(file)

        if blends == []:
            seut_report(None, bpy.context, 'ERROR', True, 'E021', nt_path)
            return

        for file in blends:
            with bpy.data.libraries.load(os.path.join(nt_path, file), link=link) as (data_from, data_to):
                if name in data_from.node_groups:
                    data_to.node_groups = [data_from.node_groups[data_from.node_groups.index(name)]]
                    break

    else:
        with bpy.data.libraries.load(os.path.join(nt_path, source), link=link) as (data_from, data_to):
            if name in data_from.node_groups:
                data_to.node_groups = [data_from.node_groups[data_from.node_groups.index(name)]]

    for ng in bpy.data.node_groups:
        if link and ng.name == name and ng.library is not None:
            node_group = ng
            break
        elif not link and ng.name == name and ng.library is None:
            node_group = ng
            node_group.asset_clear()
            break
        else:
            node_group = None

    return node_group


def set_origin_to_geometry(objs: list):
    """Sets the origins of all objects in the list to their individual geometry"""

    mesh_obs = [obj for obj in objs if obj.type == 'MESH']

    for obj in mesh_obs:
        me = obj.data
        mw = obj.matrix_world
        origin = sum((v.co for v in me.vertices), Vector()) / len(me.vertices)

        T = Matrix.Translation(-origin)
        me.transform(T)
        mw.translation = mw @ origin