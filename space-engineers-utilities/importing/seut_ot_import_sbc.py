"""Imports a whole block from a CubeBlocks .sbc file: model, build stages, LODs and collision (#408)"""
import bpy
import os
import xml.etree.ElementTree as ET

from bpy.types              import Operator
from bpy.props              import StringProperty, EnumProperty
from bpy_extras.io_utils    import ImportHelper

from .seut_ot_import        import import_fbx, remap_materials
from ..seut_collections     import get_collections, get_cols_by_type, get_seut_collection, create_seut_collection, sort_collections
from ..seut_errors          import seut_report
from ..seut_utils           import get_preferences


def read_blocks(sbc: str) -> dict:
    """Returns {key: definition element} of every block with a model"""

    blocks = {}
    for definition in ET.parse(sbc).getroot().iter('Definition'):
        model = definition.findtext('Model')
        key = definition.findtext('Id/SubtypeId') or definition.findtext('Id/TypeId')
        if model and key:
            blocks[key] = definition
    return blocks


def read_names(sbc: str) -> dict:
    """Display names from the game's MyTexts.resx, if it is where it is expected"""

    path = os.path.join(os.path.dirname(os.path.dirname(sbc)), 'Localization', 'MyTexts.resx')
    if not os.path.isfile(path):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(sbc))), 'Localization', 'MyTexts.resx')
    if not os.path.isfile(path):
        return {}
    return {data.get('name'): data.findtext('value') for data in ET.parse(path).getroot().iter('data')}


def find_file(root: str, relative: str):
    """Finds a file below root, ignoring upper and lower case like Windows does"""

    path = root
    for part in relative.replace('\\', '/').split('/'):
        if not os.path.isdir(path):
            return None
        match = next((name for name in os.listdir(path) if name.lower() == part.lower()), None)
        if match is None:
            return None
        path = os.path.join(path, match)
    return path


def guess_sdk_path() -> str:
    preferences = get_preferences()
    if preferences.sdk_path:
        return bpy.path.abspath(preferences.sdk_path)
    game = os.path.normpath(bpy.path.abspath(preferences.game_path)) if preferences.game_path else ""
    return os.path.join(os.path.dirname(game), 'SpaceEngineersModSDK', 'OriginalContent') if game else ""


def list_files(definition, sdk: str):
    """Returns ([(col_type, index, reference type, reference index, fbx path)], [missing paths])"""

    found, missing = [], []

    def add(mwm, col_type, index, ref_type, ref_index):
        stem = os.path.splitext(mwm)[0]
        path = find_file(sdk, stem + '.fbx')
        if path is None:
            missing.append(stem + '.fbx')
            return
        found.append((col_type, index, ref_type, ref_index, path))
        level = 1
        while (lod := find_file(sdk, f"{stem}_LOD{level}.fbx")) is not None:
            found.append(('lod', level, col_type, index or 0, lod))
            level += 1

    add(definition.findtext('Model'), 'main', 0, None, None)
    for index, model in enumerate(definition.findall('BuildProgressModels/Model'), start=1):
        add(model.get('File'), 'bs', index, None, None)

    return found, missing


