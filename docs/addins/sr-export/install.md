# Install

## Requirements

- Autodesk Fusion
- This repository, cloned or downloaded to a folder you can keep on disk

## Add the add-in in Fusion

The intended install is a directory junction from Fusion's AddIns folder to the `SRExport` folder inside this clone, not a copy. A copied folder will not follow `git pull`. Open a normal Command Prompt (not Run as administrator). `mklink /J` does not need elevation. Both paths below are absolute, so no `cd` is required. Run:

```
mklink /J "%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\SRExport" "<path-to-this-clone>\SRExport"
```

Replace `<path-to-this-clone>` with this repo's clone path on that PC. The active-folder path differs per PC.

Then open Autodesk Fusion, press **Shift+S**, open the **Add-Ins** tab, select **SR Export**, tick **Run on Startup**, and click **Run**. After a later `git pull`, restart the add-in (**Stop**, then **Run**) or restart Fusion. An automatic updater (coming soon, in the workstation repo) will pull updates hourly and notify you to restart Fusion.

If Fusion does not list the add-in, confirm you pointed at `SRExport`, not the repo root. The helper library lives inside that folder (`SRExport/sr_fusion_common/`), so the add-in is self-contained.

The **SR Export** button goes in one place only: the **SR Tools** tab in the Design workspace. Each button has its own panel on that tab, named after the button, so the name shows under the icon. Nothing is placed anywhere while the add-in is not running; stopping the add-in removes its buttons, and the SR Tools tab goes away when no SR add-in is running. No other panel, tab or toolbar gets a button. Older versions also put buttons on the Add-Ins, Make and Insert panels and read a `panels.json` setting; both are gone, and an old `panels.json` file is ignored.

## Uninstall

In the same Scripts and Add-Ins dialog, select **SR Export**, click **Stop**, then remove it from the list if Fusion provides that option. You can also delete the junction under the AddIns folder. Settings in `%APPDATA%\SRExport\` are left in place unless you delete them yourself.

## Next

See [Usage](usage.md) after the add-in is installed.
