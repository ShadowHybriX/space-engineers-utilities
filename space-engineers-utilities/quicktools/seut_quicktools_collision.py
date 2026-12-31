import bpy
import bmesh
import math
import os

from mathutils              import Matrix
from bpy.types              import Operator

from .seut_hkt_core         import scale_hkt, preview_hulls
from .seut_quicktools_log   import log_success, log_error


PREVIEW = 'seut_hkt_preview'
PREVIEW_COLOR = (1.0, 0.35, 0.05, 0.5)


def get_hkt_state(col):
    """Returns (original file, factor the current file already has compared to it)"""

    current = bpy.path.abspath(col.seut.hkt_file)
    # A newly picked file becomes the new original
    if col.get('seut_hkt_output') == current:
        return col['seut_hkt_source'], list(col['seut_hkt_factor'])

    return current, [1.0, 1.0, 1.0]


def read_scaled_hkt(col, factor) -> bytes:
    source, _ = get_hkt_state(col)
    with open(source, 'rb') as file:
        return scale_hkt(file.read(), tuple(factor))


def get_size(hulls) -> list:
    points = [p for hull in hulls for p in hull]
    return [max(p[i] for p in points) - min(p[i] for p in points) for i in range(3)]


def get_factor_for_size(col, size) -> list:
    source, _ = get_hkt_state(col)
    with open(source, 'rb') as file:
        original = get_size(preview_hulls(file.read()))
    return [size[i] / original[i] for i in range(3)]


def clear_preview(col):
    for obj in [o for o in bpy.data.objects if o.get(PREVIEW) == col.name]:
        mesh = obj.data
        bpy.data.objects.remove(obj)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)

    preview = bpy.data.collections.get(f"HKT Preview - {col.name}")
    if preview is not None and len(preview.objects) == 0:
        bpy.data.collections.remove(preview)


def get_preview_material():
    material = bpy.data.materials.get('SEUT HKT Preview') or bpy.data.materials.new('SEUT HKT Preview')
    material.diffuse_color = PREVIEW_COLOR
    return material


def show_preview(col, data: bytes):
    """Draws the collision as solid see-through pieces. They live outside the SEUT collections, so they are never exported"""

    clear_preview(col)
    scene = col.seut.scene

    preview = bpy.data.collections.new(f"HKT Preview - {col.name}")
    scene.collection.children.link(preview)

    # Main models are turned by 180 degrees on import, the collision file is not
    turn = Matrix.Identity(4) if scene.seut.sceneType == 'subpart' else Matrix.Rotation(math.pi, 4, 'Z')

    for index, points in enumerate(preview_hulls(data)):
        bm = bmesh.new()
        verts = [bm.verts.new(p) for p in points]
        bmesh.ops.convex_hull(bm, input=verts)
        mesh = bpy.data.meshes.new(f"hkt_preview_{index + 1}")
        bm.to_mesh(mesh)
        bm.free()

        obj = bpy.data.objects.new(mesh.name, mesh)
        obj[PREVIEW] = col.name
        obj.matrix_basis = turn
        mesh.materials.append(get_preview_material())
        obj.display_type = 'TEXTURED'
        obj.color = PREVIEW_COLOR
        obj.show_wire = True
        obj.show_all_edges = True
        obj.show_in_front = True
        obj.hide_render = True
        obj.hide_select = True
        preview.objects.link(obj)


def update_hkt_size(self, context):
    """Redraws the preview while the size fields are being changed"""

    col = self.id_data
    if not col.seut.hkt_file or min(col.seut.hkt_size) <= 0:
        return

    try:
        show_preview(col, read_scaled_hkt(col, get_factor_for_size(col, col.seut.hkt_size)))
    except (OSError, ValueError) as error:
        print(f"SEUT: {error}")


def rescale_collection_hkt(col, factor) -> str:
    """Writes a scaled HKT and points the collection at it.
    The factor is relative to the original file, so repeating it never compounds."""

    if not bpy.data.filepath:
        raise ValueError("Save the .blend file first, the rescaled HKT is saved next to it")

    source, _ = get_hkt_state(col)
    result = read_scaled_hkt(col, factor)

    stem = os.path.splitext(os.path.basename(source))[0]
    folder = os.path.dirname(bpy.data.filepath)
    target, number = os.path.join(folder, f"{stem}_scaled.hkt"), 1
    while os.path.exists(target):
        number += 1
        target = os.path.join(folder, f"{stem}_scaled_{number}.hkt")

    with open(target, 'xb') as file:
        file.write(result)

    # Recorded before the file is assigned, so the change is not taken for a newly picked file
    col['seut_hkt_source'] = source
    col['seut_hkt_output'] = target
    col['seut_hkt_factor'] = list(factor)
    col.seut.hkt_file = target
    return target


def get_active_hkt(context):
    col = context.view_layer.active_layer_collection.collection
    return col if col.seut.col_type == 'hkt' and col.seut.hkt_file != "" else None


class SEUT_OT_QuickTools_HKT_Show(Operator):
    """Shows the external collision file as solid pieces and reads its size"""
    bl_idname = "quicktools.show_hkt"
    bl_label = "Show Collision File"
    bl_options = {'REGISTER', 'UNDO'}


    @classmethod
    def poll(cls, context):
        return get_active_hkt(context) is not None


    def execute(self, context):
        col = get_active_hkt(context)
        try:
            _, factor = get_hkt_state(col)
            data = read_scaled_hkt(col, factor)
            show_preview(col, data)
            col.seut.hkt_size = get_size(preview_hulls(data))
        except (OSError, ValueError) as error:
            log_error(self, context, f"Collision file failed: {error}.",
                "Save the .blend file and check that the external HKT exists and only has box or convex hull shapes.")
            return {'CANCELLED'}

        return {'FINISHED'}


class SEUT_OT_QuickTools_HKT_Hide(Operator):
    """Removes the collision view"""
    bl_idname = "quicktools.hide_hkt"
    bl_label = "Hide Collision File"
    bl_options = {'REGISTER', 'UNDO'}


    def execute(self, context):
        clear_preview(context.view_layer.active_layer_collection.collection)
        return {'FINISHED'}


class SEUT_OT_QuickTools_HKT_Rescale(Operator):
    """Saves the collision at the size shown. The original file is not changed"""
    bl_idname = "quicktools.rescale_hkt"
    bl_label = "Rescale HKT"
    bl_options = {'REGISTER', 'UNDO'}


    @classmethod
    def poll(cls, context):
        col = get_active_hkt(context)
        return col is not None and min(col.seut.hkt_size) > 0


    def execute(self, context):
        col = get_active_hkt(context)
        try:
            factor = get_factor_for_size(col, col.seut.hkt_size)
            target = rescale_collection_hkt(col, factor)
            show_preview(col, read_scaled_hkt(col, factor))
        except (OSError, ValueError) as error:
            log_error(self, context, f"Collision file failed: {error}.",
                "Save the .blend file and check that the external HKT exists and only has box or convex hull shapes.")
            return {'CANCELLED'}

        log_success(self, context, f"Rescale HKT succeeded, the collision now uses {target}.")
        return {'FINISHED'}
