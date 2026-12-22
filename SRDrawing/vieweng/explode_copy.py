"""The model as sparkCAD's explode planner reads it (ADR-123): a light binary glTF (GLB) view copy of the STEP, in the
format sparkCAD's view worker writes (IAP infra/server-setup/scad_view_convert.py, read by viewer3d/data/view-copy.ts),
with one node per solid in the engine's own solid order. So the planner's part `p<i>` is the engine's solid i, the
same solid list every view is drawn from (xq.load_shape), and an exploded view moves exactly those solids.

What the copy holds, as sparkCAD's reader expects:
  - one mesh per solid, triangles in model millimetres, Z up (no glTF axis change), meshed with the server's own
    sizes (LINEAR_RATIO of the solid's box diagonal, at least LINEAR_MIN_MM, ANGULAR_RAD), so the planner sees the
    same kind of mesh it plans on the server;
  - mesh.extras.brepFaces = [first, last, ...] triangle ranges, one pair per B-rep face;
  - a node tree that mirrors the STEP's assembly tree (the planner's groups are its top subassemblies), each solid a
    leaf under the assembly instances it sits in, with the component name.
Each solid is meshed on a copy, so the triangles the views are drawn from are never changed.
"""
import json
import math
import os
import struct
from array import array

LINEAR_RATIO = 0.002   # the server's view copy (scad_view_convert.py)
LINEAR_MIN_MM = 0.01
ANGULAR_RAD = 0.35
GENERATOR = 'SR Drawing explode copy 1'
TREE_TAG = 't1'
_GL_FLOAT, _GL_UINT, _GL_ARRAY, _GL_INDEX = 5126, 5125, 34962, 34963


def read_tree(path):
    """One assembly path per solid, in the order xq._read_xcaf lists the solids: [[[key, name], ...], ...], each
    path from the top assembly instance down to the solid's own component (key: a unique id of the instance).
    Empty paths for a file read without assembly data."""
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDF import TDF_Label, TDF_Tool
    from OCP.TCollection import TCollection_AsciiString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool
    from OCP.collections import Sequence_TDF_Label

    app = XCAFApp_Application.GetApplication_s()
    doc = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    app.NewDocument(TCollection_ExtendedString('MDTV-XCAF'), doc)
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    if reader.ReadFile(path) != IFSelect_ReturnStatus.IFSelect_RetDone:
        return []
    reader.Transfer(doc)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    paths = []

    def label_name(label):
        attr = TDataStd_Name()
        if label.FindAttribute(TDataStd_Name.GetID_s(), attr):
            return attr.Get().ToExtString()
        return ''

    def entry(label):
        s = TCollection_AsciiString()
        TDF_Tool.Entry_s(label, s)
        return s.ToCString()

    # The same walk as xq._read_xcaf, so the solids come in the same order; it also keeps each solid's path.
    def walk(label, parent, inherited, path):
        name = label_name(label) or inherited
        if XCAFDoc_ShapeTool.IsReference_s(label):
            referred = TDF_Label()
            if XCAFDoc_ShapeTool.GetReferredShape_s(label, referred):
                inst = XCAFDoc_ShapeTool.GetLocation_s(label)
                here = path + [['%s/%d' % (entry(label), len(paths)), name]]
                walk(referred, parent.Multiplied(inst), name, here)
            return
        kids = Sequence_TDF_Label()
        if XCAFDoc_ShapeTool.GetComponents_s(label, kids, False) and kids.Length():
            for index in range(1, kids.Length() + 1):
                walk(kids.Value(index), parent, name, path)
            return
        shape = tool.GetShape_s(label)
        if shape is None or shape.IsNull():
            return
        explorer = TopExp_Explorer(shape.Located(parent), TopAbs_SOLID)
        while explorer.More():
            paths.append(path[:-1] if path else [])
            explorer.Next()

    free = Sequence_TDF_Label()
    tool.GetFreeShapes(free)
    for index in range(1, free.Length() + 1):
        walk(free.Value(index), TopLoc_Location(), '', [])
    return paths


