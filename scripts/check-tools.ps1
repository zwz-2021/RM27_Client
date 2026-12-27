# 本地开发检查共用，客户端启动和独立发行包不需要 Python。
. (Join-Path $PSScriptRoot 'local-build.ps1')

function Get-Rm27CheckPaths($Build) {
    $runtime = Get-Rm27RuntimePaths $Build.CachePath
    return [pscustomobject]@{
        CTest = Get-Rm27CacheValue $runtime.Cache 'CMAKE_CTEST_COMMAND'
        Python = Join-Path $Build.ProjectRoot 'simulator/.venv/Scripts/python.exe'
        RuntimePath = "$($runtime.QtBin);$($runtime.CompilerBin)"
        Bin = Join-Path $Build.Directory 'bin'
        Tests = Join-Path $Build.ProjectRoot 'tests'
    }
}

function Get-Rm27ProtocolChecks {
    # 同一组 CTest、Python 调用文件和命令行工具按执行顺序逐行对应。
    return @(
        [pscustomobject]@{ Test = 'protocol_basic'; Driver = 'basic_data'; Tool = 'ProtocolCheck'; Label = 'basic protocol' }
        [pscustomobject]@{ Test = 'protocol_custom_control'; Driver = 'custom_control'; Tool = 'CustomControlCheck'; Label = 'CustomControl' }
        [pscustomobject]@{ Test = 'protocol_map_click_cmd'; Driver = 'map_click_cmd'; Tool = 'MapClickCmdCheck'; Label = 'MapClickCmd' }
        [pscustomobject]@{ Test = 'protocol_rune_activate'; Driver = 'rune_activate'; Tool = 'RuneActivateCommandCheck'; Label = 'rune request' }
        [pscustomobject]@{ Test = 'protocol_assembly_command'; Driver = 'assembly_command'; Tool = 'AssemblyCommandCheck'; Label = 'assembly request' }
        [pscustomobject]@{ Test = 'protocol_tech_core_motion_state'; Driver = 'tech_core_motion_state'; Tool = 'TechCoreMotionStateSyncCheck'; Label = 'tech core motion state' }
        [pscustomobject]@{ Test = 'protocol_performance_sync'; Driver = 'performance_sync'; Tool = 'PerformanceSyncCheck'; Label = 'performance sync' }
        [pscustomobject]@{ Test = 'protocol_sentry_status_sync'; Driver = 'sentry_status_sync'; Tool = 'SentryStatusSyncCheck'; Label = 'sentry status' }
        [pscustomobject]@{ Test = 'protocol_sentry_ctrl'; Driver = 'sentry_ctrl'; Tool = 'SentryCtrlCheck'; Label = 'sentry control' }
        [pscustomobject]@{ Test = 'protocol_performance_command'; Driver = 'performance_command'; Tool = 'PerformanceCommandCheck'; Label = 'performance request' }
        [pscustomobject]@{ Test = 'protocol_dart'; Driver = 'dart'; Tool = 'DartCheck'; Label = 'dart protocol' }
    )
}
