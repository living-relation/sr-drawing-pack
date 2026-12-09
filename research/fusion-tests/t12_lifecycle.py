"""SUPERSEDED by ADR-072 (the buttons are gone; flow.get_part_numbers / make_drawing no longer exist). Kept as the
record of the 2026-11-30 run. Live test of the lifecycle buttons' work (Get part numbers, Make drawing, Save to vault) on a scratch design.

Run inside local desktop Fusion through the Fusion MCP `script` call, holding the fusion-desktop lock. Fusion scripts
do not see the shell's environment, so the caller puts three lines in front of this file:
    SRDP_ADDIN = r'<scratch clone>/SRDrawing'
    SREXPORT_DIR = r'<sr-export clone>/SRExport'
    OUT = r'<scratch folder>'
Makes a new direct-modelling design (a top assembly with a plate, a sub-assembly with a pin, and a hardware-named
screw), runs the three flows against a test vault in OUT/vault, writes OUT/live.json, then closes the new design
without saving. Never touches any other document.
"""
import json
import os
import sys
import time
import traceback

import adsk.core
import adsk.fusion

SRDP_ADDIN = globals().get('SRDP_ADDIN', '')
SREXPORT_DIR = globals().get('SREXPORT_DIR', '')
OUT = globals().get('OUT', '')


def _box(comp, name, x, y, z, dx, dy, dz):
    tb = adsk.fusion.TemporaryBRepManager.get()
    obb = adsk.core.OrientedBoundingBox3D.create(adsk.core.Point3D.create(x, y, z), adsk.core.Vector3D.create(1, 0, 0),
                                                 adsk.core.Vector3D.create(0, 1, 0), dx, dy, dz)
    body = comp.bRepBodies.add(tb.createBox(obb))
    body.name = name
    return body


def _new_comp(parent, name, x=0.0):
    m = adsk.core.Matrix3D.create()
    m.translation = adsk.core.Vector3D.create(x, 0, 0)
    occ = parent.occurrences.addNewComponent(m)
    occ.component.name = name
    return occ


def build(design):
    design.designType = adsk.fusion.DesignTypes.DirectDesignType
    root = design.rootComponent
    plate = _new_comp(root, 'Plate')
    _box(plate.component, 'plate', 0, 0, 0, 8, 5, 1)
    plate.component.description = 'Base plate'
    m2 = adsk.core.Matrix3D.create()
    m2.translation = adsk.core.Vector3D.create(0, 8, 0)
    root.occurrences.addExistingComponent(plate.component, m2)          # two plates at the top level
    arm = _new_comp(root, 'Arm', 12)
    pin = _new_comp(arm.component, 'Pin')
    _box(pin.component, 'pin', 12, 0, 0, 1, 1, 4)
    screw = _new_comp(root, 'SHCS M3x8', 20)
    _box(screw.component, 'screw', 20, 0, 0, 0.3, 0.3, 0.8)
    screw.component.partNumber = '91292A111'
    screw.component.description = 'Socket head screw'
    return root


def run(_context):
    app = adsk.core.Application.get()
    result = {'started': time.strftime('%Y-%m-%d %H:%M:%S')}
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        if SRDP_ADDIN not in sys.path:
            sys.path.insert(0, SRDP_ADDIN)
        for name in [n for n in sys.modules if n.startswith('srdp_lifecycle') or n == 'lifecycle_fusion']:
            del sys.modules[name]
        import lifecycle_fusion as lf
        from srdp_lifecycle import flow, handover
        tests_dir = os.path.join(os.path.dirname(SRDP_ADDIN), 'tests')   # U1: the fake vault is test-only
        if tests_dir not in sys.path:
            sys.path.insert(0, tests_dir)
        from fake_vault import FakeVault
        design = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
        build(design)
        vault = FakeVault(os.path.join(OUT, 'vault'))
        recs = lf.component_records(design)
        result['records'] = [{k: r[k] for k in ('name', 'part_number', 'is_root', 'has_children', 'material',
                                                'material_soft')} for r in recs]
        t = time.perf_counter()
        got = flow.get_part_numbers(recs, vault, 'claude-S1', lambda n: lf.write_numbers(design, n))
        result['numbers'] = got
        result['numbers_s'] = round(time.perf_counter() - t, 2)
        comps = lf.components_by_id(design)
        result['fusion_part_numbers'] = {c.name: c.partNumber for c in comps.values()}
        lf.save_choice(comps[[r['id'] for r in recs if r['name'] == 'Arm'][0]], 'made', 'SUB')
        result['choice_read_back'] = [r['kind_override'] for r in lf.component_records(design) if r['name'] == 'Arm']
        t = time.perf_counter()
        made = flow.make_drawing(lf.component_records(design), os.path.join(OUT, 'drawings'),
                                 lambda p: lf.export_step(design, p),
                                 lambda s: lf.write_sidecar(design, s, SREXPORT_DIR), render_mode='Exact Lines')
        result['make_s'] = round(time.perf_counter() - t, 2)
        result['problems'] = made['problems']
        result['handover'] = made['handover']
        result['step_schema'] = handover.step_schema(made['step'])
        with open(os.path.join(made['folder'], made['handover']['part_number'] + '.pdf'), 'w') as f:
            f.write('%PDF-1.4 stand-in')
        saved = flow.save_to_vault(made['handover_path'], ['drawing_pdf'], {}, os.path.join(OUT, 'packages'), vault)
        result['save'] = {'folder': saved['folder'], 'message': saved['message'],
                          'files': sorted(os.listdir(saved['folder'])),
                          'stored': sorted(os.listdir(saved['upload']['stored'])) if saved['upload'] else None}
    except Exception:
        result['error'] = traceback.format_exc()
    finally:
        result['modified'] = doc.isModified
        doc.close(False)
        with open(os.path.join(OUT, 'live.json'), 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=1)
