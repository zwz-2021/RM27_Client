#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Configuration = 'Debug',
    [switch]$SkipBuild,
    [ValidateRange(1, 1000)][int]$Cycles = 100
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
        throw 'Install simulator dependencies first: simulator/scripts/start.ps1 -Install'
    }
    & $python -c 'import amqtt, requests, socketio, websocket'
    if ($LASTEXITCODE -ne 0) {
        throw 'Install test dependencies: simulator/.venv/Scripts/python.exe -m pip install -e "simulator[test]"'
    }
    $oldPath = $env:PATH
    try {
        $env:PATH = "$($tools.RuntimePath);$oldPath"
        & $tools.CTest --test-dir $build.Directory --output-on-failure -R '^(basic_session|config_save)$'
        if ($LASTEXITCODE -ne 0) { throw 'Client configuration or session checks failed.' }

        Push-Location -LiteralPath $build.ProjectRoot
        try {
            $executable = Join-Path $tools.Bin 'RM27_MqttCheck.exe'
            $checkArguments = @('--client-check', $executable, '--cycles', $Cycles)
            & $python (Join-Path $tools.Tests 'check_mqtt_receive.py') @checkArguments
            if ($LASTEXITCODE -ne 0) { throw 'Real Qt MQTT receive checks failed; see printed evidence directory.' }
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
