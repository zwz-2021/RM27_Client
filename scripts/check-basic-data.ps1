#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Configuration = 'Debug',
    [switch]$SkipBuild
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$presetName = 'local-' + $Configuration.ToLowerInvariant()
$buildDirectory = Join-Path $projectRoot "build/$presetName"
try {
    if (-not $SkipBuild) {
        & (Join-Path $PSScriptRoot 'build.ps1') -Configuration $Configuration
        if ($LASTEXITCODE -ne 0) { throw 'Client build failed.' }
    }
    $cache = Get-Content -LiteralPath (Join-Path $buildDirectory 'CMakeCache.txt') -Encoding UTF8
    $qtLine = $cache | Where-Object { $_ -match '^Qt6_DIR:[^=]+=' } | Select-Object -First 1
    $compilerLine = $cache | Where-Object { $_ -match '^CMAKE_CXX_COMPILER:[^=]+=' } | Select-Object -First 1
    $ctestLine = $cache | Where-Object { $_ -match '^CMAKE_CTEST_COMMAND:[^=]+=' } | Select-Object -First 1
    if (-not $qtLine -or -not $compilerLine -or -not $ctestLine) { throw 'Build cache is incomplete.' }
    $qtRoot = [IO.Path]::GetFullPath((Join-Path ($qtLine -replace '^[^=]+=', '') '../../..'))
    $compilerBin = Split-Path -Parent ($compilerLine -replace '^[^=]+=', '')
    $ctest = $ctestLine -replace '^[^=]+=', ''
    $python = Join-Path $projectRoot 'simulator/.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        throw 'Install simulator Python dependencies first: simulator/scripts/start.ps1 -Install'
    }
    $oldPath = $env:PATH
    try {
        $env:PATH = (Join-Path $qtRoot 'bin') + ";$compilerBin;$oldPath"
        & $ctest --test-dir $buildDirectory --output-on-failure -R '^(protocol_basic|protocol_custom_control|protocol_map_click_cmd|protocol_rune_activate|protocol_assembly_command|protocol_tech_core_motion_state|protocol_performance_sync|protocol_sentry_status_sync|protocol_sentry_ctrl|protocol_performance_command|protocol_dart)$'
        if ($LASTEXITCODE -ne 0) { throw 'C++ basic protocol checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_basic_data.py') --client-check (Join-Path $buildDirectory 'bin/RM27_ProtocolCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ basic protocol checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_custom_control.py') --client-check (Join-Path $buildDirectory 'bin/RM27_CustomControlCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ CustomControl checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_map_click_cmd.py') --client-check (Join-Path $buildDirectory 'bin/RM27_MapClickCmdCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ MapClickCmd checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_rune_activate.py') --client-check (Join-Path $buildDirectory 'bin/RM27_RuneActivateCommandCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ rune request checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_assembly_command.py') --client-check (Join-Path $buildDirectory 'bin/RM27_AssemblyCommandCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ assembly request checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_tech_core_motion_state.py') --client-check (Join-Path $buildDirectory 'bin/RM27_TechCoreMotionStateSyncCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ tech core motion state checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_performance_sync.py') --client-check (Join-Path $buildDirectory 'bin/RM27_PerformanceSyncCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ performance sync checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_sentry_status_sync.py') --client-check (Join-Path $buildDirectory 'bin/RM27_SentryStatusSyncCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ sentry status checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_sentry_ctrl.py') --client-check (Join-Path $buildDirectory 'bin/RM27_SentryCtrlCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ sentry control checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_performance_command.py') --client-check (Join-Path $buildDirectory 'bin/RM27_PerformanceCommandCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ performance request checks failed.' }
        & $python (Join-Path $projectRoot 'tests/check_dart.py') --client-check (Join-Path $buildDirectory 'bin/RM27_DartCheck.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Python/C++ dart protocol checks failed.' }
        Push-Location -LiteralPath $projectRoot
        try {
            & $python -m simulator.tools.check_base_data
            if ($LASTEXITCODE -ne 0) { throw 'Simulator basic payload and console checks failed.' }
            & $python -m simulator.tools.check_rune_activate
            if ($LASTEXITCODE -ne 0) { throw 'Simulator rune request checks failed.' }
            & $python -m simulator.tools.check_performance_sync
            if ($LASTEXITCODE -ne 0) { throw 'Simulator performance sync checks failed.' }
        }
        finally { Pop-Location }
    }
    finally { $env:PATH = $oldPath }
}
catch {
    Write-Error $_ -ErrorAction Continue
    exit 1
}
exit 0