def cached_tree(step, sha=None):
    """read_tree, kept beside the engine's STEP cache by the file's fingerprint (a big STEP reads in tens of
    seconds)."""
    from vieweng.xq import _hash, cache_dir, put, scratch
    sha = sha or _hash(step)
    path = os.path.join(cache_dir(), '%s.%s.tree.json' % (sha, TREE_TAG))
    if os.path.isfile(path):
        try:
            with open(path, encoding='utf-8') as handle:
                return json.load(handle)
        except (OSError, ValueError):
            pass
    tree = read_tree(step)
    tmp = scratch(path)
    with open(tmp, 'w', encoding='utf-8') as handle:
        json.dump(tree, handle)
    put(tmp, path)
    return tree


def _mesh_solid(solid):
    """(positions, indices, faces) of one solid, meshed on a copy with the server's sizes."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.Bnd import Bnd_Box
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    cast = getattr(TopoDS, 'Face_s', None) or TopoDS.Face
    shape = BRepBuilderAPI_Copy(solid, True, False).Shape()
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    if box.IsVoid():
        return None
    a, b = box.CornerMin(), box.CornerMax()
    diag = math.sqrt((b.X() - a.X()) ** 2 + (b.Y() - a.Y()) ** 2 + (b.Z() - a.Z()) ** 2)
    BRepMesh_IncrementalMesh(shape, max(diag * LINEAR_RATIO, LINEAR_MIN_MM), False, ANGULAR_RAD, True)
    pos = array('f')
    idx = array('I')
    faces = []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = cast(exp.Current())
        exp.Next()
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is None or tri.NbTriangles() == 0:
            continue
        trsf = loc.Transformation()
        ident = loc.IsIdentity()
        base = len(pos) // 3
        for i in range(1, tri.NbNodes() + 1):
            p = tri.Node(i)
            if not ident:
                p = p.Transformed(trsf)
            pos.extend((p.X(), p.Y(), p.Z()))
        rev = face.Orientation() == TopAbs_REVERSED
        first = len(idx) // 3
        for i in range(1, tri.NbTriangles() + 1):
            t1, t2, t3 = tri.Triangle(i).Get()
            if rev:
                t2, t3 = t3, t2
            idx.extend((base + t1 - 1, base + t2 - 1, base + t3 - 1))
        faces.extend((first, len(idx) // 3 - 1))
    if not idx:
        # No triangles (a degenerate body): one tiny triangle at its box centre keeps part ids in step with solids.
        c = ((a.X() + b.X()) / 2, (a.Y() + b.Y()) / 2, (a.Z() + b.Z()) / 2)
        d = max(diag * 1e-6, 1e-6)
        pos.extend((c[0], c[1], c[2], c[0] + d, c[1], c[2], c[0], c[1] + d, c[2]))
        idx.extend((0, 1, 2))
    return pos, idx, faces


class _Glb(object):
    def __init__(self):
        self.bin = bytearray()
        self.views, self.accessors, self.meshes, self.nodes = [], [], [], []

    def _view(self, data, target):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.views.append({'buffer': 0, 'byteOffset': len(self.bin), 'byteLength': len(data), 'target': target})
        self.bin.extend(data)
        return len(self.views) - 1

    def mesh(self, name, pos, idx, faces):
        n = len(pos) // 3
        lo = [min(pos[k::3]) for k in range(3)]
        hi = [max(pos[k::3]) for k in range(3)]
        pv = self._view(pos.tobytes(), _GL_ARRAY)
        self.accessors.append({'bufferView': pv, 'componentType': _GL_FLOAT, 'count': n, 'type': 'VEC3',
                               'min': lo, 'max': hi})
        pa = len(self.accessors) - 1
        iv = self._view(idx.tobytes(), _GL_INDEX)
        self.accessors.append({'bufferView': iv, 'componentType': _GL_UINT, 'count': len(idx), 'type': 'SCALAR'})
        ia = len(self.accessors) - 1
        self.meshes.append({'name': name, 'primitives': [{'attributes': {'POSITION': pa}, 'indices': ia}],
                            'extras': {'brepFaces': list(faces)}})
        return len(self.meshes) - 1

    def node(self, name, mesh=None, children=None):
        n = {'name': name}
        if mesh is not None:
            n['mesh'] = mesh
        if children:
            n['children'] = children
        self.nodes.append(n)
        return len(self.nodes) - 1

    def write(self, out, roots, extras):
        while len(self.bin) % 4:
            self.bin.append(0)
        gltf = {'asset': {'version': '2.0', 'generator': GENERATOR, 'extras': extras}, 'scene': 0,
                'scenes': [{'nodes': roots}], 'nodes': self.nodes, 'meshes': self.meshes,
                'accessors': self.accessors, 'bufferViews': self.views, 'buffers': [{'byteLength': len(self.bin)}]}
        js = json.dumps(gltf, separators=(',', ':')).encode('utf-8')
        js += b' ' * ((4 - len(js) % 4) % 4)
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        from vieweng.xq import put, scratch
        tmp = scratch(out)
        with open(tmp, 'wb') as fh:
            fh.write(struct.pack('<4sII', b'glTF', 2, total))
            fh.write(struct.pack('<I4s', len(js), b'JSON'))
            fh.write(js)
            fh.write(struct.pack('<I4s', len(self.bin), b'BIN\x00'))
            fh.write(self.bin)
        if not put(tmp, out):
            raise RuntimeError('the 3D copy is in use by another window; try again')
        return total


def solids_of(step, sha=None):
    """(solids, names, paths): the engine's solid list for the STEP (the one every view is drawn from) with each
    solid's component name and assembly path. Paths are flat ([]) when the tree does not line up with the solids."""
    from vieweng.xq import _hash, _solid_list, _solids, load_shape
    sha = sha or _hash(step)
    shape, _s, _from_step, names = load_shape(step, sha)
    solids = _solid_list(_solids(shape)) or [shape]
    tree = cached_tree(step, sha)
    if len(tree) != len(solids):
        tree = [[] for _ in solids]
    names = list(names) if len(names) == len(solids) else [''] * len(solids)
    return solids, names, tree


