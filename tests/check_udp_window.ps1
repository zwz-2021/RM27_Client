#requires -Version 5.1
# The Python test sends one action per line. EOF closes this test's own window.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ConfigFile,
    [Parameter(Mandatory)][string]$WindowTitle,
    [ValidateSet('Debug', 'Release')][string]$Configuration = 'Debug',
    [switch]$TraceSimulatedTimeline,
    [switch]$TraceSimulatedReplay,
    [switch]$TraceSimulatedVideo
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'qt_window_helpers.ps1')
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

function Write-CachedSnapshot([string]$Action) {
    # Fetch IDs and names in one traversal. Qt can replace topic delegates
    # before a separate read of the ID or name reaches them.
    $request = New-Object System.Windows.Automation.CacheRequest
    $request.Add([System.Windows.Automation.AutomationElement]::AutomationIdProperty)
    $request.Add([System.Windows.Automation.AutomationElement]::NameProperty)
    $view = @{}
    $window = Get-ProductWindow
    $request.Push()
    try {
        $entries = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants,
                                   [System.Windows.Automation.Condition]::TrueCondition)
    } finally {
        $request.Pop()
    }
    foreach ($element in $entries) {
        $id = $element.Cached.AutomationId
        if ($id) {
            $key = $id.Split('.')[-1]
            if ($Action -eq 'techCoreSnapshot') {
                if ($key -like 'techCore*' -or
                    $key -in @('connectionValue', 'identityValue', 'seatLabel', 'gameSummary', 'diagnosticLabel',
                               'actionFeedbackLabel', 'heavyControlLabel', 'EventStatus', 'TechCoreMotionStateSyncStatus')) {
                    $view[$key] = $element.Cached.Name
                }
                continue
            }
            if ($Action -eq 'dartSnapshot') {
                if ($key -in @('connectionValue', 'identityValue', 'gameSummary', 'diagnosticLabel',
                               'EventStatus', 'sentryFreshness', 'sentryPosture',
                               'SentryStatusSyncStatus', 'SentryCtrlResultStatus',
                               'dartFreshness', 'dartTarget', 'dartGate', 'dartGenerated', 'dartRemaining',
                               'DartSelectTargetStatusSyncStatus')) {
                    $view[$key] = $element.Cached.Name
                }
                continue
            }
            if ($Action -eq 'sentryResultSnapshot') {
                if ($key -like 'sentryResult*' -or
                    $key -in @('connectionValue', 'identityValue', 'gameSummary', 'diagnosticLabel',
                               'sentryFreshness', 'sentryPosture', 'SentryCtrlResultStatus', 'SentryStatusSyncStatus')) {
                    $view[$key] = $element.Cached.Name
                }
                continue
            }
            if ($Action -eq 'sentrySnapshot') {
                if ($key -in @('connectionValue', 'identityValue', 'gameSummary', 'diagnosticLabel',
                               'sentryFreshness', 'sentryPosture', 'sentryWeakened', 'sentryPowered',
                               'SentryStatusSyncStatus')) {
                    $view[$key] = $element.Cached.Name
                }
                continue
            }
            if ($Action -eq 'performanceSnapshot') {
                if ($key -in @('connectionValue', 'identityValue', 'gameSummary', 'staticSummary', 'healthValue',
                               'performanceFreshness', 'performanceChassis', 'performanceShooter',
                               'RobotPerformanceSelectionSyncStatus', 'runeFreshness')) {
                    $view[$key] = $element.Cached.Name
                }
                continue
            }
            if ($key -like 'rune*' -or $key -in @('connectionValue', 'identityValue', 'gameValue', 'gameSummary', 'eventHistorySummary')) {
                $view[$key] = $element.Cached.Name
            }
        }
    }
    [Console]::WriteLine((ConvertTo-Json $view -Depth 4 -Compress))
}

