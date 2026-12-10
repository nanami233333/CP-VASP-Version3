<#
.SYNOPSIS
    Applies VASPsol + CP-VASP patches to a VASP 6.6.1 source tree with strict --fuzz=0 verification.
.EXAMPLE
    .\apply_vasp661_patch.ps1 -VaspRoot "D:\path\to\vasp.6.6.1" -DryRun
    .\apply_vasp661_patch.ps1 -VaspRoot "D:\path\to\vasp.6.6.1"
    .\apply_vasp661_patch.ps1 -VaspRoot "D:\path\to\vasp.6.6.1" -TwoStep
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$VaspRoot,

    [switch]$DryRun,
    [switch]$TwoStep,
    [switch]$VaspSolOnly
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition

if (Test-Path (Join-Path $VaspRoot "src\main.F")) {
    $VaspSrc = (Resolve-Path (Join-Path $VaspRoot "src")).Path
} elseif (Test-Path (Join-Path $VaspRoot "main.F")) {
    $VaspSrc = (Resolve-Path $VaspRoot).Path
} else {
    throw "Could not find VASP 6.6.1 src directory under '$VaspRoot'."
}

foreach ($req in @("main.F", "mpi.F", "pot.F", "reader.F", "solvation.F", ".objects")) {
    $p = Join-Path $VaspSrc $req
    if (-not (Test-Path $p)) {
        throw "Missing required VASP 6.6.1 source file: $p"
    }
}

# Locate patch.exe (Git for Windows or PATH)
$PatchExe = $null
$gitPatch = "C:\Program Files\Git\usr\bin\patch.exe"
if (Test-Path $gitPatch) {
    $PatchExe = $gitPatch
} else {
    $cmd = Get-Command patch -ErrorAction SilentlyContinue
    if ($null -ne $cmd) { $PatchExe = $cmd.Source }
}
if ($null -eq $PatchExe) {
    throw "GNU patch utility not found. Install Git for Windows or run apply_vasp661_patch.sh in WSL/Linux."
}

$objectsLines = Get-Content (Join-Path $VaspSrc ".objects")
$solvIdx = -1
$potIdx = -1
for ($i = 0; $i -lt $objectsLines.Count; $i++) {
    if ($solvIdx -lt 0 -and $objectsLines[$i] -match '(^|\s)solvation\.o(\s|\\|$)') { $solvIdx = $i + 1 }
    if ($potIdx -lt 0 -and $objectsLines[$i] -match '(^|\s)pot\.o(\s|\\|$)') { $potIdx = $i + 1 }
}
if ($solvIdx -lt 0 -or $potIdx -lt 0 -or $solvIdx -ge $potIdx) {
    throw "Invalid .objects order in ${VaspSrc}: solvation.o ($solvIdx) must precede pot.o ($potIdx)."
}

Write-Host "[1/3] Verified VASP 6.6.1 source directory: $VaspSrc"
Write-Host "      .objects order OK: solvation.o (line $solvIdx) < pot.o (line $potIdx)"

function Invoke-StrictPatch {
    param([string]$WorkDir, [string]$PatchFile, [bool]$IsDryRun)
    Push-Location $WorkDir
    try {
        $argsList = @("--fuzz=0", "--binary", "-N", "-p0", "-i", $PatchFile)
        if ($IsDryRun) { $argsList = @("--dry-run") + $argsList }
        & $PatchExe @argsList
        if ($LASTEXITCODE -ne 0) {
            throw "patch failed with exit code $LASTEXITCODE on $PatchFile"
        }
    } finally {
        Pop-Location
    }
}

if ($DryRun) {
    Write-Host "[2/3] Running strict dry-run check (--dry-run --fuzz=0)..."
    if ($VaspSolOnly) {
        Invoke-StrictPatch -WorkDir $VaspSrc -PatchFile (Join-Path $ScriptDir "VASPsol_VASP661.patch") -IsDryRun $true
    } else {
        Invoke-StrictPatch -WorkDir $VaspSrc -PatchFile (Join-Path $ScriptDir "vasp6.6.1_vaspsol_cpm.patch") -IsDryRun $true
    }
    Write-Host "[3/3] Dry-run succeeded with 0 fuzz and 0 rejects (no files modified)."
    return
}

$BackupDir = Join-Path $VaspSrc ".backup_pre_cpvasp661"
if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
    foreach ($f in @("main.F", "mpi.F", "pot.F", "reader.F", "solvation.F")) {
        Copy-Item -Path (Join-Path $VaspSrc $f) -Destination (Join-Path $BackupDir $f)
    }
    Write-Host "      Saved clean original backups to: $BackupDir"
}

if ($VaspSolOnly) {
    Write-Host "[2/3] Applying standalone VASPsol 6.6.1..."
    Copy-Item -Force -Path (Join-Path $ScriptDir "vaspsol\solvation.F") -Destination (Join-Path $VaspSrc "solvation.F")
    Invoke-StrictPatch -WorkDir $VaspSrc -PatchFile (Join-Path $ScriptDir "VASPsol_VASP661.patch") -IsDryRun $false
} elseif ($TwoStep) {
    Write-Host "[2/3] Applying two-step VASPsol 6.6.1 + CP-VASP 6.6.1..."
    Copy-Item -Force -Path (Join-Path $ScriptDir "vaspsol\solvation.F") -Destination (Join-Path $VaspSrc "solvation.F")
    Invoke-StrictPatch -WorkDir $VaspSrc -PatchFile (Join-Path $ScriptDir "VASPsol_VASP661.patch") -IsDryRun $false
    Invoke-StrictPatch -WorkDir $VaspSrc -PatchFile (Join-Path $ScriptDir "vasp6.6.1_cpm.patch") -IsDryRun $false
} else {
    Write-Host "[2/3] Applying combined VASPsol + CP-VASP 6.6.1..."
    Copy-Item -Force -Path (Join-Path $ScriptDir "solvation.F") -Destination (Join-Path $VaspSrc "solvation.F")
    Invoke-StrictPatch -WorkDir $VaspSrc -PatchFile (Join-Path $ScriptDir "vasp6.6.1_vaspsol_cpm.patch") -IsDryRun $false
}

$rejs = Get-ChildItem -Path $VaspSrc -Filter "*.rej" -ErrorAction SilentlyContinue
if ($null -ne $rejs -and $rejs.Count -gt 0) {
    throw "Reject files detected in ${VaspSrc}: $($rejs.Name -join ', ')"
}

Write-Host "[3/3] Patch applied cleanly (0 rejects, 0 fuzz)."
