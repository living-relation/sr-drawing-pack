@echo off
rem SR Tools setup for one engineer's PC (ADR-225). Double-click it. It downloads SR Tools, connects the PC to
rem sparkCAD with the vault.json saved beside this file or in Downloads, adds SR Drawing to Fusion, and says what is left to do.
rem "SR-Tools-Setup.cmd check" only looks and changes nothing; "SR-Tools-Setup.cmd replace" swaps the connection file.
setlocal
set "SRT_SETUP_FILE=%~f0"
set "SRT_SETUP_ARGS=%*"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=[IO.File]::ReadAllText($env:SRT_SETUP_FILE); $i=$s.LastIndexOf('#POWER'+'SHELL-PART'); Invoke-Expression $s.Substring($s.IndexOf([char]10,$i)+1)"
set "SRT_CODE=%errorlevel%"
if not defined SRT_SETUP_NO_PAUSE pause
exit /b %SRT_CODE%
#POWERSHELL-PART
# Everything below is PowerShell (Windows PowerShell 5.1 and later). Plain ASCII only.
$ErrorActionPreference = 'Stop'
$SOURCE = 'https://github.com/living-relation/sr-tools.git'
if ($env:SRT_SETUP_SOURCE) { $SOURCE = $env:SRT_SETUP_SOURCE }      # another place to download from (tests)
$words = @("$env:SRT_SETUP_ARGS".ToLower().Split(' ', [StringSplitOptions]::RemoveEmptyEntries))
$checkOnly = $words -contains 'check'
$replace = $words -contains 'replace'
$here = Split-Path -Parent $env:SRT_SETUP_FILE
$done = New-Object Collections.ArrayList
$left = New-Object Collections.ArrayList
function Done($t) { [void]$done.Add($t); Write-Host "  ok    $t" }
function Left($t) { [void]$left.Add($t); Write-Host "  TO DO $t" }
function Same($a, $b) { ("$a" -replace '\\', '/').TrimEnd('/').ToLower() -eq ("$b" -replace '\\', '/').TrimEnd('/').ToLower() }
function Connection($path) {
    # The sparkCAD address in a connection file, or '' when the file does not hold a connection.
    try { $c = [IO.File]::ReadAllText($path) | ConvertFrom-Json } catch { return '' }
    if ($c -and $c.mode -eq 'http' -and "$($c.url)".Trim()) { return "$($c.url)".Trim() }
    return ''
}

Write-Host ''
Write-Host 'SR Tools setup'
if ($checkOnly) { Write-Host '(check only: nothing on this PC is changed)' }
Write-Host ''

# 1. Where SR Tools lives on this PC
$clone = Join-Path (Join-Path $env:USERPROFILE 'Projects') 'sr-tools'
if ((Test-Path (Join-Path $here 'SRDrawing/SRDrawing.manifest')) -and (Test-Path (Join-Path $here '.git'))) { $clone = $here }
$addin = Join-Path $clone 'SRDrawing'
$byHand = "In Fusion press Shift+S, click +, choose 'Script or add-in from device', pick the folder $addin, tick Run on Startup and click Run."
if (-not [Environment]::Is64BitOperatingSystem) { Left 'This PC runs 32-bit Windows. SR Tools needs 64-bit Windows.' }

# 2. Git, the program that downloads SR Tools and keeps it up to date
function Find-Git {
    $g = Get-Command git -ErrorAction SilentlyContinue
    if ($g) { return $g.Source }
    foreach ($p in @("$env:ProgramFiles\Git\cmd\git.exe", "$env:LOCALAPPDATA\Programs\Git\cmd\git.exe")) {
        if ($p -and (Test-Path $p)) { return $p }
    }
    return $null
}
$git = Find-Git
if (-not $git -and -not $checkOnly -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host '  ...   installing Git (Windows may ask to allow it)'
    try { & winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements | Out-Null } catch { }
    $git = Find-Git
}
if ($git) { Done 'Git is installed.' }
else { Left 'Git is missing. Install Git for Windows from git-scm.com (keep every default), then double-click this file again.' }

# 3. The SR Tools folder
$haveClone = Test-Path (Join-Path $clone '.git')
if ($haveClone) { Done "SR Tools is in $clone. It keeps itself up to date." }
elseif ($clone -match 'OneDrive') { Left "SR Tools cannot live inside OneDrive ($clone). Tell Dan; it must be a normal folder." }
elseif ((Test-Path $clone) -and @(Get-ChildItem -Force $clone).Count) {
    Left "The folder $clone is a zip or a copy, so it cannot update itself. Rename it, then double-click this file again."
}
elseif (-not $git) { }
elseif ($checkOnly) { Left "SR Tools is not downloaded yet. Double-click this file without 'check' to download it to $clone." }
else {
    Write-Host '  ...   downloading SR Tools'
    New-Item -ItemType Directory -Force (Split-Path -Parent $clone) | Out-Null
    $ErrorActionPreference = 'Continue'
    & $git clone --quiet $SOURCE $clone 2>&1 | ForEach-Object { Write-Host "        $_" }
    $ErrorActionPreference = 'Stop'
    $haveClone = Test-Path (Join-Path $clone '.git')
    if ($haveClone) { Done "SR Tools is downloaded to $clone." }
    else { Left 'SR Tools could not be downloaded. Check the internet; on the company network IT must allow github.com. Then double-click this file again.' }
}

