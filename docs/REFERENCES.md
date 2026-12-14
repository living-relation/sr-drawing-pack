# External references (read-only)

Nothing in these repos is modified. Code may be copied into this repo and changed here, subject to
each license. Local clones of the third-party repos live in `research/_local/refs/` (git-ignored).

## Daniel's own repos (read-only sources)

| Repo | Use here |
|---|---|
| https://github.com/living-relation/handbuilt-cad | Drawing engine (`drawing/`), rev letters, drawing rules, render tools. The output style to match. |
| https://github.com/living-relation/sr-bom | Joined into this repo (`SRBom/`, ADR-138); archived |
| https://github.com/living-relation/sr-drawing-pdf | Archived. Joined into this repo with full history (ADR-065); its code is `SRDrawing/` here. |
| https://github.com/living-relation/sr-export | Joined into this repo (`SRExport/`, ADR-138); archived |
| https://github.com/living-relation/sr-fastener | Joined into this repo (`SRFastener/`, ADR-138); archived |
| https://github.com/living-relation/sr-cadlib | Moved into handbuilt-cad `fusion/sr-cadlib/` with its history (2026-12-14, Z4a); archived. Agent helper library for Fusion scripts; its Fusion API stub is copied here as `tests/adsk_stub.py` |
| https://github.com/living-relation/autodesk-fusion-mcp | Fusion MCP add-in (fork of frankhommers). Test harness. |
| https://github.com/living-relation/workstation | Agent skills: state-init, coordinator-kit, session-start, safe-repo-preflight |

## Tool sweep picks (Daniel Y2a, 2026-12-14)

On trial; review 2027-01-31 and drop any not used (BACKLOG). Plans per pick are in BACKLOG.

| Repo | License | Use here |
|---|---|---|
| https://github.com/AutodeskFusion360/Fusion360DevTools | MIT | Add-in dev kit inside Fusion: UI ids, command stream, profiling, data ids, attributes |
| https://github.com/AutodeskFusion360/FusionAPIReference | CC BY-NC-SA 3.0 | Offline Fusion API docs for agents. Reference only, never copied here |
| https://github.com/AutodeskFusion360/ChangeComparer_Python | MIT (per README) | Idea source: compare a model before and after a change |
| https://github.com/BlinkingSun/stl2step | MIT | STL to STEP solid, for parts that only have an STL |
| https://github.com/TehDmitry/fusion-360-total-exporter | none stated | Sample bulk export loop (STEP, F3D) for a hub backfill. Read only, no copying |
| https://github.com/openscopeproject/InteractiveHtmlBom | MIT | UI pattern: BOM row and part highlight each other |

Kept as a list only; each dev PC installs by hand (Daniel, 2026-12-14). Fusion360DevTools, in PowerShell on a dev PC
(not engineer PCs), then in Fusion: Shift+S > Add-Ins > Fusion360DevTools > Run, tick "Run on Startup".

Install:

```
git clone https://github.com/AutodeskFusion360/Fusion360DevTools.git "$env:APPDATA\Autodesk\Autodesk Fusion 360\API\AddIns\Fusion360DevTools"
```

Update:

```
git -C "$env:APPDATA\Autodesk\Autodesk Fusion 360\API\AddIns\Fusion360DevTools" pull --ff-only
```

## Third-party repos

Dates are last commit as checked on 2026-11-19.

| Repo | License | Last commit | Why it matters |
|---|---|---|---|
| https://github.com/nvsdef/fusion360-mcp | MIT | 2026-09-18 | `create_drawing` via Fusion's preview drawing API. Tested. |
| https://github.com/nofuturekid/fusion-export | GPL-3.0 | 2026-11-01 | Batch export incl. drawing PDF/DWG. Tested. GPL: do not copy code unless this repo goes GPL. |
| https://github.com/thecuriousrohan/Exporter-X | MIT stated in README, no license file | 2025-11-30 | Batch 2D export DXF/DWG/PDF. Tested. |
| https://github.com/matteoimmorlano/fusion360-drawing-generator | MIT | 2026-10-31 | Add-in + external engine pattern; auto dims, balloons. macOS only. Not tested. |
| https://github.com/jokeri2222/Fusion-Drawing-Generator | Custom, not OSI | 2026-10-17 | Tolerances, callouts. Reference only. Not tested. |
| https://github.com/Danecca-Ltd/GhostForge | None stated | 2026-10-30 | AutoCAD-command injection into Fusion drawings. Tested: edits did not persist. No license: do not copy. |
| https://github.com/Antslabeu/Fusion-DWG-Exporter | MIT | 2026-06-11 | README only. Code is in the repo below. |
| https://github.com/Antslabeu/extract_fusion_dwg | None stated | 2026-06-11 | Pulls DWG out of cached .f2d files. Tested. No license: do not copy. |
| https://github.com/schneik80/PowerTools-Document-Tools | GPL-3.0 | 2026-06-23 | Drawing numbering. Not tested. |
| https://github.com/schneik80/PowerTools-Exports | not checked | not checked | Cloned, not reviewed. |
| https://github.com/schiffer-soft/F360toSVG | GPL-3.0 | 2026-08-21 | SVG export of model views. Not tested. |
| https://github.com/bivyworks/fusion-anodize-spec-sheet | MIT | 2026-10-08 | Views + balloons to PDF. Not tested. |
| https://github.com/krdarrah/Fusion_Drawing_Generator | MIT | 2026-09-14 | PCB fab drawings from .brd. Not tested. |
| https://github.com/LibreDWG/libredwg | GPL-3.0 | n/a | Used as a tool to verify DWG output. |

Fusion drawing API docs (preview): https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/drawing_DrawingManager.htm
