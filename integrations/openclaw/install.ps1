param([string]$Version = '2026.10.4')
$ErrorActionPreference = 'Stop'
# Only scripts and the pinned lock/ files stay with the project (on the external drive);
# state, credentials and workspace live on the local disk (see openclaw.ps1).
# The npm runtime and its cache live on the computer's local disk: unpacking tens of
# thousands of small files onto a removable exFAT drive takes hours instead of minutes.
$projectRoot = [IO.Path]::GetFullPath($PSScriptRoot)
$installRoot = & (Join-Path $PSScriptRoot 'machine-root.ps1')
$runtimeDir = Join-Path $installRoot 'runtime'
$cacheDir = Join-Path $installRoot 'cache\npm'
$lockPath = Join-Path $installRoot 'install.lock'
$legacyRuntimeDir = Join-Path $projectRoot 'runtime'
$legacyCacheDir = Join-Path $projectRoot 'cache\npm'
# Small copy of the pinned manifest + lockfile kept with the project for other machines.
$projectLockDir = Join-Path $projectRoot 'lock'
New-Item -ItemType Directory -Force -Path $installRoot | Out-Null

function Invoke-ProjectInstall {
    $suffix = [guid]::NewGuid().ToString('N').Substring(0, 12)
    $stageDir = Join-Path $installRoot "runtime-staging-$suffix"
    $backupDir = Join-Path $installRoot "runtime-backup-$suffix"
    New-Item -ItemType Directory -Force -Path $stageDir, $cacheDir | Out-Null
    # Seed the local cache from the copy on the USB drive so packages are not downloaded again.
    if ((Test-Path -LiteralPath (Join-Path $legacyCacheDir '_cacache')) -and !(Test-Path -LiteralPath (Join-Path $cacheDir '_cacache'))) {
        Write-Output 'Copying cached npm downloads from the project drive...'
        & robocopy.exe (Join-Path $legacyCacheDir '_cacache') (Join-Path $cacheDir '_cacache') /E /NFL /NDL /NJH /NJS /NP /R:1 /W:1 | Out-Null
        if ($LASTEXITCODE -ge 8) { Write-Output 'Cache copy incomplete; missing packages will be downloaded.' }
    }
    Write-Output "Installing into $stageDir. Leave this terminal open; do not run another installer."
    # Reuse a pinned lockfile from the local runtime, the project copy, or the old USB runtime.
    $reuseFrom = $null
    foreach ($candidate in @($runtimeDir, $projectLockDir, $legacyRuntimeDir)) {
        $manifest = Join-Path $candidate 'package.json'
        $lockfile = Join-Path $candidate 'package-lock.json'
        if ((Test-Path -LiteralPath $manifest) -and (Test-Path -LiteralPath $lockfile)) {
            $existingManifest = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
            if ($existingManifest.dependencies.openclaw -eq $Version) { $reuseFrom = $candidate; break }
        }
    }
    if ($reuseFrom) {
        Copy-Item -LiteralPath (Join-Path $reuseFrom 'package.json'), (Join-Path $reuseFrom 'package-lock.json') -Destination $stageDir
        & npm.cmd ci --prefix $stageDir --cache $cacheDir --prefer-offline --no-audit --no-fund --fetch-retries=1 --fetch-timeout=30000 --loglevel=http
    } else {
        & npm.cmd install --prefix $stageDir --cache $cacheDir --save-exact --prefer-offline --no-audit --no-fund --fetch-retries=1 --fetch-timeout=30000 --loglevel=http "openclaw@$Version"
    }
    if ($LASTEXITCODE -ne 0) { throw "Installation failed. Previous runtime and credentials preserved. Staging files: $stageDir" }
    & node (Join-Path $stageDir 'node_modules/openclaw/openclaw.mjs') --version
    if ($LASTEXITCODE -ne 0) { throw "Downloaded CLI failed its startup check. Previous runtime preserved. Staging files: $stageDir" }
    # Only rename verified direct children of the local install directory; never delete.
    foreach ($candidate in @($runtimeDir, $stageDir, $backupDir)) {
        if ([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($candidate)) -ne $installRoot) { throw 'Unsafe runtime path.' }
    }
    if (Test-Path -LiteralPath $runtimeDir) { Move-Item -LiteralPath $runtimeDir -Destination $backupDir }
    try { Move-Item -LiteralPath $stageDir -Destination $runtimeDir }
    catch {
        if ((Test-Path -LiteralPath $backupDir) -and !(Test-Path -LiteralPath $runtimeDir)) { Move-Item -LiteralPath $backupDir -Destination $runtimeDir }
        throw
    }
    New-Item -ItemType Directory -Force -Path $projectLockDir | Out-Null
    Copy-Item -LiteralPath (Join-Path $runtimeDir 'package.json'), (Join-Path $runtimeDir 'package-lock.json') -Destination $projectLockDir -Force
    & (Join-Path $projectRoot 'openclaw.ps1') --version
    if (Test-Path -LiteralPath $backupDir) { Write-Output "Installation verified. Prior runtime preserved at $backupDir. Project credentials were not changed." }
    else { Write-Output "Installation verified at $runtimeDir. Project credentials were not changed." }
}

try { $installLock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None') }
catch { throw 'Another project installer is running. Wait for it to finish; do not start a second copy.' }
try {
    $entry = Join-Path $runtimeDir 'node_modules/openclaw/openclaw.mjs'
    $packagePath = Join-Path $runtimeDir 'node_modules/openclaw/package.json'
    if ((Test-Path -LiteralPath $packagePath) -and (Test-Path -LiteralPath $entry)) {
        try {
            $installed = Get-Content -LiteralPath $packagePath -Raw | ConvertFrom-Json
            if ($installed.version -eq $Version) {
                & (Join-Path $projectRoot 'openclaw.ps1') --version
                Write-Output 'This version is already installed and starts successfully. No download needed.'
                return
            }
        } catch { Write-Output 'Existing runtime failed validation; preparing a fresh replacement.' }
    }
    Invoke-ProjectInstall
} finally { $installLock.Dispose() }
