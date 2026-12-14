"""Fusion-side add-in code tested without Fusion, through the SR CADLib Fusion API stub (tests/adsk_stub.py)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adsk_stub  # noqa: E402

import fusion_read  # noqa: E402

_NAMES = ('adsk', 'adsk.core', 'adsk.fusion')


@pytest.fixture
def stub():
    saved = {n: sys.modules[n] for n in _NAMES if n in sys.modules}
    adsk_stub.install(sys.modules)
    yield adsk_stub
    for n in _NAMES:
        sys.modules.pop(n, None)
    sys.modules.update(saved)


def test_no_open_document_is_a_clear_error(stub):
    with pytest.raises(RuntimeError, match='no open document'):
        fusion_read._design()


def test_design_of_the_active_document(stub):
    app = stub.Application.get()
    doc = app.documents.add(stub.DocumentTypes.FusionDesignDocumentType)
    got_doc, design = fusion_read._design()
    assert got_doc is doc
    assert design is doc.products.itemByProductType('DesignProductType')


@pytest.mark.parametrize('unit, name', [('InchDistanceUnits', 'in'), ('MillimeterDistanceUnits', 'mm'),
                                        ('CentimeterDistanceUnits', 'cm'), ('FootDistanceUnits', 'ft')])
def test_design_length_units_from_document_settings(stub, unit, name):
    stub.Application.get().documents.add(stub.DocumentTypes.FusionDesignDocumentType)
    _, design = fusion_read._design()
    design.fusionUnitsManager.distanceDisplayUnits = getattr(stub.DistanceUnits, unit)
    assert fusion_read.design_length_units(design) == name


def test_stub_is_removed_after_the_test():
    assert sys.modules.get('adsk') is None or not hasattr(sys.modules['adsk'].fusion, 'TemporaryBRepManager')
