#requires -Version 5.1
# The Python test sends one action per line. EOF closes this test's own window.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ConfigFile,
    [Parameter(Mandatory)][string]$WindowTitle,
    [ValidateSet('Debug', 'Release')][string]$Configuration = 'Debug',
    [switch]$TraceSimulatedVideo
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'qt_window_helpers.ps1')
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

function Write-WindowSnapshot {
    $view = @{}
    $controls = Get-Controls
    foreach ($id in @('connectionValue', 'seatLabel', 'identityValue', 'runeFreshness', 'runeStatus', 'runeArms', 'runeAverage', 'RuneStatusSyncStatus', 'healthValue', 'dynamicSummary', 'staticSummary', 'unitsSummary',
                       'udpBindingLabel', 'udpCountersLabel', 'udpHeaderLabel', 'udpPacketAgeLabel', 'udpPacketRateLabel',
                       'udpFrameRateLabel', 'udpAssemblyLabel', 'udpLastFrameLabel', 'videoDecodeLabel', 'videoDecodeRateLabel',
                       'videoPresentationRateLabel', 'videoPreviewStatus')) {
        if ($controls.ContainsKey($id)) { $view[$id] = $controls[$id].Current.Name }
    }
    foreach ($id in $controls.Keys) {
        if ($id -like 'module_*' -or $id -like 'selfcheck_*' -or
            $id -in @('moduleStatus', 'moduleSummary', 'diagnosticLabel', 'selfCheckSummary',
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
    [Console]::WriteLine('{"ready":true}')
    while ($null -ne ($action = [Console]::ReadLine())) {
        switch ($action) {
            'snapshot' {
                $reading = [Diagnostics.Stopwatch]::StartNew()
                while ($true) {
                    try {
                        Write-WindowSnapshot
                        break
                    } catch [System.Windows.Automation.ElementNotAvailableException], [Runtime.InteropServices.COMException] {
                        # Qt may replace a delegate while UI Automation enumerates it or reads its Name.
                        # Retry only this read, within the caller's 12-second observation window.
                        if ($client.HasExited -or $reading.Elapsed.TotalSeconds -ge 12) { throw }
                        Start-Sleep -Milliseconds 50
                    }
                }
            }
            { $_ -in @('capturePreview', 'captureDiagnostics', 'captureDecodeRate') } {
                if (-not (Get-Command Save-PreviewCapture -ErrorAction SilentlyContinue)) {
                    . (Join-Path $PSScriptRoot 'capture_qt_preview.ps1')
                }
                if ($action -ne 'capturePreview') {
                    $captureName = if ($action -eq 'captureDecodeRate') { 'decode-rate.png' } else { 'udp-silence.png' }
                    $capture = Save-PreviewCapture $client.MainWindowHandle (Join-Path $directory $captureName) -WholeWindow
                } else {
                    $capture = Save-PreviewCapture $client.MainWindowHandle (Join-Path $directory 'capture.png')
                }
                [Console]::WriteLine((ConvertTo-Json $capture -Depth 4 -Compress))
            }
            { $_ -in @('overviewTab', 'diagnosticsTab', 'stopButton', 'startButton', 'saveReceiverButton', 'saveDiagnosticSnapshotButton') } {
                Invoke-Control $action
                [Console]::WriteLine('{"invoked":true}')
            }
            default { throw "Unknown test action: $action" }
        }
    }
} -TraceSimulatedVideo:$TraceSimulatedVideo
[Console]::WriteLine((ConvertTo-Json $closed -Compress))
