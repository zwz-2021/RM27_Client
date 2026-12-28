#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [Parameter(Mandatory)][string]$FfmpegRoot,
    [string]$Revision = 'HEAD',
    [string]$DependencyCache,
    [string]$CMake = 'cmake.exe',
    [ValidateRange(1, 256)][int]$Jobs = [Math]::Min(8, [Environment]::ProcessorCount)
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$decoder = (Resolve-Path -LiteralPath $FfmpegRoot).Path
$cmakeExe = (Get-Command -Name $CMake -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
if (!$DependencyCache) {
    $DependencyCache = Join-Path $root 'build\dependency-downloads'
}

function Assert-Rm27Tool([string]$Directory, [string]$RelativeFile) {
    if (!$Directory -or !(Test-Path -LiteralPath (Join-Path $Directory $RelativeFile) -PathType Leaf)) {
        throw "Check the toolchain path for $RelativeFile under '$Directory'."
    }
}

function Invoke-Rm27PackageCMake([string[]]$Arguments) {
    & $cmakeExe @Arguments | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "CMake failed ($LASTEXITCODE): $($Arguments[0])" }
}

function Write-Rm27Checksums([string]$Directory, [string[]]$Paths) {
    $lines = foreach ($file in $Paths) {
        $hash = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $([IO.Path]::GetFileName($file))"
    }
    [IO.File]::WriteAllLines((Join-Path $Directory 'SHA256SUMS.txt'), $lines, [Text.Encoding]::ASCII)
}

Assert-Rm27Tool $env:RM27_QT_ROOT 'bin\windeployqt.exe'
Assert-Rm27Tool $env:RM27_MINGW_ROOT 'bin\g++.exe'
Assert-Rm27Tool $env:RM27_NINJA_ROOT 'ninja.exe'
Assert-Rm27Tool $decoder 'bin\ffmpeg.exe'
Assert-Rm27Tool $decoder 'README.txt'
Assert-Rm27Tool $decoder 'LICENSE'

# Export first. All build inputs, including the dependency archives, come from these two ZIPs.
$exporter = Join-Path $root 'packaging\windows\ExportSource.ps1'
$export = & $exporter -Revision $Revision -OutputDirectory $destination -DependencyCache $DependencyCache
$short = $export.Commit.Substring(0, 12)
$work = Join-Path $root ('build\pkg-' + [Guid]::NewGuid().ToString('N').Substring(0, 10))
$source = Join-Path $work $export.SourceFolder
$build = Join-Path $work 'out'
$downloads = Join-Path $work 'dependency-downloads'
$runtime = Join-Path $destination ($export.Stem + '-win64')
$staging = Join-Path $source 'packaging\windows'
Write-Host "Building $($export.Commit) in $work"
[IO.Compression.ZipFile]::ExtractToDirectory($export.SourceZip, $work)
[IO.Compression.ZipFile]::ExtractToDirectory($export.CacheZip, $work)

$previousPath = $env:PATH
Push-Location -LiteralPath $source
try {
    $env:PATH = "$env:RM27_QT_ROOT\bin;$env:RM27_MINGW_ROOT\bin;$env:RM27_NINJA_ROOT;$previousPath"
    Invoke-Rm27PackageCMake @('--preset', 'client-release', '-B', $build,
        "-DRM27_SOURCE_REVISION=$short", "-DRM27_DEPENDENCY_DOWNLOAD_DIR=$downloads")
    Invoke-Rm27PackageCMake @('--build', $build, '--target', 'RM27_Client', '--parallel', "$Jobs")
    Invoke-Rm27PackageCMake @("-DBUILD_DIR=$build", "-DFFMPEG_ROOT=$decoder",
        "-DOUTPUT_DIR=$runtime", '-P', (Join-Path $staging 'StageRuntime.cmake'))
    $seal = Join-Path $staging 'SealRelease.ps1'
    $package = & $seal -BuildDirectory $build -RuntimeDirectory $runtime -ZipPath "$runtime.zip" `
        -SourceManifest $export.SourceManifest
} finally {
    Pop-Location
    $env:PATH = $previousPath
}

Write-Rm27Checksums $destination @($package.RuntimeZip, $export.SourceZip, $export.CacheZip, $export.SourceManifest)
[pscustomobject]@{
    Version = $package.Version
    Commit = $export.Commit
    Application = Join-Path $runtime 'RM27_Client.exe'
    RuntimeZip = $package.RuntimeZip
    SourceZip = $export.SourceZip
    DependencyZip = $export.CacheZip
    Sha256 = $package.Sha256
}
