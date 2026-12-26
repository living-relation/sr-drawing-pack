# Fusion data doors: where they stand

First research Dec 3, 2026 · last updated Dec 14, 2026 from live GitHub pull requests · Fusion API facts re-checked Dec 7 (marked ✓). Moved here from its own page on Dec 15, 2026.

Phases 1 to 3 are built and tested on staging: check-in, approvals, release stamp, rollback, and Save to vault and Open from vault from the SR Drawing add-in. Two doors are half open and in use, three are planned or still to test. Fusion writes a part's cut file (DXF) in the same read as the STEP; no 3MF is made for the vault, and NC, G-code, sliced and nested files stay at the machine (ADR-311, ADR-334), so several shop-file ideas were turned down. Every shut door is still shut.

**Score:** 22 of 46 findings are built or in use (16 built, 6 in use). 5 are planned in phases 3 to 5, 6 are open ideas, 13 stay turned down.

Flow: Fusion hub (cloud, editing only) → Engineer PC (SR Tools, Save to vault) → SparkCAD on IAP (staging: approvals, rollback) → Shop floor (browser + own 3D viewer). Only editing passes through the cloud.

## The five doors, then and now

| # | Door | Status | Dec 3 idea | Now |
| --- | --- | --- | --- | --- |
| 1 | Fusion's own IDs as the link | Planned, phase 3 | Each component has a fixed Component.id and a revisionId that changes on any edit. Send both, plus the Fusion file version, with each upload. | **Not built yet.** Save to vault is built (Dec 8, ADR-107) but does not send these IDs. The link today is the STEP fingerprint (its SHA-256). Its weak spot is still untested: if Fusion writes a new time stamp into every STEP, the fingerprint changes with no real change. Adding the IDs to Save to vault closes that gap. ✓ revisionId wording re-checked. |
| 2 | Lineage, not geometry, for shop files | Half built | Don't match DXF, NC or G-code by shape. Record what model they were made from, stamp PN + rev inside, keep a hash. | **Built:** every hand-over file carries made\_from + SHA-256; the vault stores size + SHA-256 for every file; downloads are named with PN + rev; at release the PDF title block is stamped with REV, APPROVED BY and date (V4a). **Changed:** Fusion writes the DXF with the STEP and nobody uploads one; no 3MF (ADR-311, ADR-334); NC and G-code are never vaulted. No stamping inside them. **To do:** the vault sets the old shop file aside when a new model comes in. |
| 3 | Our own job processor | Pattern in use | Vault's best idea: release makes the derived files. The add-in or a server can do it with no cloud step. | **In use on staging:** the IAP server makes a light 3D copy of huge STEP files on upload (AOI 88 MB to 21.6 MB, P21a) and writes an explode file beside it. The pinned drawing engine v0.2.0 is installed on the server, but no job calls it yet; release stamps the title block instead of re-exporting (V4a). Fusion Compute exports test STEPs from the Sparkle Bots hub. **Turned down:** NC / G-code export and server slicing; the shop's own software makes those. |
| 4 | fusion360:// link from the browser | Open, untested | A "Check out in Fusion" button could open the vault's file in Fusion and tell the add-in which PN and rev it is. | **Not tested.** ✓ Fusion still opens these links and the add-in still hears openedFromURL. Unknown: whether it works with an IAP login and a vault download link. Today engineers download the F3D from its slot; drawings already come back to the desktop editor through Open from vault (ADR-112, passed on staging Dec 9). |
| 5 | Where-used is one table away | Planned, phase 5 | The hand-over file already lists each assembly's children. One bom\_lines table answers Contains, Where used and change impact. | **Today:** the required-files checklist (Q6a) is the release check for one item, and Engineers edit it (R2a). **Phase 5:** bom\_lines, Contains / Where used tabs, and "every child ready" before an assembly releases (V5, V6). |

## Still shut (re-checked)

