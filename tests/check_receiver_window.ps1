#requires -Version 5.1
# Drive only the production window with the unique title supplied by the test.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ConfigFile,
    [Parameter(Mandatory)][string]$WindowTitle,
    [ValidateSet('Debug', 'Release')][string]$Configuration = 'Debug'
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'qt_window_helpers.ps1')
$evidence = Split-Path -Parent $ConfigFile
$log = Join-Path $evidence 'window.jsonl'
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Wait-View([string]$Description, [scriptblock]$Condition) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    do {
        $all = Get-Controls
        $text = @{}
        foreach ($name in @('connectionValue', 'identityValue', 'seatLabel', 'healthValue',
                'diagnosticLabel',
                'fieldTab', 'fieldHeading', 'fieldSurface', 'fieldConnection',
                'RobotPositionStatus', 'RobotPathPlanInfoStatus', 'MapClickInfoStatus', 'RadarInfoToClientStatus', 'runeFreshness', 'runeStatus', 'runeArms', 'runeAverage', 'RuneStatusSyncStatus', 'RobotPerformanceSelectionSyncStatus',
                'performanceFreshness', 'performanceChassis', 'performanceShooter')) {
            if ($all.ContainsKey($name)) { $text[$name] = $all[$name].Current.Name }
        }
        if (& $Condition $text) {
            $text['observation'] = $Description
            [IO.File]::AppendAllText($log, (ConvertTo-Json $text -Compress) + [Environment]::NewLine, $utf8)
            return
        }
        Start-Sleep -Milliseconds 100
    } while ($timer.Elapsed.TotalSeconds -lt 12)
    throw "$Description timed out. Last view: $(ConvertTo-Json $text -Compress)"
}

# This driver and Python's monotonic clock use the same Windows performance counter.
function Start-ProfileStop([string]$connection) {
    $start = [Diagnostics.Stopwatch]::GetTimestamp()
    [IO.File]::WriteAllText((Join-Path $evidence "stop-$connection.flag"), 'stop')
    return $start
}

function Write-ProfileStop([string]$operation, [long]$start) {
    $frequency = [double][Diagnostics.Stopwatch]::Frequency
    $record = @{ operation = $operation; requestedAt = $start / $frequency
                 observedAt = [Diagnostics.Stopwatch]::GetTimestamp() / $frequency }
    [IO.File]::AppendAllText((Join-Path $evidence 'profile-stops.jsonl'),
        (ConvertTo-Json $record -Compress) + [Environment]::NewLine, $utf8)
}

function Test-InfantryPanelsEmpty($view) {
    $view.runeFreshness -eq '未收到' -and $view.runeStatus -eq '—' -and
        $view.runeArms -eq '—' -and $view.runeAverage -eq '—' -and
        $view.performanceFreshness -eq '未收到' -and $view.performanceChassis -eq '—' -and $view.performanceShooter -eq '—'
}

function Wait-Receiving([int]$Robot, [string]$Health) {
    Wait-View "步兵 $Robot 已接收本机血量 $Health 和只读性能" {
        param($v)
        $v.connectionValue -eq '订阅就绪' -and $v.seatLabel -eq '本地席位 · 步兵（只读）' -and
        $v.fieldTab -eq '场地地图' -and $v.RobotPositionStatus -eq '已收到' -and
        $v.RuneStatusSyncStatus -eq '已收到' -and $v.RobotPerformanceSelectionSyncStatus -eq '已收到' -and
        $v.performanceFreshness -eq '已收到' -and $v.performanceChassis -eq '功率优先' -and
        $v.performanceShooter -eq '冷却优先' -and $v.runeFreshness -eq '已收到' -and
        $v.runeArms -eq '4 个' -and $v.runeAverage -eq '原值 7.25 · 待核对' -and
        $v.RobotPathPlanInfoStatus -eq '未收到' -and $v.MapClickInfoStatus -eq '未收到' -and
        $v.RadarInfoToClientStatus -eq '未收到' -and
        $v.identityValue -match "\b$Robot\b" -and $v.healthValue -eq $Health
    }
}

function Test-FieldView([string]$Heading, [string]$Surface) {
    Invoke-Control 'fieldTab'
    Wait-View "切换后场地页 · $Surface" {
        param($v)
        $v.fieldHeading -eq $Heading -and $v.fieldSurface -eq $Surface -and $v.fieldConnection -eq '订阅就绪'
    }
    Invoke-Control 'overviewTab'
}

function Test-ProfileWindow($client) {
    Wait-Receiving 4 '321'
    $start = Start-ProfileStop '4-1'
    Invoke-Control 'disconnectAndReselect'

    # 新窗口可以复用旧标题。先等本进程显示选机页，再核对新的接入编号。
    $pickerTitle = 'RM27 Client · 选机'
    $timer = [Diagnostics.Stopwatch]::StartNew()
    do {
        $picker = [RM27.ProductWindows]::Find($client.Id, $pickerTitle)
        if ($picker -ne [IntPtr]::Zero) { break }
        Start-Sleep -Milliseconds 80
    } while (!$client.HasExited -and $timer.ElapsedMilliseconds -lt 10000)
    if ($picker -eq [IntPtr]::Zero) { throw '断开后未返回选机页。' }
    $productHandle = $picker
    Write-ProfileStop 'disconnectAndReselect' $start

    $target = Get-Content -Raw -LiteralPath $ConfigFile -Encoding UTF8 | ConvertFrom-Json
    $target.mqtt.robotId = 103
    $productHandle = Select-ProductConnection $target $pickerTitle $WindowTitle
    Wait-View '重选蓝 103 后拒绝红 4，旧读数已清空' {
        param($v)
        $v.diagnosticLabel -match '配置机器人 103，收到 4' -and $v.identityValue -eq '—' -and
        $v.healthValue -eq '—' -and $v.seatLabel -eq '本地席位 · 步兵（只读）' -and
        $v.RobotPositionStatus -eq '未收到' -and $v.RuneStatusSyncStatus -eq '未收到' -and
        $v.RobotPerformanceSelectionSyncStatus -eq '未收到' -and (Test-InfantryPanelsEmpty $v) -and
        $v.RobotPathPlanInfoStatus -eq '未收到' -and $v.MapClickInfoStatus -eq '未收到' -and
        $v.RadarInfoToClientStatus -eq '未收到'
    }
    Test-FieldView '场地底图' '收到的身份缺失或不匹配，等待本机身份'
    [IO.File]::WriteAllText((Join-Path $evidence 'allow-matching-data.flag'), '103')
    Wait-Receiving 103 '322'
    Test-FieldView '蓝方视角 · ID 103' '蓝方场地底图'
    $script:closing = Start-ProfileStop '103-1'
}

$closed = Invoke-ProductWindow $ConfigFile $WindowTitle $Configuration $evidence ${function:Test-ProfileWindow}
Write-ProfileStop 'closeWindow' $script:closing
[IO.File]::AppendAllText($log, (ConvertTo-Json $closed -Compress) + [Environment]::NewLine, $utf8)
