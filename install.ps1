param(
    [string]$HindsightRoot,
    [switch]$CheckOnly,
    [switch]$SkipSync
)
$ErrorActionPreference = 'Stop'
$InstallArgs = @((Join-Path $PSScriptRoot 'scripts/install.py'))
if ($HindsightRoot) { $InstallArgs += @('--hindsight-root', $HindsightRoot) }
if ($CheckOnly) { $InstallArgs += '--check-only' }
if ($SkipSync) { $InstallArgs += '--skip-sync' }
& python @InstallArgs
exit $LASTEXITCODE
