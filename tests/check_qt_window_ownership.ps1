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
    $child = Get-CimInstance Win32_Process -Filter "ProcessId=$($client.Id)" -OperationTimeoutSec 5
    if ($child.Name -ne 'RM27_Client.exe' -or $child.ParentProcessId -le 0) {
        throw "Cannot identify preview PID $($client.Id)"
    }
    return @{ productPid = $client.Id; launcherPid = $child.ParentProcessId }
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

$outerLog = Join-Path $evidence 'outer'
$innerLog = Join-Path $evidence 'inner'
$report.outerClosed = Invoke-ProductWindow $preview $testTitle $Configuration $outerLog {
    param($client)
    $report.outer = Get-PreviewIdentity
    $outerHandle = Get-ProductWindowHandle
    $outerProcess = $client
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
        Invoke-Control 'stopButton'
        Assert-PreviewState $false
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
