# Install

> **Joined into sr-drawing-pack (ADR-138, 2026-12-14).** This add-in now ships in the one SR Tools package. Install and update steps here are out of date: follow the sr-drawing-pack [README](../../../README.md). Kept for history.


## Requirements

- Autodesk Fusion
- This repository, cloned or downloaded to a folder you can keep on disk

## Add the add-in in Fusion

Fusion loads the add-in straight from the `SRExport` folder inside this clone (a Fusion link), not a copy and not a junction. A copied folder will not follow `git pull`.

To add it, in Fusion press **Shift+S**, click the **+** at the top of the Scripts and Add-Ins list, choose **Script or add-in from device**, and pick the `SRExport` folder in this clone. Then select **SR Export**, tick **Run on Startup**, and click **Run**.

Do not also put a junction or a copy of `SRExport` in Fusion's `API\AddIns` folder. Fusion follows a junction to the clone and lists the add-in a second time, so it loads twice (seen 2026-11-30). To remove it, select it and use **Unlink**; the clone is not deleted. Agents follow [`skills/fusion-addin-install/SKILL.md`](../skills/fusion-addin-install/SKILL.md) for every install, update or removal. After a later `git pull`, restart the add-in (**Stop**, then **Run**) or restart Fusion. An automatic updater (coming soon, in the workstation repo) will pull updates hourly and notify you to restart Fusion.

If Fusion does not list the add-in, confirm you pointed at `SRExport`, not the repo root. The helper library lives inside that folder (`SRExport/sr_fusion_common/`), so the add-in is self-contained.

The **SR Export** button goes in one place only: the **SR Tools** tab in the Design workspace. Each button has its own panel on that tab, named after the button, so the name shows under the icon. Nothing is placed anywhere while the add-in is not running; stopping the add-in removes its buttons, and the SR Tools tab goes away when no SR add-in is running. No other panel, tab or toolbar gets a button. Older versions also put buttons on the Add-Ins, Make and Insert panels and read a `panels.json` setting; both are gone, and an old `panels.json` file is ignored.

## Uninstall

In the same Scripts and Add-Ins dialog, select **SR Export**, click **Stop**, then then **Unlink** it (the broken paper-clip button). The clone is not deleted. Settings in `%APPDATA%\SRExport\` are left in place unless you delete them yourself.

## Next

See [Usage](usage.md) after the add-in is installed.
