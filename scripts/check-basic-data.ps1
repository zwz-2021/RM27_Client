#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Configuration = 'Debug',
    [switch]$SkipBuild
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'check-tools.ps1')

try {
    if (-not $SkipBuild) {
        & (Join-Path $PSScriptRoot 'build.ps1') -Configuration $Configuration
        if ($LASTEXITCODE -ne 0) { throw 'Client build failed.' }
    }
    $build = Get-Rm27Build $Configuration
    $tools = Get-Rm27CheckPaths $build
    $python = $tools.Python
    if (-not (Test-Path -LiteralPath $python)) {
        throw 'Install simulator Python dependencies first: simulator/scripts/start.ps1 -Install'
    }
    $oldPath = $env:PATH
    try {
        $env:PATH = "$($tools.RuntimePath);$oldPath"
        $checks = @(Get-Rm27ProtocolChecks)
        $filter = '^(' + ($checks.Test -join '|') + ')$'
        & $tools.CTest --test-dir $build.Directory --output-on-failure -R $filter
        if ($LASTEXITCODE -ne 0) { throw 'C++ basic protocol checks failed.' }
        foreach ($check in $checks) {
            $driver = Join-Path $tools.Tests "check_$($check.Driver).py"
            $executable = Join-Path $tools.Bin "RM27_$($check.Tool).exe"
            & $python $driver --client-check $executable
            if ($LASTEXITCODE -ne 0) { throw "Python/C++ $($check.Label) checks failed." }
        }

        Push-Location -LiteralPath $build.ProjectRoot
        try {
            & $python -m simulator.tools.check_base_data
            if ($LASTEXITCODE -ne 0) { throw 'Simulator basic payload and console checks failed.' }
            & $python -m simulator.tools.check_rune_activate
            if ($LASTEXITCODE -ne 0) { throw 'Simulator rune request checks failed.' }
            & $python -m simulator.tools.check_performance_sync
            if ($LASTEXITCODE -ne 0) { throw 'Simulator performance sync checks failed.' }
        } finally {
            Pop-Location
        }
    } finally {
        $env:PATH = $oldPath
    }
} catch {
    Write-Error $_ -ErrorAction Continue
    exit 1
}
exit 0