function Write-WindowSnapshot {
    $view = @{}
    $controls = Get-Controls
    foreach ($id in @('connectionValue', 'seatLabel', 'sourceDescription', 'heavyControlLabel', 'actionFeedbackLabel', 'identityValue', 'runeFreshness', 'runeStatus', 'runeArms', 'runeAverage', 'RuneStatusSyncStatus', 'RobotPerformanceSelectionSyncStatus',
                       'SentryStatusSyncStatus', 'SentryCtrlResultStatus', 'DartSelectTargetStatusSyncStatus',
                       'TechCoreMotionStateSyncStatus',
                       'dartFreshness', 'dartTarget', 'dartGate', 'dartGenerated', 'dartRemaining',
                       'sentryFreshness', 'sentryPosture', 'sentryWeakened', 'sentryPowered',
                       'performanceFreshness', 'performanceChassis', 'performanceShooter', 'healthValue', 'dynamicSummary', 'staticSummary', 'unitsSummary', 'gameSummary',
                       'udpBindingLabel', 'udpCountersLabel', 'udpHeaderLabel', 'udpPacketAgeLabel', 'udpPacketRateLabel',
                       'udpFrameRateLabel', 'udpAssemblyLabel', 'udpLastFrameLabel', 'videoDecodeLabel', 'videoDecodeRateLabel',
                       'videoPresentationRateLabel', 'videoPreviewStatus')) {
        if ($controls.ContainsKey($id)) { $view[$id] = $controls[$id].Current.Name }
    }
    foreach ($id in @('receiverRobotBox', 'saveReceiverButton')) {
        if ($controls.ContainsKey($id)) {
            $view[$id] = $controls[$id].Current.IsEnabled
        }
    }
    foreach ($id in $controls.Keys) {
        if ($id -like 'module_*' -or $id -like 'selfcheck_*' -or
            $id -in @('moduleStatus', 'moduleSummary', 'diagnosticLabel', 'recentDiagnostic', 'selfCheckSummary',
                      'injuryStatus', 'injurySummary', 'respawnStatus', 'respawnSummary', 'respawnLife',
                      'mechanismStatus', 'mechanismSummary', 'outpostEventStatus', 'outpostEventSummary',
                      'destroyedOutpostEventStatus', 'destroyedOutpostEventSummary',
                      'stoppedOutpostEventStatus', 'stoppedOutpostEventSummary',
                      'baseArmorEventStatus', 'baseArmorEventSummary',
                      'eliminationEventStatus', 'eliminationEventSummary',
                      'assemblyResultEventStatus', 'assemblyResultEventSummary',
                      'heavyBufferEventStatus', 'heavyBufferEventSummary',
                      'moduleInstalledEventStatus', 'moduleInstalledEventSummary',
                      'eventHistorySummary',
                      'baseEventStatus', 'baseEventSummary', 'runeEventStatus', 'runeEventSummary',
                      'runeResultEventStatus', 'runeResultEventSummary')) {
            $view[$id] = $controls[$id].Current.Name
        }
    }
    if ($controls.ContainsKey('snapshotSaveFeedback')) {
        $feedback = $controls['snapshotSaveFeedback']
        $pattern = $null
        if ($feedback.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$pattern)) {
            $view['snapshotSaveFeedback'] = $pattern.Current.Value
        } elseif ($feedback.TryGetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern, [ref]$pattern)) {
            $view['snapshotSaveFeedback'] = $pattern.DocumentRange.GetText(-1)
        } else {
            $view['snapshotSaveFeedback'] = $feedback.Current.Name
        }
    }
    if ($controls.ContainsKey('saveDiagnosticSnapshotButton')) {
        $view['snapshotSaveEnabled'] = $controls['saveDiagnosticSnapshotButton'].Current.IsEnabled
    }
    [Console]::WriteLine((ConvertTo-Json $view -Compress))
}

