"""SR Drawing flow, add-in side (ADR-072): automatic part numbers and drawing checks, and Save to vault in the editor.

Plain Python with no Fusion import, so every rule here is unit-tested. The Fusion glue is lifecycle_fusion.py and
SRDrawing.py next to this package. The vault is reached only through vault_client.
"""
