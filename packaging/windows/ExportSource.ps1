#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [Parameter(Mandatory)][string]$DependencyCache,
    [string]$Revision = 'HEAD'
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$root = (Resolve-Path -LiteralPath "$PSScriptRoot\..\..").Path

function Read-Rm27Revision([string[]]$Arguments) {
    $output = & git -C $root @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Git source query failed ($LASTEXITCODE)." }
    return $output
}

function Get-Rm27DependencyRecords([string]$Commit, [string]$Cache) {
    # Read only this revision's pinned files. Never bundle the entire local cache.
    foreach ($module in 'Protobuf', 'PahoMqtt') {
        $source = Read-Rm27Revision @('show', "$Commit`:cmake/$module.cmake")
        $hash = $null
        foreach ($line in $source) {
            if ($line -match '^\s*URL_HASH\s+SHA256=([a-f0-9]{64})\s*$') {
                $hash = $Matches[1]
            } elseif ($line -match '^\s*DOWNLOAD_NAME\s+([a-zA-Z0-9_.-]+\.tar\.gz)\s*$') {
                $name = $Matches[1]
                $file = Join-Path $Cache $name
                $actual = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
                if (!$hash -or $hash -ne $actual) { throw "Dependency checksum mismatch: $name" }
                [pscustomobject]@{ File = $file; Name = $name; Sha256 = $hash }
                $hash = $null
            }
        }
    }
}

function Write-Rm27DependencyZip([string]$Path, [object[]]$Records) {
    $archive = [IO.Compression.ZipFile]::Open($Path, [IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($record in $Records) {
            $entry = 'dependency-downloads/' + $record.Name
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $archive, $record.File, $entry, [IO.Compression.CompressionLevel]::NoCompression)
        }
    } finally {
        $archive.Dispose()
    }
}

function New-Rm27FileRecord([string]$Path) {
    return [ordered]@{
        name = [IO.Path]::GetFileName($Path)
        sha256 = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    }
}

$commit = Read-Rm27Revision @('rev-parse', '--verify', '--end-of-options', "$Revision^{commit}")
if ($commit -cnotmatch '^[0-9a-f]{40}$') { throw 'A full Git commit is required.' }
$project = (Read-Rm27Revision @('show', "$commit`:CMakeLists.txt")) -join "`n"
if ($project -notmatch 'project\(RM27Client\s+VERSION\s+([0-9]+\.[0-9]+\.[0-9]+)\s') {
    throw 'Missing RM27Client version.'
}
$version = $Matches[1]
$short = $commit.Substring(0, 12)
$stem = "RM27_Client-$version-$short"
$cache = (Resolve-Path -LiteralPath $DependencyCache).Path
$records = @(Get-Rm27DependencyRecords $commit $cache)
if ($records.Count -ne 3) { throw 'Review the dependency set before exporting this revision.' }

# 即使有人误把本机设置加入 Git，也不能把本机许可交给接手的人。
$files = @(Read-Rm27Revision @('ls-tree', '-r', '--name-only', $commit))
foreach ($path in $files) {
    if ($path -match '(^|/)(build|logs|\.venv|connections)/|(^|/)(CMakeUserPresets\.json|\.env)$|\.(exe|dll|log|jsonl|pem|key|pfx)$' -or
        ($path -match '^configs/.*\.json$' -and $path -notmatch '^configs/(defaults|[\w.-]+\.example)\.json$')) {
        throw "Unexpected source archive entry: $path"
    }
    if ($path -match '^configs/.*\.json$') {
        $config = (Read-Rm27Revision @('show', "$commit`:$path")) -join "`n" | ConvertFrom-Json
        if ($null -ne $config.permissions) { throw "Remove local permissions from example: $path" }
    }
}
$destination = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $destination) { throw 'Use a new output directory.' }
[void][IO.Directory]::CreateDirectory($destination)
$sourceZip = Join-Path $destination "$stem-source.zip"
$cacheZip = Join-Path $destination "$stem-dependencies.zip"
$sourceFolder = "$stem-source"
& git -C $root archive --format=zip "--prefix=$sourceFolder/" "--output=$sourceZip" $commit
if ($LASTEXITCODE) { throw "Source export failed ($LASTEXITCODE)." }
Write-Rm27DependencyZip $cacheZip $records

$info = [ordered]@{
    version = $version
    commit = $commit
    source = New-Rm27FileRecord $sourceZip
    sourceFiles = $files.Count
    dependencies = New-Rm27FileRecord $cacheZip
    downloads = @($records | ForEach-Object { [ordered]@{ name = $_.Name; sha256 = $_.Sha256 } })
}
$descriptor = Join-Path $destination 'source-manifest.json'
[IO.File]::WriteAllText($descriptor, ($info | ConvertTo-Json -Depth 5) + "`n", [Text.UTF8Encoding]::new($false))
[pscustomobject]@{
    Commit = $commit
    Version = $version
    Stem = $stem
    SourceZip = $sourceZip
    SourceFolder = $sourceFolder
    CacheZip = $cacheZip
    SourceManifest = $descriptor
}
