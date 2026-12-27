# 本机开发入口共用。独立发行包不读取 CMake 缓存或本机预设。
function Get-Rm27Build([string]$Configuration, [bool]$HevcProbe = $false) {
    $projectRoot = Split-Path -Parent $PSScriptRoot
    $presetName = 'local-' + $Configuration.ToLowerInvariant()
    $directory = Join-Path $projectRoot "build/$presetName"
    $program = if ($HevcProbe) { 'RM27_HevcDecodeProbe' } else { 'RM27_Client' }
    return [pscustomobject]@{
        ProjectRoot = $projectRoot
        Preset = $presetName
        Directory = $directory
        Program = $program
        Executable = [IO.Path]::GetFullPath((Join-Path $directory "bin/$program.exe"))
        CachePath = Join-Path $directory 'CMakeCache.txt'
    }
}

function Get-Rm27CMake([string]$ProjectRoot, [string]$PresetName) {
    $userPresetsPath = Join-Path $ProjectRoot 'CMakeUserPresets.json'
    if (-not (Test-Path -LiteralPath $userPresetsPath -PathType Leaf)) {
        throw 'Copy CMakeUserPresets.json.example to CMakeUserPresets.json and edit its tool paths first.'
    }
    $userPresets = Get-Content -LiteralPath $userPresetsPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $preset = @($userPresets.configurePresets | Where-Object { $_.name -eq $PresetName })
    if ($preset.Count -ne 1) {
        throw "Expected exactly one '$PresetName' configure preset in CMakeUserPresets.json."
    }

    # 本机预设列出实际安装路径，继承关系交给 CMake。
    $toolFiles = @{
        RM27_CMAKE_ROOT = 'bin/cmake.exe'
        RM27_QT_ROOT = 'bin/Qt6Core.dll'
        RM27_MINGW_ROOT = 'bin/g++.exe'
        RM27_NINJA_ROOT = 'ninja.exe'
    }
    foreach ($entry in $toolFiles.GetEnumerator()) {
        $root = [string]$preset[0].environment.($entry.Key)
        if ([string]::IsNullOrWhiteSpace($root) -or -not [IO.Path]::IsPathRooted($root)) {
            throw "Set $($entry.Key) to an absolute installation path in preset '$PresetName'."
        }
        $toolPath = Join-Path $root $entry.Value
        if (-not (Test-Path -LiteralPath $toolPath -PathType Leaf)) {
            throw "Cannot find '$toolPath'. Update $($entry.Key) in CMakeUserPresets.json."
        }
    }
    return Join-Path $preset[0].environment.RM27_CMAKE_ROOT 'bin/cmake.exe'
}

function Get-Rm27CacheValue([string[]]$Lines, [string]$Name) {
    $pattern = '^' + [regex]::Escape($Name) + ':[^=]+=(.*)$'
    foreach ($line in $Lines) {
        if ($line -match $pattern) {
            return $Matches[1]
        }
    }
    throw "Missing $Name in CMakeCache.txt. Build this configuration first."
}

function Get-Rm27RuntimePaths([string]$CachePath) {
    # 从构建结果读取配套 Qt 和 MinGW 路径，避免误用另一版本的 DLL。
    $cache = Get-Content -LiteralPath $CachePath -Encoding UTF8
    $qtPackage = Get-Rm27CacheValue $cache 'Qt6_DIR'
    $qtRoot = [IO.Path]::GetFullPath((Join-Path $qtPackage '../../..'))
    $qtBin = Join-Path $qtRoot 'bin'
    $compilerBin = Split-Path -Parent (Get-Rm27CacheValue $cache 'CMAKE_CXX_COMPILER')
    if (-not (Test-Path -LiteralPath (Join-Path $qtBin 'Qt6Core.dll') -PathType Leaf) -or
        -not (Test-Path -LiteralPath (Join-Path $compilerBin 'g++.exe') -PathType Leaf)) {
        throw 'The cached Qt/MinGW installation no longer exists. Update local presets and rebuild.'
    }
    return [pscustomobject]@{
        Cache = $cache
        QtBin = $qtBin
        CompilerBin = $compilerBin
    }
}
