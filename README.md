# SR Tools

This repo was named `sr-drawing-pack` until 2026-12-21 (ADR-157); older docs and records use that name.

**Research stage: not ready for use. Milestones and done criteria are in `docs/SPEC.md`.**

Goal: a drawing editor for Autodesk Fusion designs in the handbuilt-cad sheet style (title block, revision
table, the drawing's own BOM). The app drafts most of the drawing from the model; the engineer has full
control in an editor window opened from Fusion. Output: PDF. The engine writes no DXF; the shop DXF is Fusion's own (ADR-127). Views are made from
a STEP plus sr-export's `bom.json`, in four render modes (ADR-028, ADR-029, ADR-040).

- Milestones and requirements: [docs/SPEC.md](docs/SPEC.md)
- Decisions: [docs/DECISIONS.md](docs/DECISIONS.md)
- Agent rules: [AGENTS.md](AGENTS.md)
- Drawing style rules: [.claude/rules/drawing-style.md](.claude/rules/drawing-style.md)
- Research and test results: [docs/RESEARCH.md](docs/RESEARCH.md)
- External repos referenced (read-only): [docs/REFERENCES.md](docs/REFERENCES.md)

## Drawing engine and Fusion add-in
This repo is the one **SR Tools package** engineers install (ADR-138): SR Drawing ([`SRDrawing/`](SRDrawing), the
engine and editor, joined from sr-drawing-pdf, ADR-065) plus SR Export ([`SRExport/`](SRExport)), SR BOM
([`SRBom/`](SRBom)) and SR Fastener ([`SRFastener/`](SRFastener)), joined from their own repos with full history.
Install guide for engineers: [docs/engine/install.md](docs/engine/install.md). In short: double-click `SR-Tools-Setup.cmd` (ADR-225): it clones this repo, puts `vault.json` in place and links only the
`SRDrawing` folder in Fusion (no junction); SR Drawing switches on the other three from the same clone. It updates itself each time
Fusion closes (ADR-159); `pull.cmd` with Fusion closed updates by hand. Old docs of the joined
add-ins: [docs/addins/](docs/addins).
Tests: `python -m pytest`; repo check: `python tools/check.py`.

License: MIT. See [LICENSE](LICENSE).
