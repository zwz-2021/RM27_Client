#requires -Version 5.1
[CmdletBinding(DefaultParameterSetName = 'Client')]
param(
    [Parameter(Position = 0)]
    [ValidateSet('Debug', 'Release')]
    [string]$Configuration = 'Debug',

    [Parameter(Position = 1, ParameterSetName = 'Client')]
    [string]$ConfigFile,
    [Parameter(Position = 2, ParameterSetName = 'Client')]
    [string]$LogDirectory,
    [Parameter(ParameterSetName = 'Client')]
    [switch]$TraceSimulatedVideo,
    [Parameter(ParameterSetName = 'Client')]
    [switch]$TraceSimulatedReplay,
    [Parameter(ParameterSetName = 'Client')]
    [switch]$TraceSimulatedTimeline,

    [Parameter(Mandatory, ParameterSetName = 'Hevc')]
    [string[]]$HevcFile,
    [Parameter(ParameterSetName = 'Hevc')]
    [ValidateRange(1, 2147483647)]
    [int]$StopAfter,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'local-build.ps1')

function Resolve-Rm27InputPath([string]$Root, [string]$File) {
    if ([IO.Path]::IsPathRooted($File)) { return $File }
    return Join-Path $Root $File
}

function Get-HevcArguments([string]$Root, [bool]$HasLimit) {
    if ($HasLimit) {
        '--stop-after'
        [string]$StopAfter
    }
    foreach ($file in $HevcFile) {
        Resolve-Rm27InputPath $Root $file
    }
}

function Get-ClientArguments([string]$Root) {
    # 环境由选机页决定。仅在开发者明确指定时传入样例或离线预览配置。
    if ($ConfigFile) {
        $path = Resolve-Rm27InputPath $Root $ConfigFile
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Configuration file not found: $path"
        }
        '--config'
        $path
    }
    if ($LogDirectory) {
        '--log-dir'
        Resolve-Rm27InputPath $Root $LogDirectory
    }

    if ($TraceSimulatedTimeline) {
        '--trace-simulated-timeline'
    } elseif ($TraceSimulatedReplay) {
        '--trace-simulated-replay'
    } elseif ($TraceSimulatedVideo) {
        '--trace-simulated-video'
    }
}

function Invoke-Rm27Program($Build, [string[]]$ProgramArguments, [bool]$IsHevc) {
    if (-not (Test-Path -LiteralPath $Build.Executable -PathType Leaf) -or
        -not (Test-Path -LiteralPath $Build.CachePath -PathType Leaf)) {
        throw "No $($Build.Preset) build found. Run scripts/build.ps1 -Configuration $Configuration first."
    }

    $runtime = Get-Rm27RuntimePaths $Build.CachePath
    $previousPath = $env:PATH
    $previousEncoding = [Console]::OutputEncoding
    Push-Location -LiteralPath $Build.ProjectRoot
    try {
        $env:PATH = "$($runtime.QtBin);$($runtime.CompilerBin);$previousPath"
        Write-Host "Running $($Build.Executable)"
        if ($IsHevc) {
            [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
            & $Build.Executable @ProgramArguments
        } else {
            # Windows 图形程序通过管道等待结束，保留调用方的退出码检查。
            & $Build.Executable @ProgramArguments | Out-Host
        }
        $programExitCode = $LASTEXITCODE
    } finally {
        if ($IsHevc) { [Console]::OutputEncoding = $previousEncoding }
        $env:PATH = $previousPath
        Pop-Location
    }
    if ($programExitCode -ne 0) {
        throw "$($Build.Program) exited with code $programExitCode."
    }
}

try {
    $isHevc = $PSCmdlet.ParameterSetName -eq 'Hevc'
    $build = Get-Rm27Build $Configuration $isHevc
    if ($isHevc) {
        $programArguments = @(Get-HevcArguments $build.ProjectRoot ($PSBoundParameters.ContainsKey('StopAfter')))
        $buildTarget = @{ HevcProbe = $true }
    } else {
        $programArguments = @(Get-ClientArguments $build.ProjectRoot)
        $buildTarget = @{ ClientOnly = $true }
    }

    if (-not $SkipBuild) {
        & (Join-Path $PSScriptRoot 'build.ps1') -Configuration $Configuration @buildTarget
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    Invoke-Rm27Program $build $programArguments $isHevc
} catch {
    Write-Error $_ -ErrorAction Continue
    exit 1
}
exit 0
