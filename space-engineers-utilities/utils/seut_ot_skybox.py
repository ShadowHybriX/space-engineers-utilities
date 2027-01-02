"""Renders the scene into a skybox cubemap (#382)"""
import bpy
import os
import struct

from mathutils      import Matrix, Vector
from bpy.types      import Operator
from bpy.props      import IntProperty

from ..seut_errors  import seut_report
from .seut_tool_utils import call_tool, get_tool_dir


# Direction and up of each face in DDS order (+X, -X, +Y, -Y, +Z, -Z), with Blender's +Y as forward and Z as up
FACES = (
    ('px', (1, 0, 0), (0, 0, 1)), ('nx', (-1, 0, 0), (0, 0, 1)),
    ('py', (0, 0, 1), (0, -1, 0)), ('ny', (0, 0, -1), (0, 1, 0)),
    ('pz', (0, 1, 0), (0, 0, 1)), ('nz', (0, -1, 0), (0, 0, 1)))


def face_rotation(direction, up):
    back = -Vector(direction)
    up = Vector(up)
    return Matrix((up.cross(back), up, back)).transposed().to_euler()


def write_cubemap(path: str, size: int, faces: list):
    """Writes six RGBA8 faces, each given top row first, as a DDS cubemap"""

    header = struct.pack('<4sIIIIIII44x', b'DDS ', 124, 0x100F, size, size, size * 4, 0, 0)
    pixel_format = struct.pack('<IIIIIIII', 32, 0x41, 0, 32, 0x000000FF, 0x0000FF00, 0x00FF0000, 0xFF000000)
    caps = struct.pack('<IIIII', 0x1008, 0xFE00, 0, 0, 0)
    with open(path, 'wb') as file:
        file.write(header + pixel_format + caps)
        for face in faces:
            file.write(face)


class SEUT_OT_RenderSkybox(Operator):
    """Renders what is around the 3D cursor into six images and a DDS cubemap, saved next to the .blend file"""
    bl_idname = "scene.render_skybox"
    bl_label = "Render Skybox"
    bl_options = {'REGISTER'}

    size: IntProperty(name="Face size (pixels)", default=2048, min=16, max=8192)


    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


    def execute(self, context):
        scene = context.scene
        if not bpy.data.filepath:
            seut_report(self, context, 'ERROR', True, 'E057', "The skybox has nowhere to be saved.", "Save the .blend file first.")
            return {'CANCELLED'}

        folder = os.path.dirname(bpy.data.filepath)
        name = scene.seut.subtypeId or scene.name
        render, image_settings = scene.render, scene.render.image_settings
        previous = (scene.camera, render.resolution_x, render.resolution_y, render.resolution_percentage, render.filepath,
            render.film_transparent, render.use_compositing, render.use_sequencer, scene.view_settings.view_transform,
            image_settings.file_format, image_settings.color_mode)

        data = bpy.data.cameras.new('SEUT Skybox')
        data.angle = 1.5707963267948966
        camera = bpy.data.objects.new('SEUT Skybox', data)
        scene.collection.objects.link(camera)
        camera.location = scene.cursor.location

        faces = []
        try:
            scene.camera = camera
            render.resolution_x = render.resolution_y = self.size
            render.resolution_percentage = 100
            render.film_transparent = render.use_compositing = render.use_sequencer = False
            scene.view_settings.view_transform = 'Standard'
            image_settings.file_format, image_settings.color_mode = 'PNG', 'RGBA'

            for suffix, direction, up in FACES:
                camera.rotation_euler = face_rotation(direction, up)
                render.filepath = os.path.join(folder, f"{name}_{suffix}.png")
                bpy.ops.render.render(write_still=True)

                image = bpy.data.images.load(render.filepath, check_existing=False)
                pixels = bytes(int(value * 255 + 0.5) for value in image.pixels)
                row = self.size * 4
                faces.append(b''.join(pixels[i:i + row] for i in range(len(pixels) - row, -1, -row)))
                bpy.data.images.remove(image)
        finally:
            (scene.camera, render.resolution_x, render.resolution_y, render.resolution_percentage, render.filepath,
                render.film_transparent, render.use_compositing, render.use_sequencer, scene.view_settings.view_transform,
                image_settings.file_format, image_settings.color_mode) = previous
            bpy.data.objects.remove(camera)
            bpy.data.cameras.remove(data)

        target = os.path.join(folder, f"{name}.dds")
        write_cubemap(target, self.size, faces)

        # Compressed where texconv can run, otherwise the uncompressed cubemap stays
        result = None
        if os.name == 'nt':
            result = call_tool([os.path.join(get_tool_dir(), 'texconv.exe'), '-f', 'BC7_UNORM', '-y', '-o', folder, target])

        if result is not None and result[0] == 0:
            seut_report(self, context, 'INFO', True, 'I024', f"Skybox saved to {target}.")
        else:
            seut_report(self, context, 'WARNING', True, 'W022', f"Skybox saved uncompressed to {target}.",
                "Compress it with texconv if the file is too large.")
        return {'FINISHED'}
