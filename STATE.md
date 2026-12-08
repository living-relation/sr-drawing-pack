# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main
Last_Verified_SHA: 86a8786
Updated: 2026-12-08 -- Claude Code (SparkCAD project thread), S8a viewer retire plan (ADR-105), Spark-Robotic ownership rule (ADR-106), add-in Save to vault to sparkCAD (ADR-107)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": the SR Drawing button makes the whole first package (ADR-085)
  on exact lines (ADR-083), BOM per N4 (ADR-088), proven on the ADR-080 test set. The vault lives in the IAP
  sparkCAD module (N3a, branch Dan_SparkCAD-Module); this repo keeps the add-in, engine and editor.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-091; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none.

## Next Single Step
- [NEXT] ADR-085 install-step sheets from the plan (ADR-091 finder built): exploded views, trail lines, balloons,
  plan saved in the drawing file, wired to the button; tested on FH-200, AOI and RTR V2.

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-107
- Last_Cleanup: 2026-11-30 @ 3bc0a49
- Question_Counter: S9