def write_view_copy(step, out, sha=None):
    """Write the planner's view copy of `step` to `out` (.glb). Returns {'parts', 'bytes', 'hardware': [part ids],
    'names': [...]}; part id `p<i>` is solid i."""
    from sheet2d.meshparts import is_hardware
    solids, names, tree = solids_of(step, sha)
    glb = _Glb()
    roots = []
    open_nodes = {}   # instance key -> node record {'name', 'children'}
    top = {'children': roots}

    def parent_of(path):
        here = top
        for key, name in path:
            rec = open_nodes.get(key)
            if rec is None:
                rec = {'name': name, 'children': [], 'index': None}
                open_nodes[key] = rec
                here['children'].append(rec)
            here = rec
        return here

    leaves = []
    for i, solid in enumerate(solids):
        meshed = _mesh_solid(solid)
        if meshed is None:
            meshed = (array('f', [0, 0, 0, 1e-6, 0, 0, 0, 1e-6, 0]), array('I', [0, 1, 2]), [])
        pos, idx, faces = meshed
        name = names[i] or 'Part %d' % (i + 1)
        rec = {'name': name, 'mesh': glb.mesh(name, pos, idx, faces), 'children': None}
        parent_of(tree[i])['children'].append(rec)
        leaves.append(rec)

    def emit(rec):
        kids = [emit(c) for c in (rec.get('children') or [])]
        return glb.node(rec['name'], mesh=rec.get('mesh'), children=kids or None)

    root_ids = [emit(r) for r in roots]
    size = glb.write(out, root_ids, {'units': 'mm', 'generator': GENERATOR, 'parts': len(solids)})
    return {'parts': len(solids), 'bytes': size, 'names': names,
            'hardware': ['p%d' % i for i, n in enumerate(names) if is_hardware(n)]}


def solid_boxes(glb):
    """[((x, y, z) low, high)] of each solid of a view copy, in solid order (mesh i is solid i), from its header."""
    with open(glb, 'rb') as fh:
        size = struct.unpack('<12xII', fh.read(20))[0]
        gltf = json.loads(fh.read(size))
    boxes = [gltf['accessors'][m['primitives'][0]['attributes']['POSITION']] for m in gltf['meshes']]
    return [(b['min'], b['max']) for b in boxes]
