"""Block definition entries which are described by empties in the Main collection:
solar panel <Pivots> (#399) and <ModExtensions> vectors (#330)"""
import bpy
import re
import xml.etree.ElementTree as ET

from bpy.types      import Operator
from bpy.props      import StringProperty

from ..seut_collections     import get_collections
from ..utils.seut_xml_utils import format_entry


PIVOT = 'solar_pivot'
VECTOR = 'modext:'


def is_data_empty(obj) -> bool:
    """Whether the empty only describes SBC data and must not end up in the model"""
    return obj.type == 'EMPTY' and obj.name.startswith((PIVOT, VECTOR))


def number(value) -> str:
    return f"{round(value, 3) + 0.0:g}"


def read_empties(scene, grid_size: float):
    """Returns (pivots in cells, [(group, name, vector in metres)])"""

    collections = get_collections(scene)
    objects = sorted(collections['main'][0].objects, key=lambda o: o.name) if collections.get('main') else []
    pivots, vectors = [], []

    for obj in objects:
        if not is_data_empty(obj):
            continue
        x, y, z = obj.matrix_world.translation
        if obj.name.startswith(PIVOT):
            # Right, up and forward. SEUT's front is Blender's -Y, and the game flips Z for this tag
            pivots.append((-x / grid_size, z / grid_size, -y / grid_size))
        else:
            parts = re.sub(r"\.\d{3}$", "", obj.name)[len(VECTOR):].split(':')
            if len(parts) == 2 and all(parts):
                # Model space: right, up and back
                vectors.append((parts[0], parts[1], (-x, z, y)))

    return pivots, vectors


def merge_mod_extensions(entry: str, vectors: list) -> str:
    """Sets the vectors in <ModExtensions> and keeps everything else which is in there"""

    match = re.search(r"<ModExtensions>.*?</ModExtensions>|<ModExtensions\s*/>", entry, re.S)
    root = ET.fromstring(match[0]) if match else ET.Element('ModExtensions')

    for group_name, name, vector in vectors:
        group = next((g for g in root.findall('Group') if g.get('Name') == group_name), None)
        if group is None:
            group = ET.SubElement(root, 'Group', Name=group_name)
        element = next((e for e in group.findall('Vector3D') if e.get('Name') == name), None)
        if element is None:
            element = ET.SubElement(group, 'Vector3D', Name=name)
        for axis, value in zip('XYZ', vector):
            element.set(axis, number(value))

    ET.indent(root, space="\t")
    block = ET.tostring(root, encoding='unicode')

    if match:
        return entry[:match.start()] + block + entry[match.end():]
    return entry.replace('</Definition>', block + '\n</Definition>')


def apply_block_extras(text: str, subtype: str, pivots: list, vectors: list) -> str:
    """Writes the entries into the definition of the block. Without empties nothing is changed"""

    if not pivots and not vectors:
        return text

    for match in re.finditer(r"<Definition(?=[\s>]).*?</Definition>", text, re.S):
        entry = match[0]
        if f"<SubtypeId>{subtype}</SubtypeId>" not in entry:
            continue

        if pivots:
            block = "<Pivots>\n" + "".join(
                f"<Vector3>\n<X>{number(x)}</X>\n<Y>{number(y)}</Y>\n<Z>{number(z)}</Z>\n</Vector3>\n" for x, y, z in pivots
                ) + "</Pivots>"
            if '<Pivots>' in entry:
                entry = re.sub(r"<Pivots>.*?</Pivots>", lambda _: block, entry, flags=re.S)
            else:
                entry = entry.replace('</Definition>', block + '\n</Definition>')

        if vectors:
            entry = merge_mod_extensions(entry, vectors)

        return format_entry(text[:match.start()] + entry + text[match.end():])

    return text


class SEUT_OT_AddDataEmpty(Operator):
    """Adds an empty at the 3D cursor, which is written into the SBC file on export"""
    bl_idname = "object.add_data_empty"
    bl_label = "Add SBC Empty"
    bl_options = {'REGISTER', 'UNDO'}

    kind: StringProperty(default='pivot', options={'HIDDEN'})
    group: StringProperty(name="Group", default="YourGroupName")
    property_name: StringProperty(name="Name", default="YourVectorName")


    @classmethod
    def poll(cls, context):
        return context.scene.seut.sceneType == 'mainScene' and get_collections(context.scene).get('main') is not None


    def invoke(self, context, event):
        if self.kind == 'pivot':
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(self)


    def draw(self, context):
        self.layout.prop(self, 'group')
        self.layout.prop(self, 'property_name')


    def execute(self, context):
        name = PIVOT if self.kind == 'pivot' else f"{VECTOR}{self.group}:{self.property_name}"
        empty = bpy.data.objects.new(name, None)
        empty.empty_display_type = 'SPHERE' if self.kind == 'pivot' else 'PLAIN_AXES'
        empty.empty_display_size = 0.25
        empty.location = context.scene.cursor.location
        empty.show_in_front = True
        get_collections(context.scene)['main'][0].objects.link(empty)
        return {'FINISHED'}
