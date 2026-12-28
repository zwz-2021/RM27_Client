#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$BuildDirectory,
    [Parameter(Mandatory)][string]$RuntimeDirectory,
    [Parameter(Mandatory)][string]$ZipPath,
    [string]$SourceManifest
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$build = (Resolve-Path -LiteralPath $BuildDirectory).Path
$runtime = (Resolve-Path -LiteralPath $RuntimeDirectory).Path
$zip = [IO.Path]::GetFullPath($ZipPath)
$manifest = Join-Path $runtime 'release-manifest.json'
if ((Test-Path -LiteralPath $zip) -or (Test-Path -LiteralPath $manifest) -or
    $zip.StartsWith($runtime + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Use a fresh runtime directory and a new ZIP path outside it.'
}

function Read-Rm27Settings([string]$Directory) {
    $values = @{}
    foreach ($line in Get-Content -LiteralPath "$Directory\CMakeCache.txt" -Encoding UTF8) {
        if ($line -match '^([^#/:][^:]*):[^=]+=(.*)$') {
            $values[$Matches[1]] = $Matches[2]
        }
    }
    if ($values.CMAKE_BUILD_TYPE -ne 'Release' -or !$values.RM27_SOURCE_REVISION) {
        throw 'The package requires an identified Release build.'
    }
    return $values
}

function Get-Rm27Digest([string]$File) {
    return (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-Rm27SourceRecord($Settings, [string]$Descriptor) {
    $revision = $Settings.RM27_SOURCE_REVISION
    if ($revision -eq 'local' -and !$Descriptor) { return $null }
    $record = Get-Content -LiteralPath $Descriptor -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($record.version -cne $Settings.CMAKE_PROJECT_VERSION -or
        $record.commit -cnotmatch '^[a-f0-9]{40}$' -or $record.commit.Substring(0, 12) -cne $revision) {
        throw 'The source manifest does not match this build.'
    }
    foreach ($item in $record.source, $record.dependencies) {
        $file = Join-Path (Split-Path -Parent $Descriptor) ([IO.Path]::GetFileName($item.name))
        if ((Get-Rm27Digest $file) -ne $item.sha256) { throw "Archive checksum mismatch: $file" }
    }
    return [ordered]@{
        commit = $record.commit
        sourceSha256 = $record.source.sha256
        dependenciesSha256 = $record.dependencies.sha256
    }
}

function Get-Rm27RuntimeFiles([string]$Directory) {
    # 主程序以外仅保留独立解码器。JSON 只允许随许可证分发的组件清单与素材来源。
    foreach ($file in Get-ChildItem -LiteralPath $Directory -Force -Recurse | Sort-Object FullName) {
        $path = $file.FullName.Substring($Directory.Length + 1).Replace('\', '/')
        if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked path: $path" }
        if ($file.PSIsContainer) { continue }
        if (($path -match '^configs/' -and $path -cne 'configs/Permissions.md') -or
            ($path -match '\.json$' -and $path -notmatch '^licenses/(Qt/[^/]+\.spdx|FieldMap/upstream-public-assets)\.json$')) {
            throw "Unexpected configuration: $path"
        }
        if ($path -match '(^|/)(connections|logs|simulator|\.venv|build|qmltooling)/' -or
            $path -match '\.(cmd|bat|lnk|vbs|log|jsonl|py|ps1|pdb|pem|key|pfx)$' -or
            ($path -match '\.exe$' -and $path -notin 'RM27_Client.exe', 'runtime/ffmpeg/ffmpeg.exe')) {
            throw "Unexpected runtime file: $path"
        }
        [ordered]@{ path = $path; bytes = $file.Length; sha256 = Get-Rm27Digest $file.FullName }
    }
}

function Write-Rm27RuntimeZip([string]$Path, [string]$Directory, [string[]]$Names) {
    $archive = [IO.Compression.ZipFile]::Open($Path, [IO.Compression.ZipArchiveMode]::Create)
    try {
        $prefix = [IO.Path]::GetFileNameWithoutExtension($Path) + '/'
        foreach ($name in $Names) {
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $archive, (Join-Path $Directory $name), $prefix + $name, [IO.Compression.CompressionLevel]::Optimal)
        }
    } finally {
        $archive.Dispose()
    }
}

$settings = Read-Rm27Settings $build
$source = Get-Rm27SourceRecord $settings $SourceManifest
if ((Get-Rm27Digest "$build\bin\RM27_Client.exe") -ne (Get-Rm27Digest "$runtime\RM27_Client.exe")) {
    throw 'The executable was not produced by this build.'
}
$files = @(Get-Rm27RuntimeFiles $runtime)
$names = @($files | ForEach-Object { $_.path })
foreach ($name in 'qt.conf', 'platforms/qwindows.dll', 'qml/QtQuick/qmldir', 'Qt6Multimedia.dll',
    'runtime/ffmpeg/ffmpeg.exe', 'configs/Permissions.md', 'handbook/Start.md', 'handbook/Subscriptions.md',
    'handbook/UiData.md', 'handbook/Operations.md', 'handbook/Handoff.md', 'licenses/ThirdParty.md') {
    if ($names -notcontains $name) { throw "Missing file: $name" }
}
$qt = (Get-Item -LiteralPath "$runtime\Qt6Core.dll").VersionInfo.ProductVersion
$compiler = & $settings.CMAKE_CXX_COMPILER -dumpfullversion
if ($LASTEXITCODE -ne 0 -or !$compiler) { throw 'Cannot identify the compiler.' }
$ffmpeg = Get-Content -LiteralPath "$runtime\licenses\FFmpeg\README.txt" -Raw -Encoding UTF8
if ($ffmpeg -notmatch '(?m)^Version:\s+([^\s]+)') { throw 'Missing FFmpeg build identity.' }
$decoder = $Matches[1]
$version = $settings.CMAKE_PROJECT_VERSION + '+' + $settings.RM27_SOURCE_REVISION
$record = [ordered]@{
    schema = 2
    application = 'RM27_Client'
    version = $version
    configuration = 'Release'
    target = 'windows-x86_64'
    source = $source
    createdUtc = [DateTime]::UtcNow.ToString('o')
    entryPoint = 'RM27_Client.exe'
    defaults = [ordered]@{ mode = 'official'; team = 'red'; autoConnect = $false; seat = $null; robotId = $null }
    tools = [ordered]@{
        qt = $qt
        mingw = $compiler
        cmake = "$($settings.CMAKE_CACHE_MAJOR_VERSION).$($settings.CMAKE_CACHE_MINOR_VERSION).$($settings.CMAKE_CACHE_PATCH_VERSION)"
        generator = $settings.CMAKE_GENERATOR
        ffmpeg = $decoder
    }
    files = $files
}
[IO.File]::WriteAllText($manifest, ($record | ConvertTo-Json -Depth 6) + "`n", [Text.UTF8Encoding]::new($false))
Write-Rm27RuntimeZip $zip $runtime ($names + 'release-manifest.json')
[pscustomobject]@{
    Version = $version
    Files = $files.Count
    RuntimeZip = $zip
    Sha256 = Get-Rm27Digest $zip
}
