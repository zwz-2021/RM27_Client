#requires -Version 5.1
[CmdletBinding(DefaultParameterSetName = 'Client')]
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Configuration = 'Debug',

    [ValidateRange(1, 256)]
    [int]$Jobs = [Math]::Min(8, [Environment]::ProcessorCount),
    [Parameter(ParameterSetName = 'Client')]
    [switch]$ClientOnly,
    [Parameter(ParameterSetName = 'Hevc')]
    [switch]$HevcProbe
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'local-build.ps1')

try {
    $build = Get-Rm27Build $Configuration $HevcProbe.IsPresent
    $cmake = Get-Rm27CMake $build.ProjectRoot $build.Preset
    $running = Get-Process -Name $build.Program -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -eq $build.Executable }
    if ($running) {
        throw "Close the running $($build.Preset) $($build.Program) before building; Windows locks its executable."
    }

    # 日常运行只编译要启动的程序及其依赖。检查脚本不指定目标，仍构建整套工具。
    $targets = @()
    if ($ClientOnly -or $HevcProbe) { $targets = @('--target', $build.Program) }
    Push-Location -LiteralPath $build.ProjectRoot
    try {
        Write-Host "Configuring $($build.Preset) ..."
        & $cmake --preset $build.Preset
        if ($LASTEXITCODE -ne 0) {
            throw "CMake configure failed (exit $LASTEXITCODE)."
        }
        Write-Host "Building $($build.Preset) ..."
        & $cmake --build --preset $build.Preset --parallel $Jobs @targets
        if ($LASTEXITCODE -ne 0) {
            throw "CMake build failed (exit $LASTEXITCODE)."
        }
        Write-Host "Built: $($build.Executable)"
    } finally {
        Pop-Location
    }
} catch {
    Write-Error $_ -ErrorAction Continue
    exit 1
}
exit 0
