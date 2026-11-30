# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: fix/one-button-flow
Last_Verified_SHA: 5606118
Updated: 2026-11-30 -- Grok Bot, one SR Drawing button, automatic flow, Save to vault in the editor

## Current Goal
- Objective: One toolbar button, SR Drawing, one fixed automatic flow on our engine (part numbers, drawing checks, read, hidden STEP + bom.json, sheet, editor). Save to vault inside the editor. Fusion-drawing path removed. Button rules in AGENTS.md.
- Spec_Ref: ADR-072

## Note for Claude's sessions
- AGENTS.md says Claude owns engine and editor work. Daniel asked Grok directly for this change (2026-11-30), so Grok made it. Touched: SRDrawing.py, drawing_job.py (new), srdp_lifecycle/flow.py, generate_sheet.py (part numbers into the BOM), drawing_editor (Save to vault dialog, Drawing checks list). Removed: sheet_command.py, lifecycle_commands.py, four step icons.

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Daniel restarts Fusion and clicks SR Drawing once (not checked live: STEP export time on a big assembly, one-click start with no dialog).

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-072
- Question_Counter: F5