$directory = Split-Path -Parent $ConfigFile
$closed = Invoke-ProductWindow $ConfigFile $WindowTitle $Configuration $directory {
    param($client)
    $gameLabels = @{}
    $gameQueries = 0
    $gameLookups = 0
    [Console]::WriteLine('{"ready":true}')
    while ($null -ne ($action = [Console]::ReadLine())) {
        switch ($action) {
            'gameSnapshot' {
                $fields = @('connectionValue', 'seatLabel', 'identityValue', 'gameValue', 'gameSummary')
                $view = Get-ProductLabels $gameLabels $fields
                $gameQueries++
                $gameLookups += $view.labelQuery.lookups
                $view.labelQuery.totalQueries = $gameQueries
                $view.labelQuery.totalLookups = $gameLookups
                [Console]::WriteLine((ConvertTo-Json $view -Depth 3 -Compress))
            }
            'processSample' {
                # No UI Automation read here. Use only the launcher's verified child.
                $target = Get-ProductWindowHandle
                $client.Refresh()
                $sample = @{
                    productPid = $client.Id
                    hwnd = $target.ToInt64()
                    startedUtc = $client.StartTime.ToUniversalTime().ToString('o')
                    executable = $client.MainModule.FileName
                    privateBytes = $client.PrivateMemorySize64
                    workingSetBytes = $client.WorkingSet64
                    peakWorkingSetBytes = $client.PeakWorkingSet64
                    handles = $client.HandleCount
                    threads = $client.Threads.Count
                }
                [Console]::WriteLine((ConvertTo-Json $sample -Compress))
            }
            'actionShortcut' {
                Invoke-ActionShortcut $directory
                [Console]::WriteLine('{"invoked":true}')
            }
            { $_ -in @('snapshot', 'runeSnapshot', 'performanceSnapshot', 'sentrySnapshot', 'techCoreSnapshot', 'dartSnapshot', 'sentryResultSnapshot') } {
                $reading = [Diagnostics.Stopwatch]::StartNew()
                while ($true) {
                    try {
                        if ($action -eq 'snapshot') { Write-WindowSnapshot }
                        else { Write-CachedSnapshot $action }
                        break
                    } catch [System.Windows.Automation.ElementNotAvailableException], [Runtime.InteropServices.COMException] {
                        # Qt may replace a delegate while UI Automation enumerates it or reads its Name.
                        # Retry only this read, within the caller's 12-second observation window.
                        if ($client.HasExited -or $reading.Elapsed.TotalSeconds -ge 12) { throw }
                        Start-Sleep -Milliseconds 50
                    }
                }
            }
            { $_ -in @('capturePreview', 'captureDiagnostics', 'captureDecodeRate', 'captureRune', 'capturePerformance', 'captureRespawn', 'captureDynamic', 'captureHeavy', 'captureDart', 'captureCommander') } {
                if (-not (Get-Command Save-PreviewCapture -ErrorAction SilentlyContinue)) {
                    . (Join-Path $PSScriptRoot 'capture_qt_preview.ps1')
                }
                if ($action -eq 'captureDart') {
                    $capture = Save-PreviewCapture (Get-ProductWindowHandle) (Join-Path $directory 'dart.png') -WholeWindow -Surface 'dartTarget'
                } elseif ($action -eq 'captureCommander') {
                    $capture = Save-PreviewCapture (Get-ProductWindowHandle) (Join-Path $directory 'commander.png') -WholeWindow -Surface 'seatLabel'
                } elseif ($action -eq 'captureHeavy') {
                    $capture = Save-PreviewCapture (Get-ProductWindowHandle) (Join-Path $directory 'heavy.png') -WholeWindow -Surface 'seatLabel'
                } elseif ($action -eq 'captureDynamic') {
                    $capture = Save-PreviewCapture (Get-ProductWindowHandle) (Join-Path $directory 'dynamic.png') -WholeWindow -Surface 'dynamicSummary'
                } elseif ($action -eq 'capturePerformance') {
                    . (Join-Path $PSScriptRoot 'capture_readout_panel.ps1')
                    $fields = @('performanceFreshness', 'performanceChassis', 'performanceShooter')
                    $capture = Save-ReadoutPanelCapture (Join-Path $directory 'performance.png') 'performancePanel' $fields
                } elseif ($action -eq 'captureRespawn') {
                    . (Join-Path $PSScriptRoot 'capture_readout_panel.ps1')
                    $fields = @('respawnStatus', 'respawnSummary', 'respawnLife')
                    $capture = Save-ReadoutPanelCapture (Join-Path $directory 'respawn.png') 'respawnPanel' $fields
                } elseif ($action -eq 'captureRune') {
                    . (Join-Path $PSScriptRoot 'capture_readout_panel.ps1')
                    $fields = @('runeFreshness', 'runeStatus', 'runeArms', 'runeAverage')
                    $capture = Save-ReadoutPanelCapture (Join-Path $directory 'rune.png') 'runePanel' $fields -IncludeClock
                } elseif ($action -ne 'capturePreview') {
                    $captureName = if ($action -eq 'captureDecodeRate') { 'decode-rate.png' } else { 'udp-silence.png' }
                    $capture = Save-PreviewCapture (Get-ProductWindowHandle) (Join-Path $directory $captureName) -WholeWindow
                } else {
                    $capture = Save-PreviewCapture (Get-ProductWindowHandle) (Join-Path $directory 'capture.png')
                }
                [Console]::WriteLine((ConvertTo-Json $capture -Depth 4 -Compress))
            }
            { $_ -in @('overviewTab', 'diagnosticsTab', 'stopButton', 'startButton', 'saveReceiverButton', 'competitionActionButton', 'saveDiagnosticSnapshotButton') } {
                Invoke-Control $action
                [Console]::WriteLine('{"invoked":true}')
            }
            default { throw "Unknown test action: $action" }
        }
    }
} -TraceSimulatedVideo:$TraceSimulatedVideo -TraceSimulatedReplay:$TraceSimulatedReplay -TraceSimulatedTimeline:$TraceSimulatedTimeline
[Console]::WriteLine((ConvertTo-Json $closed -Compress))
