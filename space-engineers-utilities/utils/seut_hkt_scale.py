"""Rescales the collision inside a Havok 2014 binary tagfile (.hkt) without Havok tools."""
import struct, math, os

from bpy.types             import Operator, Panel
from bpy.props             import StringProperty, FloatVectorProperty
from bpy_extras.io_utils   import ImportHelper

class Tagfile:
    def __init__(s, data):
        s.d=data; s.p=0; s.strings=['string','']; s.spans={}; s.classes=[None]; s.objects=[]; s.floats=[]
        assert data[:8]==bytes.fromhex('1e0db0cacefa11d0'),'not a Havok binary tagfile'
        s.p=8; s.version=None
        while s.p<len(data):
            tag=s.int()
            if tag==1: s.version=s.int(); s.sdk=s.string() if s.version>=3 else None
            elif tag==2: s.classdef()
            elif tag==-10 and s.version==5: s.extra=[s.int() for _ in range(5)]
            elif tag in (3,4): s.obj()
            elif tag==7: break
            else: raise ValueError(f'tag {tag} at {s.p}')
    def byte(s): b=s.d[s.p]; s.p+=1; return b
    def int(s):
        b=s.byte(); neg=b&1; v=(b&0x7f)>>1; sh=6
        while b&0x80: b=s.byte(); v|=(b&0x7f)<<sh; sh+=7
        return -v if neg else v
    def string(s):
        n=s.int()
        if n<=0: return s.strings[-n]
        v=s.d[s.p:s.p+n].decode('latin1'); s.p+=n; s.strings.append(v); return v
    def classdef(s):
        name=s.string(); ver=s.int(); parent=s.int(); members=[]
        for _ in range(s.int()):
            mn=s.string(); t=s.int(); tup=s.int() if t&0x20 else 0
            cn=s.string() if (t&0xf) in (8,9) else None
            members.append((mn,t,tup,cn))
        base=s.classes[parent]
        s.classes.append((name,(base[1] if base else [])+members))
    def bits(s,n):
        raw=s.d[s.p:s.p+(n+7)//8]; s.p+=len(raw); return [bool(raw[i//8]>>(i%8)&1) for i in range(n)]
    def real(s,n):
        off=s.p; v=struct.unpack_from(f'<{n}f',s.d,off); s.p+=4*n; s.floats.extend(range(off,off+4*n,4)); return [off,list(v)]
    def obj(s):
        cls=s.classes[s.int()]; rec={'_class':cls[0]}; s.objects.append(rec)
        pres=s.bits(len(cls[1]))
        for m,on in zip(cls[1],pres):
            if on: rec[m[0]]=s.value(m[1],m[2],m[3])
    def value(s,t,tup,cn):
        b=t&0xf
        if t&0x10: return s.array(b,s.int(),cn)
        if t&0x20: return s.array(b,tup,cn)
        if b==1: return s.byte()
        if b==2: return s.int()
        if b==3: return s.real(1)
        if 4<=b<=7: return s.real({4:4,5:8,6:12,7:16}[b])
        if b in (8,): return ('ref',s.int())
        if b==9: return s.struct(cn)
        if b==10: return s.string()
        raise ValueError(f'type {t} at {s.p}')
    def cls(s,name): return next(c for c in s.classes[1:] if c[0]==name)
    def struct(s,cn):
        c=s.cls(cn); rec={'_class':cn}
        for m,on in zip(c[1],s.bits(len(c[1]))):
            if on: rec[m[0]]=s.value(m[1],m[2],m[3])
        return rec
    def array(s,b,n,cn):
        if b==1: v=s.d[s.p:s.p+n]; s.p+=n; return list(v)
        if b==2:
            if s.version>=3: s.int()
            out=[]; sp=[]
            for _ in range(n): a=s.p; out.append(s.int()); sp.append((a,s.p))
            s.spans[id(out)]=sp; return out
        if b==3: return [s.real(1) for _ in range(n)]
        if 4<=b<=7:
            k={4:4,5:8,6:12,7:16}[b]
            if b==4 and s.version>=2: k=s.int()
            return [s.real(k) for _ in range(n)]
        if b==8: return [('ref',s.int()) for _ in range(n)]
        if b==10: return [s.string() for _ in range(n)]
        if b==9:
            c=s.cls(cn); recs=[{'_class':cn} for _ in range(n)]
            for m,on in zip(c[1],s.bits(len(c[1]))):
                if not on: continue
                mb=m[1]&0xf
                if not m[1]&0x30 and mb in (1,2,3,8,10,4,5,6,7):
                    if mb==2 and s.version>=3: s.int()
                    if mb==4 and s.version>=2:
                        k=s.int(); vals=[s.real(k) for _ in range(n)]
                    else: vals=[s.value(m[1],0,m[3]) for _ in range(n)]
                elif not m[1]&0x30 and mb==9: vals=s.array(9,n,m[3])
                else: vals=[s.value(m[1],m[2],m[3]) for _ in range(n)]
                for r,v in zip(recs,vals): r[m[0]]=v
            return recs
        raise ValueError(f'array {b}')


SUPPORTED = {'hkpBoxShape', 'hkpConvexVerticesShape', 'hkpConvexTranslateShape'}


def encode_int(v):
    neg, v = (1, -v) if v < 0 else (0, v)
    out = [((v & 0x3f) << 1) | neg]
    v >>= 6
    while v:
        out[-1] |= 0x80
        out.append(v & 0x7f)
        v >>= 7
    return bytes(out)


def _inset(v, planes, radius):
    """Offset from a shrunk hull vertex to the corner formed by the faces next to it."""
    a = [[1e-6 if r == c else 0.0 for c in range(3)] + [0.0] for r in range(3)]
    for p in planes:
        distance = sum(p[i] * v[i] for i in range(3)) + p[3]
        if distance > -1.5 * radius:
            for r in range(3):
                for c in range(3):
                    a[r][c] += p[r] * p[c]
                a[r][3] -= p[r] * distance
    for c in range(3):
        for r in range(3):
            if r != c:
                f = a[r][c] / a[c][c]
                a[r] = [x - f * y for x, y in zip(a[r], a[c])]
    return [a[i][3] / a[i][i] for i in range(3)]


def scale_hkt(data: bytes, scale) -> bytes:
    """Returns a copy of the HKT scaled by (x, y, z) given in Blender axes."""

    if len(scale) != 3 or any(not math.isfinite(v) or v <= 0 for v in scale):
        raise ValueError('Scale factors must be positive numbers')
    try:
        t = Tagfile(data)
    except (IndexError, KeyError, AssertionError, struct.error, StopIteration) as e:
        raise ValueError(f'Cannot read this HKT: {e!r}')

    shapes = {o['_class'] for o in t.objects if o['_class'].endswith('Shape')}
    if not shapes or shapes - SUPPORTED:
        raise ValueError(f"Unsupported collision shapes: {sorted(shapes - SUPPORTED) or 'none found'}")

    if all(v == 1 for v in scale):
        return bytes(data)

    out = bytearray(data)
    done = set()

    def put(field, values):
        if field[0] not in done:
            done.add(field[0])
            struct.pack_into(f'<{len(values)}f', out, field[0], *values)

    def mul(field, s):
        put(field, [v * s[i] if i < 3 else v for i, v in enumerate(field[1])])

    # Which world axis each local axis of a rigid body points along
    bodies = [o for o in t.objects if o['_class'] == 'hkpRigidBody']
    local_scales = set()
    for body in bodies:
        m = body['motion']['motionState']['transform'][1]
        local = []
        for c in range(3):
            column = [abs(v) for v in m[c * 4:c * 4 + 3]]
            axis = column.index(max(column))
            if max(column) < 0.999 and len(set(scale)) > 1:
                raise ValueError('A rigid body is rotated off-axis: only uniform scaling is safe')
            local.append(scale[axis])
        local_scales.add(tuple(local))
    if len(local_scales) != 1:
        raise ValueError('Rigid bodies have different orientations: only uniform scaling is supported')
    s = local_scales.pop()
    biggest = max(s)

    for o in t.objects:
        kind = o['_class']
        if kind == 'hkpConvexTranslateShape':
            mul(o['translation'], s)
        elif kind == 'hkpBoxShape':
            r = o['radius'][1][0]
            outer = [(o['halfExtents'][1][i] + r) * s[i] for i in range(3)]
            # Very small results need a thinner convex radius, or the box would invert
            new_r = min(r, min(outer) * 0.5)
            half = [v - new_r for v in outer]
            put(o['radius'], [new_r])
            put(o['halfExtents'], half + [min(half)])
        elif kind == 'hkpConvexVerticesShape':
            r = o['radius'][1][0]
            shrink = min(1.0, min(s))
            put(o['radius'], [r * shrink])
            planes = [p[1] for p in o['planeEquations']]
            low, high = [math.inf] * 3, [-math.inf] * 3
            for block in o['rotatedVertices']:
                values = list(block[1])
                for k in range(4):
                    v = [values[k], values[4 + k], values[8 + k]]
                    inset = _inset(v, planes, r)
                    for i in range(3):
                        values[i * 4 + k] = (v[i] + inset[i]) * s[i] - inset[i] * shrink
                        low[i] = min(low[i], values[i * 4 + k])
                        high[i] = max(high[i], values[i * 4 + k])
                put(block, values)
            put(o['aabbHalfExtents'], [(high[i] - low[i]) / 2 for i in range(3)] + [0.0])
            put(o['aabbCenter'], [(high[i] + low[i]) / 2 for i in range(3)] + [0.0])
            for plane in o['planeEquations']:
                n = [plane[1][i] / s[i] for i in range(3)]
                length = math.sqrt(sum(v * v for v in n))
                put(plane, [v / length for v in n] + [plane[1][3] / length])
        elif kind == 'hkpRigidBody':
            motion = o['motion']
            state = motion['motionState']
            m = state['transform']
            put(m, m[1][:12] + [m[1][12 + i] * scale[i] for i in range(3)] + m[1][15:])
            swept = state['sweptTransform']
            mul(swept[0], scale)
            mul(swept[1], scale)
            mul(swept[4], s)
            put(state['objectRadius'], [state['objectRadius'][1][0] * biggest])
            inv = motion['inertiaAndMassInv'][1]
            put(motion['inertiaAndMassInv'],
                [inv[i] * 2 / (s[(i + 1) % 3] ** 2 + s[(i + 2) % 3] ** 2) for i in range(3)] + inv[3:])

    # The embedded scene (not the physics) keeps vertex positions as float bit patterns in int arrays
    edits = []
    for o in t.objects:
        if o['_class'] == 'hkxNode':
            for key in o.get('keyFrames', []):
                put(key, key[1][:12] + [key[1][12 + i] * s[i] for i in range(3)] + key[1][15:])
        elif o['_class'] == 'hkxVertexBuffer':
            vectors = o['data'].get('vectorData', [])
            if not vectors or len(vectors) % 8:
                continue
            spans = t.spans[id(vectors)]
            for v in range(len(vectors) // 8):
                for i in range(3):
                    at = v * 8 + i
                    value = struct.unpack('<f', struct.pack('<i', vectors[at]))[0] * s[i]
                    edits.append((*spans[at], encode_int(struct.unpack('<i', struct.pack('<f', value))[0])))

    # Splice from the end so earlier offsets stay valid (the format stores no offsets)
    for start, end, new in sorted(edits, reverse=True):
        out[start:end] = new
    return bytes(out)


def collision_bounds(data: bytes):
    """Outer bounds of the collision in Blender axes."""
    t = Tagfile(data)
    obj = lambda ref: t.objects[ref[1] - 1]
    points = []
    for body in (o for o in t.objects if o['_class'] == 'hkpRigidBody'):
        m = body['motion']['motionState']['transform'][1]
        shape = obj(body['collidable']['shape'])
        offset = [0.0, 0.0, 0.0]
        if shape['_class'] == 'hkpConvexTranslateShape':
            offset = shape['translation'][1][:3]
            shape = obj(shape['childShape']['childShape'])
        r = shape['radius'][1][0]
        if shape['_class'] == 'hkpBoxShape':
            h = shape['halfExtents'][1]
            local = [[(h[i] + r) * (1 if k >> i & 1 else -1) for i in range(3)] for k in range(8)]
        else:
            c, h = shape['aabbCenter'][1], shape['aabbHalfExtents'][1]
            local = [[c[i] + (h[i] + r) * (1 if k >> i & 1 else -1) for i in range(3)] for k in range(8)]
        for p in local:
            p = [p[i] + offset[i] for i in range(3)]
            points.append([sum(m[c * 4 + a] * p[c] for c in range(3)) + m[12 + a] for a in range(3)])
    return [(min(p[a] for p in points), max(p[a] for p in points)) for a in range(3)]


class SEUT_OT_ScaleHKT(Operator, ImportHelper):
    """Creates a rescaled copy of an existing HKT collision file. The original is not changed"""
    bl_idname = "wm.seut_scale_hkt"
    bl_label = "Rescale HKT Collision"

    filename_ext = ".hkt"
    filter_glob: StringProperty(default="*.hkt", options={'HIDDEN'})
    scale: FloatVectorProperty(name="Scale (X, Y, Z)", size=3, default=(1.0, 1.0, 1.0), min=0.001, precision=4)

    def execute(self, context):
        stem = os.path.splitext(self.filepath)[0]
        target, number = f"{stem}_scaled.hkt", 1
        while os.path.exists(target):
            number += 1
            target = f"{stem}_scaled_{number}.hkt"

        try:
            with open(self.filepath, 'rb') as file:
                result = scale_hkt(file.read(), tuple(self.scale))
            with open(target, 'xb') as file:
                file.write(result)
        except (OSError, ValueError) as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}

        size = [round(high - low, 3) for low, high in collision_bounds(result)]
        self.report({'INFO'}, f"Saved {target} (collision size {size[0]} x {size[1]} x {size[2]} m)")
        return {'FINISHED'}


class SEUT_PT_Panel_ScaleHKT(Panel):
    """Creates the panel for rescaling HKT files"""
    bl_idname = "SEUT_PT_Panel_ScaleHKT"
    bl_label = "Rescale HKT"
    bl_category = "SEUT"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        self.layout.operator('wm.seut_scale_hkt', icon='MOD_PHYSICS')
