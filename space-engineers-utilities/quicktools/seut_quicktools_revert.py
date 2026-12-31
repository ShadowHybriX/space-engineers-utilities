"""Remembers the models as they were before the first resize, so that it can be undone at any time.
Kept in a text block and spare meshes, not in custom properties, so that nothing ends up in the exported files"""
import bpy
import json

from mathutils import Matrix


STATE = '.seut-scale-original'


def load_state():
    text = bpy.data.texts.get(STATE)
    return json.loads(text.as_string()) if text is not None else None


def save_state(state):
    text = bpy.data.texts.get(STATE) or bpy.data.texts.new(STATE)
    text.clear()
    text.write(json.dumps(state))


def flatten(matrix) -> list:
    return [v for row in matrix for v in row]


def unflatten(values) -> Matrix:
    return Matrix([values[i:i + 4] for i in range(0, 16, 4)])


def capture(scenes, preview_tag: str) -> dict:
    """Records the original sizes. Only the first call for a file does anything"""

    state = load_state()
    if state is not None:
        return state

    state = {'objects': {}, 'scenes': {}, 'hkt': {}, 'keys': 1.0}
    for scene in scenes:
        state['scenes'][scene.name] = {
            'grid': scene.seut.gridScale,
            'box': [scene.seut.bBox_X, scene.seut.bBox_Y, scene.seut.bBox_Z]}
        for obj in scene.objects:
            if not obj.seut.linked and preview_tag not in obj:
                state['objects'][obj.name] = {
                    'basis': flatten(obj.matrix_basis),
                    'inverse': flatten(obj.matrix_parent_inverse),
                    'mesh': None}
        for col in scene.collection.children_recursive:
            if col.seut.col_type == 'hkt' and col.seut.hkt_file:
                state['hkt'][col.name] = col.seut.hkt_file

    save_state(state)
    return state


def remember_mesh(obj):
    """Keeps a copy of a mesh before its vertices are changed"""

    state = load_state()
    if state is None or obj.name not in state['objects'] or state['objects'][obj.name]['mesh']:
        return

    backup = obj.data.copy()
    backup.name = f"seut_original_{obj.name}"
    backup.use_fake_user = True
    state['objects'][obj.name]['mesh'] = backup.name
    save_state(state)