- **Autodesk Vault:** its CAD add-ins cover Inventor, AutoCAD and Revit, not Fusion. Its web client, API and job worker need Vault Professional and a Windows SQL server. We copied its ideas instead.
- **Fusion offline mode and cache:** no new versions offline, last save wins. Not a PDM.
- **F3Z round trip:** uploading an F3Z copies every linked design, so links break. That is why the F3D archive is a restore copy, not the live design.
- **Fusion's own STEP** ✓: the STEP export options still have no AP214 / AP242 setting and no part number. Our AP242 copy and the hand-over file carry the PN.
- **Blocking a Fusion save** ✓: the docs still list a "cancel save" flag (isSaveCanceled), but it was never built. Rules are enforced at Submit in SparkCAD instead.
- **Autodesk cloud BOM API** ✓: paid since 2026-08-17, BOM export is in the top price tier. It would be a second source of truth.

## Turned down since Dec 3

- **Fusion's drawing engine:** only a test answer key for checking our views, never a step in the button (Q1a, ADR-093).
- **Fusion hub share-embed viewer:** not built. SparkCAD has its own 3D viewer that shows the released rev (H2a).
- **Mesh-made drawing views:** deleted. Drawings come from solid bodies with exact lines (ADR-083, ADR-096).
- **Read-only "Released" network drive:** not needed. Everyone reaches files through SparkCAD in the browser (P5a).
- **Server-made part pictures:** pictures are drawn in the browser, same rule as Electrical Inventory.
- **Engine-made DXF:** deleted. The shop DXF is Fusion's own export, uploaded by the engineer (ADR-127).
- **Automatic NC, G-code and slicing:** the shop's own software makes them and they stay at the machine (ADR-311; replaces the upload of Dec 12).

## Questions answered and built

- **P8a Ammortal numbers (built):** every part gets our PRT-####. The outside number shows in its own column and is searchable (migration 0204).
- **P9a HP 4200 = MJF:** a printed part goes to the vault as STEP; no 3MF, no G-code (ADR-334; replaces the MJF part type).
- **P10a F3D archive (built):** each item has an F3D slot for Engineers only; Read-only users never see it (migration 0204).

## Next steps, in order

1. **Light 3D copy on staging (done):** the server worker runs on staging and also writes explode files (door 3).
2. **Test the STEP time-stamp risk (proposal):** export the same design twice and compare fingerprints. Ten minutes; it tells us how urgent door 1 is.
3. **Phase 3, Save to vault (done):** the add-in uploads the whole package with part type and F3D (Dec 8). Still to add: Fusion's IDs in the hand-over file (door 1).
4. **Old shop files (planned):** a new model sets the old shop file aside in the vault; it stays in History (door 2, ADR-311). Stamping inside shop files is dropped (ADR-127).
5. **One short test spike (proposal):** the fusion360:// link with an IAP login (door 4). The slicer and LightBurn spikes are no longer needed.
6. **Phase 5, Contains and Where used (planned):** one bom\_lines table and the "whole tree ready" release check (V5, V6, door 5).

Steps 1 and 3 are done. Steps 4 and 6 are in the sparkCAD plan. Steps 2 and 5 are proposals; nothing is added to a branch or BACKLOG until Dan says so.

## What re-checking changed (Dec 7)

- ✓ **Component.revisionId** still "changes any time the component is modified in any way". Door 1 holds.
- ✓ **fusion360:// links** still work: command=open or insert, and the add-in can stop the open (openingFromURL) or read the new document (openedFromURL).
- ✓ **Local export** still covers STEP, IGES, SAT, SMT, STL, OBJ, 3MF, USD, F3D archive and DXF (sketch DXF is still marked preview).
- ✓ **Save-cancel:** the doc page promises it; the API's former lead says it was never built. A forum workaround (commandStarting) is untested.
- ✓ **Cloud BOM API:** priced since 2026-08-17; a subscription includes a monthly allowance, BOM export is Premium.

## All findings, with today's status

T1 Fusion export · T2 data-entry rules · T3 file control and access · T4 where-used and BOM · T5 shop classification. Full agent reports from Dec 3: project files research/fusion-data-paths/T1 to T5.

