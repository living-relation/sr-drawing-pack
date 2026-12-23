# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: living-relation/project-thread-bb8y11
Last_Verified_SHA: fcae48b
Updated: 2026-12-22 -- Claude Code: engine v0.2.1 release prep (VERSION 0.2.1, server lock re-made in a clean Ubuntu 24.04)

## Current Goal
- Objective: engine release v0.2.1 for sparkCAD go-live (docs/engine/RELEASE.md steps 1 to 3); the tag (step 4) waits for the owner's yes, asked as X2 by the coordinator.
- Spec_Ref: docs/engine/RELEASE.md; ADR-115; IAP docs/spark_cad_design/GO-LIVE.md step 4

## Active Blocker
- Status: BLOCKED
- Detail: HOLD this PR until the owner's yes for the tag. A release VERSION on main blocks Save to vault on every PC while the server still runs v0.2.0 (engine_version.check), so merge, tag and the bump to 0.2.2-dev go back to back.

## Next Single Step
- [NEXT] On the owner's yes: re-make the lock if Ubuntu moved, merge this PR, batch into main, tag v0.2.1, set VERSION 0.2.2-dev, then run the IAP pin helper (project files go-live/pin-engine.sh v0.2.1).

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-115 (engine release contract)