class SEUT_OT_ImportSBCBlock(Operator):
    """Choose the block to import"""
    bl_idname = "scene.import_sbc_block"
    bl_label = "Choose Block"
    bl_options = {'REGISTER', 'UNDO'}
    bl_property = "block"

    # Blender needs the strings of an enum to stay referenced
    _items = []

    def items(self, context):
        cls = SEUT_OT_ImportSBCBlock
        names = read_names(self.sbc)
        cls._items = [(key, names.get(d.findtext('DisplayName'), key), key) for key, d in read_blocks(self.sbc).items()]
        return cls._items

    sbc: StringProperty(options={'HIDDEN'})
    block: EnumProperty(name="Block", items=items)


    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {'FINISHED'}


    def execute(self, context):
        scene = context.scene
        sdk = guess_sdk_path()

        def fail(message, fix):
            seut_report(self, context, 'ERROR', True, 'E057', message, fix)
            return {'CANCELLED'}

        if not os.path.isdir(sdk):
            return fail("The ModSDK folder was not found.", "Set 'ModSDK OriginalContent' in the SEUT preferences.")
        if 'SEUT' not in scene.view_layers:
            return fail("The scene is not set up for SEUT.", "Initialise the scene first.")

        definition = read_blocks(self.sbc).get(self.block)
        found, missing = list_files(definition, sdk)
        if not any(entry[0] == 'main' for entry in found):
            return fail(f"The main model of {self.block} is not in the ModSDK folder.", f"Check that {missing[0]} exists below {sdk}.")

        scene.seut.subtypeId = self.block
        scene.seut.gridScale = 'small' if definition.findtext('CubeSize') == 'Small' else 'large'
        size = definition.find('Size')
        if size is not None:
            # The game's up axis is y, Blender's is z
            scene.seut.bBox_X, scene.seut.bBox_Y, scene.seut.bBox_Z = (int(size.get(a, 1)) for a in ('x', 'z', 'y'))

        tag = f" ({scene.seut.subtypeId})"
        failed = 0
        for col_type, index, ref_type, ref_index, path in found:
            collections = get_collections(scene)
            ref_col = get_seut_collection(scene, ref_type, ref_col_type=None, type_index=ref_index) if ref_type else None
            if col_type == 'main':
                col = collections['main'][0] if collections.get('main') else create_seut_collection(scene, 'main', None, None)
            else:
                existing = get_cols_by_type(scene, col_type, ref_col)
                col = existing[index] if index in existing else create_seut_collection(scene, col_type, index, ref_col)

            layer = scene.view_layers['SEUT'].layer_collection.children['SEUT' + tag].children[col.name]
            context.view_layer.active_layer_collection = layer
            if import_fbx(self, context, path) != {'FINISHED'}:
                failed += 1
            if col_type != 'main':
                layer.hide_viewport = True

        hkt = find_file(sdk, os.path.splitext(definition.findtext('Model'))[0] + '.hkt')
        if hkt is not None:
            collections = get_collections(scene)
            col = collections['hkt'][0] if collections.get('hkt') else create_seut_collection(
                scene, 'hkt', None, collections['main'][0])
            col.seut.hkt_file = hkt

        remap_materials(self, context)
        sort_collections(scene, context)

        if missing or failed:
            seut_report(self, context, 'WARNING', True, 'W022',
                f"Imported {len(found) - failed} of {len(found) + len(missing)} files of {self.block}. Missing: {', '.join(missing) or 'none'}.",
                "Check these files in the ModSDK folder and the log for import errors.")
        else:
            seut_report(self, context, 'INFO', True, 'I024', f"Imported all {len(found)} files of {self.block}.")
        return {'FINISHED'}


class SEUT_OT_ImportFromSBC(Operator, ImportHelper):
    """Pick a CubeBlocks .sbc file, then a block in it, to import its model, build stages, LODs and collision"""
    bl_idname = "scene.import_from_sbc"
    bl_label = "Import Block from SBC"

    filename_ext = ".sbc"
    filter_glob: StringProperty(default="*.sbc", options={'HIDDEN'})


    def execute(self, context):
        try:
            blocks = read_blocks(self.filepath)
        except (OSError, ET.ParseError) as error:
            seut_report(self, context, 'ERROR', True, 'E057', f"The SBC file could not be read: {error}.", "Pick a CubeBlocks file.")
            return {'CANCELLED'}

        if not blocks:
            seut_report(self, context, 'ERROR', True, 'E057', "The file has no blocks with a model.", "Pick a CubeBlocks file.")
            return {'CANCELLED'}

        bpy.ops.scene.import_sbc_block('INVOKE_DEFAULT', sbc=self.filepath)
        return {'FINISHED'}
