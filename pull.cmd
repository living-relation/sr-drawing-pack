@echo off
rem Updates SR Tools by hand: fast-forward only pull of this clone. One repo; path-independent.
cd /d "%~dp0"
echo.
where git >nul 2>nul
if errorlevel 1 (
  echo Git is not installed on this PC. Install Git for Windows from git-scm.com, then run this again.
  goto end
)
if not exist .git (
  echo This copy was downloaded as a zip or copied, so it cannot update.
  echo Follow "Moving from a zip or a copied folder" in docs\engine\install.md.
  goto end
)
tasklist /fi "imagename eq Fusion360.exe" 2>nul | find /i "Fusion360.exe" >nul
if not errorlevel 1 (
  echo Fusion is open. Close Fusion and the drawing editor, then run this again.
  goto end
)
echo Updating %CD% ...
echo.
git pull --ff-only
if errorlevel 1 (
  echo.
  echo The update did not work. The reason is above.
) else (
  echo.
  echo Done. Start Fusion again.
)
:end
echo.
pause
