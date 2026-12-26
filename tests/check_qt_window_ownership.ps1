#requires -Version 5.1
# AT-001/003/066. Run on an isolated desktop with a prebuilt client.
[CmdletBinding()]
param(
    [ValidateSet('Debug', 'Release')][string]$Configuration = 'Debug',
    [string]$LogDirectory
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
. (Join-Path $PSScriptRoot 'qt_window_helpers.ps1')

# Windows PowerShell 5.1 can bind defaults before $PSScriptRoot is available.
if (-not $PSBoundParameters.ContainsKey('LogDirectory')) {
    $LogDirectory = Join-Path (Split-Path -Parent $PSScriptRoot) 'logs'
}
$token = [Guid]::NewGuid().ToString('N')
$evidence = (New-Item -ItemType Directory -Path (Join-Path $LogDirectory "check-qt-window-ownership-$token")).FullName
$testTitle = "RM27 preview $token"
$preview = Join-Path $evidence 'preview.json'
$different = Join-Path $evidence 'different.json'
$settings = @{ mode = 'preview'; window = @{ title = $testTitle } }
$settings | ConvertTo-Json | Set-Content -LiteralPath $preview -Encoding Ascii
$settings.window.title += ' different'
$settings | ConvertTo-Json | Set-Content -LiteralPath $different -Encoding Ascii
$report = @{ configuration = $Configuration }
Write-Host "AT-001/003/066 evidence: $evidence"

function Assert-PreviewState([bool]$Running) {
    $wait = [Diagnostics.Stopwatch]::StartNew()
    do {
        $buttons = Get-Controls
        $start = $buttons['startButton']
        $stop = $buttons['stopButton']
        if ($start -and $stop -and $start.Current.ProcessId -eq $client.Id -and
            $stop.Current.ProcessId -eq $client.Id -and $start.Current.IsEnabled -ne $Running -and
            $stop.Current.IsEnabled -eq $Running) { return }
        Start-Sleep -Milliseconds 100
    } while ($wait.Elapsed.TotalSeconds -lt 5)
    throw "Preview PID $($client.Id) did not reach running=$Running"
}

function Get-PreviewIdentity {
    Assert-PreviewState $true
    # Query this WMI instance directly. A filtered enumeration can exhaust
    # the query quota while the named process is still available.
    $child = [System.Management.ManagementObject]::new("Win32_Process.Handle='$($client.Id)'")
    try {
        $child.Options.Timeout = [TimeSpan]::FromSeconds(5)
        $child.Get()
        if ($child.ProcessId -ne $client.Id -or $child.Name -ne 'RM27_Client.exe' -or $child.ParentProcessId -le 0) {
            throw "Cannot identify preview PID $($client.Id)"
        }
        return @{ productPid = $child.ProcessId; launcherPid = $child.ParentProcessId }
    } finally {
        $child.Dispose()
    }
}

function Assert-PreviewLog($Directory, $ProductId) {
    $logs = @(Get-ChildItem -LiteralPath $Directory -Filter 'client-*.jsonl' -File)
    if ($logs.Count -ne 1 -or $logs[0].BaseName -notlike "*-$ProductId") {
        throw "Expected one client log for PID $ProductId in $Directory"
    }
    $last = Get-Content -LiteralPath $logs[0].FullName -Encoding UTF8 -Tail 1 | ConvertFrom-Json
    if ($last.event -ne 'client.stop' -or (Get-Process -Id $ProductId -ErrorAction SilentlyContinue)) {
        throw "Preview PID $ProductId did not shut down normally"
    }
}

function Assert-PreviewClosed($Directory, $Identity, $Receipt) {
    Assert-PreviewLog $Directory $Identity.productPid
    if ($Receipt.observation -ne 'closed' -or $Receipt.productPid -ne $Identity.productPid -or
        $Identity.launcherPid -ne $Receipt.launcherPid -or $Receipt.readyMs -le 0 -or
        $Receipt.exitMs -lt 0 -or (Get-Process -Id $Identity.launcherPid -ErrorAction SilentlyContinue)) {
        throw "Process identity or close receipt mismatch for $Directory"
    }
}

function Test-RejectedLaunch($Name, $Path) {
    $directory = Join-Path $evidence $Name
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $attempt = @{ exercised = $false }
    try {
        Invoke-ProductWindow $Path $testTitle $Configuration $directory {
            $attempt.exercised = $true
            throw 'Unexpected exercise of an unrelated window'
        }
    } catch {
        $attempt.message = $_.Exception.Message
    }
    $attempt.elapsedMs = $watch.ElapsedMilliseconds
    if ($attempt.exercised -or $attempt.message -notmatch 'No product window' -or
        $attempt.elapsedMs -gt 30000) {
        throw "Unexpected $Name outcome $(ConvertTo-Json $attempt -Compress)"
    }
    foreach ($field in 'launcherPid', 'productPid', 'readyMs', 'exitMs') {
        if ($attempt.message -notmatch "\b$field=(\d+)\b") { throw "Missing $field in $($attempt.message)" }
        $attempt[$field] = [int]$Matches[1]
    }
    if ($attempt.launcherPid -le 0 -or (Get-Process -Id $attempt.launcherPid -ErrorAction SilentlyContinue)) {
        throw "Unexpected launcher after $Name"
    }
    if ($Name -eq 'missing-config') {
        if ($attempt.productPid -ne 0 -or $attempt.message -notmatch 'Launcher returned 1\b') {
            throw "Expected both readiness and launcher errors in $($attempt.message)"
        }
    } else {
        if ($attempt.message -notmatch 'Shutdown: normal exit' -or $attempt.readyMs -lt 15000) {
            throw "Unexpected timeout or cleanup in $($attempt.message)"
        }
        Assert-PreviewLog $directory $attempt.productPid
    }
    $report[$Name] = $attempt
    Assert-PreviewState $true
}

function Read-ControlQuery {
    $file = Join-Path $evidence 'control-queries.jsonl'
    $line = Get-Content -LiteralPath $file -Encoding UTF8 -Tail 1
    if ($line.Contains($testTitle)) { throw 'Window title leaked into the query trace' }
    $record = $line | ConvertFrom-Json
    if ($record.productPid -ne $client.Id -or $record.hwnd -ne $productHandle.ToInt64() -or
        $record.control -cne 'stopButton' -or -not $record.attempts.Count) { throw 'Unexpected query ownership' }
    return $record
}

function Assert-StopRejected($Reason, $Outcome, $State) {
    try {
        Invoke-Control 'stopButton'
        throw 'Unexpected stop'
    } catch {
        if ($_.Exception.Message -notmatch $Reason) { throw }
    }
    $record = Read-ControlQuery
    if ($record.outcome -ne $Outcome -or $record.attempts[-1].state -ne $State) {
        throw "Missing $Outcome/$State evidence for $Reason"
    }
    if ($Outcome -ne 'timeout' -and $record.attempts.Count -ne 1) { throw "Retried $Reason" }
}

function Test-LabelQuery {
    $names = @('connectionValue', 'stopButton')
    $labels = @{}
    $initial = Get-ProductLabels $labels $names
    if (-not $initial.connectionValue -or $initial.labelQuery.lookups -ne 1 -or
        $initial.labelQuery.productPid -ne $client.Id -or $labels.labels.Count -ne 2) {
        throw 'Missing initial labels from inner preview'
    }
    & {
        function Get-Controls { throw 'Unexpected full lookup on repeat read' }
        $again = Get-ProductLabels $labels $names
        if ($again.labelQuery.lookups -ne 0 -or $again.connectionValue -cne $initial.connectionValue) {
            throw 'Repeat label query failed'
        }
    }
    function Assert-LabelRejection($Bad, $Reason) {
        try {
            $null = Get-ProductLabels $Bad $names
            throw 'Unexpected labels accepted'
        } catch {
            if ($_.Exception.Message -notmatch $Reason) { throw }
        }
    }
    $bad = $labels.Clone()
    $bad.hwnd = $outerHandle.ToInt64()
    Assert-LabelRejection $bad 'different product window'
    $bad = $labels.Clone()
    $bad.labels = $labels.labels.Clone()
    $bad.labels.stopButton = $outerButton
    Assert-LabelRejection $bad 'Unexpected control identity'
    $bad.labels.stopButton = $labels.labels.connectionValue
    Assert-LabelRejection $bad 'Unexpected control identity'
    & {
        $WindowTitle += ' wrong'
        Assert-LabelRejection $labels 'no longer matches'
    }
    & {
        $value = (Get-Item Function:Get-ProductLabelValue).ScriptBlock
        $errors = [Collections.Queue]::new()
        $errors.Enqueue('gone')
        $errors.Enqueue('com')
        function Get-ProductLabelValue($Element, $Name) {
            if ($errors.Count) {
                if ($Name -eq 'connectionValue') { return 'discard this partial result' }
                if ($errors.Dequeue() -eq 'gone') {
                    throw [System.Windows.Automation.ElementNotAvailableException]::new()
                }
                [Runtime.InteropServices.Marshal]::ThrowExceptionForHR(-2147467259)
            }
            & $value $Element $Name
        }
        $fresh = Get-ProductLabels $labels $names
        if ($fresh.connectionValue -cne $initial.connectionValue -or $fresh.labelQuery.attempts -ne 3 -or
            $fresh.labelQuery.lookups -ne 2) { throw 'Failed to refresh the whole group after losing a label' }
        $report.labelRecovery = $fresh.labelQuery
    }
    Test-StopQuery
    $stopped = Get-ProductLabels $labels $names
    if (-not $stopped.connectionValue -or $stopped.connectionValue -ceq $initial.connectionValue) {
        throw 'The cached connection label did not refresh after stop'
    }
    $report.labelAfterStop = $stopped.labelQuery
}

function Test-StopQuery {
    & {
        $productHandle = $outerHandle
        Assert-StopRejected 'no longer belongs' 'rejected' 'lookup'
    }
    & {
        $WindowTitle += ' wrong'
        Assert-StopRejected 'no longer matches' 'rejected' 'lookup'
    }
    $button = (Get-Controls)['stopButton']
    & {
        # Recheck the root after acquiring a valid pattern, before dispatch.
        $WindowTitle += ' changed'
        function Find-ProductElement { return $button }
        Assert-StopRejected 'no longer matches' 'rejected' 'window'
    }
    & {
        function Find-ProductElement { return $outerButton }
        Assert-StopRejected 'Unexpected control identity' 'rejected' 'identity'
    }
    & {
        function Find-ProductElement { return @{ Current = @{ ProcessId = $client.Id; AutomationId = 'startButton' } } }
        Assert-StopRejected 'Unexpected control identity' 'rejected' 'identity'
    }
    & {
        function Find-ProductElement { return }
        Assert-StopRejected 'is unavailable' 'rejected' 'missing'
    }
    & {
        function Find-ProductElement { Start-Sleep -Milliseconds 2050; return $button }
        Assert-StopRejected 'Late control query' 'timeout' 'ready'
        if ((Read-ControlQuery).attempts[-1].endMs -lt 2000) { throw 'Missing late result' }
    }
    & {
        $errors = [Collections.Queue]::new()
        $errors.Enqueue('first query failed')
        function Find-ProductElement {
            $why = if ($errors.Count) { $errors.Dequeue() } else { 'still failing' }
            throw [Runtime.InteropServices.COMException]::new($why, -2147467259)
        }
        Assert-StopRejected 'first query failed' 'timeout' 'lookup'
        $result = Read-ControlQuery
        $history = $result.attempts
        if ($history.Count -lt 2 -or $result.queryMs -lt 2000 -or $history[-1].startMs -ge 2000 -or
            $history[0].hresult -ne -2147467259) { throw 'Unexpected query budget or COM error' }
    }
    & {
        # An error returned after dispatch is not permission to send a second click.
        $fake = [pscustomobject]@{ Current = $button.Current; calls = 0 }
        $fake | Add-Member ScriptMethod GetCurrentPattern { return $this }
        $fake | Add-Member ScriptMethod Invoke {
            $this.calls++
            throw [Runtime.InteropServices.COMException]::new('dispatch failed')
        }
        function Find-ProductElement { return $fake }
        Assert-StopRejected 'dispatch failed' 'invoke-error' 'ready'
        if ($fake.calls -ne 1) { throw 'Unexpected dispatch count' }
    }
    Assert-PreviewState $true
    & {
        $lookup = ${function:Find-ProductElement}
        $steps = [Collections.Queue]::new()
        $steps.Enqueue('com')
        $steps.Enqueue('gone')
        function Find-ProductElement($Name, $Timer, $LimitMs) {
            if ($steps.Count) {
                if ($steps.Dequeue() -eq 'com') { [Runtime.InteropServices.Marshal]::ThrowExceptionForHR(-2147467259) }
                throw [System.Windows.Automation.ElementNotAvailableException]::new()
            }
            & $lookup $Name $Timer $LimitMs
        }
        Invoke-Control 'stopButton'
        $done = Read-ControlQuery
        if ($done.outcome -ne 'invoked' -or $done.attempts.Count -ne 3 -or
            $done.attempts[0].hresult -ne -2147467259 -or $done.attempts[1].error -ne 'ElementNotAvailableException' -or
            $done.attempts[-1].state -ne 'ready' -or $done.attempts[-1].endMs -ge 2000) {
            throw 'Missing recovery after transient query errors'
        }
    }
    Assert-PreviewState $false
    Assert-StopRejected 'is unavailable' 'rejected' 'disabled'
}

$outerLog = Join-Path $evidence 'outer'
$innerLog = Join-Path $evidence 'inner'
$report.outerClosed = Invoke-ProductWindow $preview $testTitle $Configuration $outerLog {
    param($client)
    $report.outer = Get-PreviewIdentity
    $outerHandle = Get-ProductWindowHandle
    $outerProcess = $client
    $outerButton = (Get-Controls)['stopButton']
    $report.innerClosed = Invoke-ProductWindow $preview $testTitle $Configuration $innerLog {
        param($client)
        $report.inner = Get-PreviewIdentity
        if ($report.outer.productPid -eq $client.Id -or $report.outer.launcherPid -eq $report.inner.launcherPid) {
            throw 'Second launch selected the first preview'
        }
        # Neither title nor GUI thread focus can distinguish two private previews.
        $inner = [RM27.ProductWindows]::Focus((Get-ProductWindowHandle), $client.Id)
        $outer = [RM27.ProductWindows]::Focus($outerHandle, $outerProcess.Id)
        $report.previews = @{ inner = $inner; outer = $outer }
        if ($inner.target -and $outer.target) { throw 'Two F6 targets' }
        & {
            $rejected = $innerLog
            if (-not $outer.target) {
                $client = $outerProcess
                $productHandle = $outerHandle
                $rejected = $outerLog
            }
            try {
                Invoke-ActionShortcut $rejected
                throw 'F6 accepted on a non-target preview'
            } catch {
                if ($_.Exception.Message -ne 'F6 target is not the focused window') { throw }
            }
            $trace = Get-Content -LiteralPath (Join-Path $rejected 'shortcut.jsonl') -Encoding UTF8 | ConvertFrom-Json
            if ($trace.productPid -ne $client.Id -or $trace.hwnd -ne $productHandle.ToInt64() -or
                $trace.initial.target -or $trace.keyDown -or $trace.keyUp -or $trace.beforeKey) {
                throw 'Unexpected F6 dispatch on non-target preview'
            }
            $report.rejectedPid = $trace.productPid
        }
        Test-LabelQuery
    }
    Assert-PreviewClosed $innerLog $report.inner $report.innerClosed
    # Refreshing Process may select an unrelated input overlay. The driver
    # must still use the original HWND when addressing the outer preview.
    $client.Refresh()
    Assert-PreviewState $true

    # Only the existing outer window has the requested title in both failure cases.
    Test-RejectedLaunch 'wrong-title' $different
    Test-RejectedLaunch 'missing-config' (Join-Path $evidence 'missing.json')
}
Assert-PreviewClosed $outerLog $report.outer $report.outerClosed
$report.passed = $true
$report | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $evidence 'summary.json') -Encoding UTF8
$report | ConvertTo-Json -Depth 4 -Compress