# 4. The connection file (vault.json): never written here, only put in place
$settings = Join-Path $env:APPDATA 'SRDrawing'
$placed = Join-Path $settings 'vault.json'
$beside = $null
# The newest vault.json in this file's folder or in Downloads (a second download is named "vault (1).json").
$spots = @($here, (Join-Path $env:USERPROFILE 'Downloads')) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique
$found = @($spots | ForEach-Object { Get-ChildItem -File $_ } |
    Where-Object { $_.Name -match '^vault( \(\d+\))?\.json(\.txt)?$' -and -not (Same $_.FullName $placed) } | Sort-Object LastWriteTime)
if ($found.Count) { $beside = $found[-1].FullName }
if ($found.Count -gt 1) { Write-Host "  note  $($found.Count) connection files found; using the newest: $beside" }
$now = ''
if (Test-Path $placed) { $now = Connection $placed }
$new = ''
if ($beside) { $new = Connection $beside }
$ask = 'Open sparkCAD in Chrome, click the plug button in the header and save vault.json beside this setup file (Downloads is fine), then double-click this file again. No plug button? Ask Dan or a platform admin for the file.'
if ($beside -and -not $new) { Left "The file $beside does not hold the sparkCAD connection. $ask" }
elseif ($new -and $now -and ($new -ne $now)) {
    $yes = $replace
    if (-not $yes -and -not $checkOnly -and [Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
        Write-Host "        This PC is connected to $now"
        Write-Host "        The file $beside points to $new"
        $yes = (Read-Host '        Switch this PC to the new one? Type Y and press Enter, or just Enter to keep it') -match '^\s*y'
    }
    if ($yes -and -not $checkOnly) { Copy-Item -Force $beside $placed; Done "This PC now connects to sparkCAD at $new (was $now). Sign in again in SR Drawing." }
    else { Left "This PC stays connected to $now. The file $beside points to $new. To switch, run this file again and answer Y." }
}
elseif ($now) { Done "This PC is connected to sparkCAD at $now." }
elseif ($new -and $checkOnly) { Left "The connection file $beside is not in place yet. Double-click this file without 'check'." }
elseif ($new) {
    New-Item -ItemType Directory -Force $settings | Out-Null
    Copy-Item -Force $beside $placed
    Done "This PC is connected to sparkCAD at $new."
}
elseif (Test-Path $placed) { Left "The connection file on this PC cannot be read. $ask" }
else { Left "This PC is not connected to sparkCAD yet. $ask" }

# 5. Fusion: one link to the SRDrawing folder; SR Drawing brings SR Export, SR BOM and SR Fastener itself
$fusion = $null
$production = Join-Path $env:LOCALAPPDATA 'Autodesk/webdeploy/production'
if (Test-Path $production) {
    $fusion = Get-ChildItem -Directory $production | Where-Object { Test-Path (Join-Path $_.FullName 'Fusion360.exe') } |
        Sort-Object LastWriteTime | Select-Object -Last 1
}
$lists = @()
$fusionData = Join-Path $env:APPDATA 'Autodesk/Autodesk Fusion 360'
if (Test-Path $fusionData) {
    $lists = @(Get-ChildItem -Directory $fusionData | ForEach-Object { Join-Path $_.FullName 'JSLoadedScriptsinfo' } | Where-Object { Test-Path $_ })
}
foreach ($old in @((Join-Path $fusionData 'API/AddIns/SRDrawing'), (Join-Path $env:APPDATA 'Autodesk/Autodesk Fusion/API/AddIns/SRDrawing'))) {
    if (Test-Path $old) { Left "An old copy of SR Drawing is in Fusion's own add-in folder ($old). Tell Dan before you start Fusion: with it SR Drawing loads twice." }
}
$wanted = (Join-Path $addin 'SRDrawing.py') -replace '\\', '/'
$fusionOpen = [bool](Get-Process Fusion360 -ErrorAction SilentlyContinue)
if (-not $fusion) { Left 'Autodesk Fusion is not installed for this Windows user. Install it, open it once, sign in, close it, then double-click this file again.' }
elseif (-not $lists.Count) { Left 'Fusion has not been opened yet. Open Fusion once, sign in with your Autodesk account, close it, then double-click this file again.' }
elseif (-not $haveClone) { }
else {
    foreach ($file in $lists) {
        $text = [IO.File]::ReadAllText($file)
        try { $data = $text | ConvertFrom-Json } catch { $data = $null }
        if (-not $data -or $null -eq $data.PSObject.Properties['loadedScripts']) { Left "Fusion's add-in list could not be read. $byHand"; continue }
        $mine = @($data.loadedScripts | Where-Object { $_.name -eq 'SRDrawing' })
        $live = @($mine | Where-Object { -not $_.isRemoved })
        $other = @($live | Where-Object { -not (Same $_.path $wanted) })
        $right = @($live | Where-Object { Same $_.path $wanted })
        if ($other.Count) {
            Left "Fusion already runs SR Drawing from another folder ($($other[0].path)). In Fusion press Shift+S, select SRDrawing, click Stop, then Unlink. Close Fusion and double-click this file again."
            continue
        }
        if ($right.Count -and $right[0].runOnStartup) { Done 'SR Drawing is in Fusion and starts with it.'; continue }
        if ($checkOnly) { Left "SR Drawing is not added to Fusion yet. Close Fusion and double-click this file without 'check'."; continue }
        if ($fusionOpen) { Left "Fusion is open, so SR Drawing could not be added to it. Close Fusion and double-click this file again. (Or by hand: $byHand)"; continue }
        $gone = @($mine | Where-Object { $_.isRemoved -and (Same $_.path $wanted) })
        if ($right.Count -or $gone.Count) {
            foreach ($e in @($right) + @($gone)) { $e.isRemoved = $false; $e.runOnStartup = $true }
            $out = $data | ConvertTo-Json -Depth 8
        }
        else {
            $t = "`t`t`t"
            $entry = "{`r`n$t`"name`":`t`"SRDrawing`",`r`n$t`"path`":`t`"$wanted`",`r`n$t`"location`":`t3,`r`n$t`"isRemoved`":`tfalse,`r`n$t`"isFavorite`":`tfalse,`r`n$t`"runOnStartup`":`ttrue`r`n`t`t}"
            $end = $text.LastIndexOf(']')
            $sep = ', '
            if (-not @($data.loadedScripts).Count) { $sep = '' }
            $out = $text.Substring(0, $end).TrimEnd() + $sep + $entry + $text.Substring($end)
        }
        try { $check = @(($out | ConvertFrom-Json).loadedScripts | Where-Object { $_.name -eq 'SRDrawing' -and -not $_.isRemoved -and $_.runOnStartup }) } catch { $check = @() }
        if ($check.Count -ne 1) { Left "SR Drawing could not be added to Fusion's add-in list. $byHand"; continue }
        [IO.File]::WriteAllText($file, $out, (New-Object Text.UTF8Encoding($false)))
        Done 'SR Drawing is added to Fusion and starts with it. The other three SR Tools buttons come by themselves.'
    }
}

# 6. SR Drawing's own Python and window (about 360 MB, once per Windows user), so the first drawing does not wait for it
$python = $null
if ($fusion) { $python = Join-Path $fusion.FullName 'Python/python.exe' }
$runtime = Join-Path $addin 'runtime_python.py'
if ($python -and (Test-Path $python) -and (Test-Path $runtime) -and -not $checkOnly) {
    Write-Host '  ...   setting up the drawing engine (one time, up to a few minutes)'
    $ErrorActionPreference = 'Continue'
    & $python $runtime setup 2>&1 | ForEach-Object { Write-Host "        $_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($code -eq 0) { Done 'The drawing engine is set up.' }
    else { Write-Host '  note  The drawing engine was not set up now; the first SR Drawing click tries again. On the company network IT must allow github.com, githubusercontent.com, pypi.org and files.pythonhosted.org.' }
}

# What is left
Write-Host ''
$code = 0
if ($left.Count) {
    $code = 1
    Write-Host 'LEFT TO DO, in this order:'
    $n = 0
    foreach ($t in $left) { $n++; Write-Host "  $n. $t" }
    $n++
    Write-Host "  $n. After that: start Fusion, open a design, click SR Drawing on the SR Tools tab and sign in once."
}
else {
    Write-Host 'This PC is ready. Two things only you can do:'
    Write-Host '  1. Start Fusion. The Design workspace has an SR Tools tab with four buttons.'
    Write-Host "     (No SR Tools tab? $byHand)"
    Write-Host '  2. Open a design, click SR Drawing and sign in once with your platform e-mail and password.'
    Write-Host '     You need sparkCAD Engineer access on that login; a platform admin gives it.'
}
Write-Host ''
exit $code
