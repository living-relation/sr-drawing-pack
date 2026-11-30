# Agent rules for sr-export

- This repo is **public**. Never commit secrets, tokens, personal or machine paths, or vendor CAD
  files (STEP, f3d, SLDPRT, and the like). `tools/check.py` scans for these.
- Work on a branch and open a PR. Never commit to `main`. Delete the branch once it is merged.
- Run `python tools/check.py` before every push. CI runs the same check.
- This is the SR Export Fusion add-in. Keep the add-in folder (`SRExport/`) self-contained: the shared
  helper lives in `SRExport/sr_fusion_common/` so a junction of `SRExport` into Fusion's AddIns folder works.
- Do not write assembly instructions such as tightening torque or threadlocker notes.
- Toolbar: one button per add-in, on the SR Tools tab only; workflow steps are automatic, never extra buttons; new buttons need Daniel's OK; flag overlaps at once (see sr-fastener `docs/TEAM-FUSION-ADDINS.md`).
- Live Fusion tests: take the machine's Fusion lock first, and never touch other people's open documents.
  The smoke test closes its own design without saving.
- This is the only agent rules file in the repo. Do not add a CLAUDE.md or any other agent file; put rules here.
- Project memory (notes only: preferences, machine facts, gotchas; no status): <Projects>\_claude\Claude Projects\Working Memory\memory\sr-export\INDEX.md