| Tag | Finding | Status | Now | Source |
| --- | --- | --- | --- | --- |
| T1 | **An add-in exports almost everything locally.** STEP, IGES, SAT, SMT, STL, OBJ, 3MF, USD, F3D archive, sketch DXF and flat-pattern DXF export from the API with no cloud step. | In use | SR Drawing exports the STEP, our AP242 copy and the F3D archive. It makes no DXF (ADR-127): the shop DXF is Fusion's own export, written with the save (ADR-311). ✓ list re-checked. | [ExportManager](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/ExportManager.htm) |
| T1 | **Fusion STEP is AP214 with no part number.** The STEP product name is the component name; the PN is not written. | Built | Worked around: AP242 copy (ADR-076) and the PN in the hand-over file. ✓ still no protocol setting. | [STEPExportOptions](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_STEPExportOptions.htm) |
| T1 | **CAM NC and FFF G-code can be posted from a script.** NCProgram.postProcess and the FFF sample write .nc and .gcode locally. Needs a Fusion seat on that PC. | Turned down | NC and G-code come from the shop's own software and stay at the machine (Dan, Dec 18 and 24, ADR-311). | [FFF sample](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/AdditiveFFFManufacturingSample_Sample.htm) |
| T1 | **Component.id is fixed, revisionId changes on edit.** A free identity plus change detector. | Planned | Save to vault is built but does not send these IDs yet (door 1). ✓ re-checked. | [revisionId](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/Component_revisionId.htm) |
| T1 | **The F3D file is a zip of closed solid data.** Fine for names and thumbnails, not something to rely on. | Turned down | Not used. | [cadmpeg-codec-f3d](https://docs.rs/cadmpeg-codec-f3d) |
| T1 | **An F3D archive is a backup, not a link.** The API imports F3D; uploading an F3Z copies every linked design. | Built | F3D slot per item, Engineers only, restore copy (P10a, migration 0204); the add-in sends the F3D with every Save to vault (ADR-110). | [Archive import](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/ImportManager_createFusionArchiveImportOptions.htm) |
| T1 | **The cache and offline mode are not a PDM.** No versions offline, last save wins, undocumented layout. | Turned down | Still shut. | [Offline mode](https://help.autodesk.com/view/NINVFUS/ENU/?guid=ASM-FUSION-OFFLINE-MODE) |
| T1 | **Desktop Connector shows Fusion designs as empty placeholders.** Upload with References covers Inventor, SolidWorks and AutoCAD, not Fusion. | Turned down | Still shut. | [Desktop Connector](https://help.autodesk.com/view/CONNECT/ENU/?guid=Files_Folders_Fusion) |
| T1 | **The Manufacturing Data Model API is metered.** GraphQL BOM and properties, priced since 2026-08-17. | Turned down | ✓ BOM export is Premium tier; a subscription has a monthly allowance. Not used. | [APS blog](https://aps.autodesk.com/blog/data-model-apis-included-subscriptions-plus-flexible-ways-scale) |
| T1 | **Design Automation and Fusion Compute MCP.** Fusion runs in the cloud with no window. | In use | Used for test STEP exports from the Sparkle Bots hub (FH-200, AOI). Not part of the release path. | [Fusion Compute MCP](https://www.autodesk.com/products/fusion-360/blog/fusion-compute-mcp/) |
| T1 | **The F3D viewer repo: Explorer thumbnails and a browser viewer.** winshellext shows STEP and 3MF thumbnails in Explorer. | Open | SparkCAD built its own browser viewer instead (three.js + occt-import-js). | [f3d-app/f3d](https://github.com/f3d-app/f3d) |
| T2 | **VDS form: OK stays grey until every field is valid.** The category picks which fields appear. | Built | Add needs at least one file; Submit stays locked until the checklist is met (Q6a). | [Vault VDS](https://help.autodesk.com/view/VAULT/2027/ENU/?guid=GUID-92E898FB-638A-4D00-AF9B-08C74F878987) |
| T2 | **The category picks the number scheme, and the number names the file.** One counter, names follow the number. | Built | Vault is the only PRT/SUB/ASY/CBL/WIR counter (0204); file names = number + description (ADR-090). | [Vault numbering](https://help.autodesk.com/view/VAULT/2027/ENU/?guid=GUID-7EF1B4F5-BCE0-439D-B6F0-AF61BF2EFBC2) |
| T2 | **Two gates: light check-in, strict release.** The person who made a change can't release it. | Built | Approver must be another Engineer; release needs every file approved (0204). | [Vault lifecycle](https://help.autodesk.com/view/VAULT/2025/ENU/?guid=GUID-B4443A39-A621-4E14-8A11-484EFBF3DB90) |
| T2 | **The add-in already reads PN, description and material.** Pre-fill the vault card from Fusion. | Built | Save to vault sends PN, part type and files from the add-in (ADR-107, ADR-109). | sr-drawing-pack SRDrawing/lifecycle\_fusion.py |
| T2 | **Fusion save-cancel is unreliable.** Enforce at the vault, at most warn on a Fusion save. | Turned down | ✓ Doc lists isSaveCanceled; never built. Rules live at Submit. | [Forum thread](https://forums.autodesk.com/t5/fusion-api-and-scripts/stop-document-saving/td-p/10813644) |
| T2 | **Fusion Manage numbering is a second, paid counter.** Can't take Ammortal numbers. | Turned down | Not used. | [Fusion Manage](https://www.autodesk.com/products/f360me) |
| T2 | **SolidWorks PDM data card is the UX benchmark.** One card per kind, few hard fields. | In use | SparkCAD's data card follows SparkPDM's, with part type and outside PN. | [GoEngineer](https://www.goengineer.com/en-us/blog/make-solidworks-pdm-variables-required) |
| T2 | **One part, many outside numbers.** A cross-reference is enough for supplier or customer PNs. | Built | Outside PN column, searchable (P8a, 0204). | [Aras AML](https://docs.aras.com/approved-manufacturer-list-aml-37) |
| T2 | **One rules file shared by the web form and the add-in.** Served by IAP, cached by the add-in. | Built | Part types are data in IAP (0205); the add-in reads them at Save to vault and keeps a copy offline (ADR-109). | EasyPDM SPEC V1 / VDS Reserve-Numbers |
| T3 | **Vault Basic is in PDMC, but Fusion can't use it.** Add-ins for Inventor, AutoCAD and Revit only. | Turned down | Still shut. | [PDMC contents](https://www.autodesk.com/collections/product-design-manufacturing/included-software) |
| T3 | **Vault's useful parts are Professional only.** Web client, Gateway, Data API and job worker. | Turned down | Still shut. | [Vault compare](https://www.autodesk.com/compare/compare-features/vault) |
| T3 | **Explorer right-click verbs plus a small helper.** Check out, Check in, Open in viewer. | Open | Not started; browser workflow first. | [Windows blog](https://blogs.windows.com/windowsdeveloper/2021/07/19/extending-the-context-menu-and-share-dialog-in-windows-11/) |
| T3 | **Windows Cloud Files API (how OneDrive works).** On-demand files and status icons. Weeks of work. | Open | Later phase, if ever. | [CloudMirror sample](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/cloudmirror-sample) |
| T3 | **Read-only Released drive through rclone + WebDAV.** For shop PCs to open files directly. | Turned down | Everyone uses SparkCAD in the browser (P5a). | [rclone mount](https://rclone.org/commands/rclone_mount/) |
| T3 | **Server lock plus read-only local copies.** The SolidWorks PDM and git-LFS model. | Built | Check-out lock in Postgres, one working version per item (0204); Platform Admin rollback to an older rev (0224). | [git-lfs locking](https://github.com/git-lfs/git-lfs/wiki/File-Locking) |
| T3 | **Free browser viewers.** Online3DViewer, occt-import-js + three.js, dxf-viewer, gcode-preview. | Built | Own 3D viewer: explode, section, measure, parts tree (PR 193, 194); 3MF opens in it; real DXF view built (PR 221). | [Online3DViewer](https://github.com/kovacsv/Online3DViewer) |
| T3 | **The add-in can check out and check in through F3D.** Open the vault's F3D, export F3D, STEP and DXF back. | In use | Open from vault is built for drawings (ADR-112); the F3D itself is still downloaded by hand. | [importToNewDocument](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/ImportManager_importToNewDocument.htm) |
| T3 | **fusion360:// link opens a file from a web page.** A Check out in Fusion button. | Open | ✓ still documented; untested with an IAP login (door 4). | [Opening files from a web page](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/OpeningFilesFromWebPage_UM.htm) |
| T4 | **plm-extensions: copy the screens, not the code.** BOM compare, change impact, service portal. | Open | Screens to copy in phase 5. | [plm-extensions](https://github.com/dickmans/plm-extensions) |
| T4 | **Two link kinds: dependency and attachment.** Pinned versions down, latest up for where-used. | Planned | Phase 5 (V6). | [Vault where-used API](https://aps.autodesk.com/en/docs/vaultdataapi/v2/reference/http/getfileversionwhereused-GET/) |
| T4 | **Item BOM separate from file BOM, files by role.** Primary STEP, drawing PDF, attachments DXF, NC, G-code. | Built | Files stored by role; part types list the roles each item needs (0204, 0205). | [Vault items](https://help.autodesk.com/cloudhelp/2026/ENU/Vault-General/files/GUID-227FED67-8072-42F9-8BC1-28C2C111492C.htm) |
| T4 | **Our tools already extract the tree locally.** sr-export bom.json and the hand-over children list. | Built | In the hand-over file today. SR Export now lives inside sr-drawing-pack (ADR-138); its old repo is archived. | sr-drawing-pack docs/addins/sr-export/sidecar-schema.md |
| T4 | **STEP read-back gives the tree and PN.** Good as a server-side check, not the source of truth. | In use | The viewer's parts tree and the light 3D copy read the STEP tree. | sr-drawing-pack research/assembly-test |
| T4 | **Minimal Postgres schema plus one recursive query.** items, revisions, files, bom\_lines, aliases. | Planned | Items, files and aliases built; bom\_lines is phase 5. | [Postgres WITH queries](https://www.postgresql.org/docs/current/queries-with.html) |
| T4 | **Pitfalls.** Latest vs pinned revs, double counting, wire units, loops. | Planned | Checklist for phase 5. | T4 report |
| T4 | **Contains and Where-used tabs with a version switch.** Shared by SolidWorks PDM, Onshape and OpenBOM. | Planned | Phase 5 (door 5). | [Onshape where used](https://cad.onshape.com/help/Content/where_used.htm) |
| T4 | **Free tree and graph libraries.** Tabulator, Cytoscape.js or React Flow. | Open | Pick in phase 5. | [Tabulator tree](https://www.tabulator.info/docs/5.4/tree) |
| T5 | **Classification as data: process, machine, file roles.** A new machine is a table row, not code. | Built | Part types table (0205), editable by Engineers and Platform Admins (R2a, 0207). | ADR-087 / Vault categories |
| T5 | **Flat-pattern DXF plus an ezdxf post-step.** Set CUT, ENGRAVE, SCORE and NOTE layers. | Turned down | Our engine writes no DXF (ADR-127); the shop DXF is Fusion's own export. | [DXFFlatPatternExportOptions](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/DXFFlatPatternExportOptions.htm) |
| T5 | **Bambu .gcode.3mf carries its own settings.** Slice from the command line on the server. | Turned down | Sliced files stay at the printer; the vault holds no 3MF (ADR-334). | [BambuStudio CLI](https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage) |
| T5 | **HP 4200 is MJF: 3MF, no G-code.** Let the machine choose the sliced-file role. | Turned down | A printed part is its STEP and F3D; no 3MF in the vault (ADR-334). | [HP UBM](https://www.hp.com/us-en/printers/3d-printers/software/universal-build-manager.html) |
| T5 | **LightBurn maps DXF by colour, not layer name.** One colour per operation; nesting stays on the floor. | Turned down | Not needed: the operator makes the LightBurn job at the machine from the DXF (U3, Dec 10). | [deepnest](https://github.com/deepnest-next/deepnest) |
| T5 | **Name + stamp + hash for every shop file.** PN/rev inside the file, SHA-256 in the vault. | Built | SHA-256 per file, PN + rev in download names (U2a), release stamp in the drawing title block (V4a). A stamp inside shop files is dropped: Fusion or shop software makes them (ADR-127). | [ezdxf custom data](https://ezdxf.readthedocs.io/en/stable/tasks/add_custom_data.html) |
| T5 | **Ammortal PN as an alias, not a second scheme.** One internal PN is the master. | Built | Built (P8a). | [Arena AML](https://www.arenasolutions.com/resources/glossary/approved-manufacturer-list) |
| T5 | **Vault Job Collection: pattern only.** Release makes the derived files. | In use | Pattern used by the light 3D copy worker (P21a). | [Vault Job Collection](https://github.com/koechlm/Autodesk.TS.Vault-Job-Collection) |
