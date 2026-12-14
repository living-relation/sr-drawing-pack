# Add-in buttons and workflow (always on)

The full rules are in `AGENTS.md` "Buttons and workflow" (ADR-072). In short:
- One toolbar button per add-in, SR Tools tab only: SR Drawing, and the bundled SR Export, SR BOM and SR Fastener
  (one SR Tools package, ADR-138; `addins-bundled.md`). No new button, command or dialog without Daniel's explicit OK.
- Workflow steps are automatic and internal, in one fixed order (`SRDrawing/drawing_job.py`). A SPEC or ADR step is
  not a button; follow each step's label in `docs/SPEC.md`.
- Engineer-decided actions (Save, Save to vault, export) live inside the drawing editor.
- Our engine only; never a path on Fusion's drawing engine.
- One path per result: delete the replaced path in the same PR and update the ADRs and SPEC rows it obsoletes.
- Flag any overlap or duplicate path to Daniel at once; do not build on it.
