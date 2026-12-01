# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: spark_research/vault-upload-8f32
Last_Verified_SHA: see PR head
Updated: 2026-12-01 -- Cursor (Internal Apps worker, vault upload call)

## Current Goal
- Objective: Save to vault posts the package to the EasyPDM fork's POST /api/packages (V2): HttpVault.upload sends the hand-over as field handover and every listed file as field files, with the add-in's vault login; made children whose package folder sits beside the parent's are saved first.
- Spec_Ref: docs/SPEC.md step 6 (Save to vault), ADR-063, ADR-072

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Merge when CI is green; then Daniel clicks the add-in live once against a running vault (BACKLOG S1).

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-077
- Question_Counter: G5
