#requires -Version 5.1
# AT-055/060/066. Use an isolated non-input desktop with a prebuilt client.
[CmdletBinding()]
param(
    [ValidateSet('Debug', 'Release')][string]$Configuration = 'Debug',
    [string]$LogDirectory
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
. (Join-Path $PSScriptRoot 'qt_window_helpers.ps1')
. (Join-Path $PSScriptRoot 'capture_qt_preview.ps1')

if (-not $LogDirectory) { $LogDirectory = Join-Path (Split-Path -Parent $PSScriptRoot) 'logs' }
$token = [Guid]::NewGuid().ToString('N')
$directory = (New-Item -ItemType Directory -Path (Join-Path $LogDirectory "check-preview-capture-$token")).FullName
$title = "RM27 capture $token"
$config = Join-Path $directory 'preview.json'
@{ mode = 'preview'; window = @{ title = $title } } | ConvertTo-Json | Set-Content -LiteralPath $config -Encoding Ascii
$trace = Join-Path $directory 'capture-queries.jsonl'
$summary = @{ configuration = $Configuration }
Write-Host "AT-055/060/066 evidence: $directory"

function Assert-RejectedCapture([IntPtr]$Handle, [string]$Name, [string]$Reason) {
    $file = Join-Path $directory ($Name + '.png')
    $count = @(Get-Content -LiteralPath $trace).Count
    try {
        [void](Save-PreviewCapture $Handle $file -WholeWindow -Surface $Name)
        throw "Unexpected capture of $Name"
    } catch {
        if ($_.Exception.Message -notmatch $Reason) { throw }
    }
    $rows = @(Get-Content -LiteralPath $trace -Encoding UTF8 | ConvertFrom-Json)
    $row = $rows[-1]
    if ((Test-Path -LiteralPath $file) -or $rows.Count -ne $count + 1 -or
        $row.productPid -ne $client.Id -or $row.hwnd -ne $Handle.ToInt64() -or $row.surface -cne $Name -or
        $row.outcome -eq 'saved') { throw "Unexpected rejection evidence for $Name" }
    return $row
}

$summary.outer = Invoke-ProductWindow $config $title $Configuration (Join-Path $directory 'outer') {
    param($client)
    $first = Get-ProductWindowHandle
    $image = Save-PreviewCapture $first (Join-Path $directory 'outer.png') -WholeWindow -Surface 'overviewTab'
    if ($image.viewport.Count -ne 4 -or $image.width -lt 640) { throw 'Missing tab or invalid window size' }

    $summary.inner = Invoke-ProductWindow $config $title $Configuration (Join-Path $directory 'inner') {
        param($client)
        $second = Get-ProductWindowHandle
        $other = Assert-RejectedCapture $first 'wrongWindow' 'not the launched window'
        if ($other.attempts[-1].state -ne 'window-error') { throw 'Accepted the other same-title window' }
        $missing = Assert-RejectedCapture $second 'nonexistentSurface' 'not fully visible within 2000 ms'
        if ($missing.outcome -ne 'timeout' -or $missing.attempts.state -notcontains 'missing') {
            throw 'Missing control did not time out with evidence'
        }
        # Minimize only our inner test window on the isolated desktop.
        [void][RM27.PreviewCapture]::ShowWindowAsync($second, 7) # SW_SHOWMINNOACTIVE
        $wait = [Diagnostics.Stopwatch]::StartNew()
        while (-not [RM27.PreviewCapture]::IsIconic($second)) {
            if ($wait.ElapsedMilliseconds -ge 2000) { throw 'Test window was not minimized' }
            Start-Sleep -Milliseconds 40
        }
        $full = Save-PreviewCapture $second (Join-Path $directory 'inner.png') -WholeWindow
        $record = Get-Content -LiteralPath $trace -Tail 1 -Encoding UTF8 | ConvertFrom-Json
        if ($record.attempts[0].state -ne 'minimized' -or $record.attempts[-1].state -ne 'visible' -or
            $record.productPid -ne $client.Id -or $full.width -lt 640 -or $full.height -lt 480) {
            throw 'Captured minimized dimensions or lost process identity'
        }
    }

    # Inject only the element lookup. Use the production window, budget,
    # region check and image capture for both retries and rejections.
    & {
        $tab = (Get-Controls)['overviewTab']
        if (-not $tab) { throw 'No tab for the recovery check' }
        $steps = [Collections.Queue]::new()
        foreach ($item in 'missing', 'vanished', 'com', 'hidden', 'empty', 'outside', 'actual', 'foreign', 'late') {
            $steps.Enqueue($item)
        }
        function Find-CaptureSurface {
            $owner = $client.Id
            $frame = Get-CaptureFrame $first
            $bounds = $frame
            $hidden = $false
            switch ($steps.Dequeue()) {
                'missing' { return }
                'vanished' { throw [System.Windows.Automation.ElementNotAvailableException]::new() }
                'com' { throw [Runtime.InteropServices.COMException]::new() }
                'hidden' { $hidden = $true }
                'empty' { $bounds = [Drawing.Rectangle]::Empty }
                'outside' { $bounds.Offset(1, 0) }
                'actual' { return $tab }
                'foreign' { $owner++ }
                'late' { Start-Sleep -Milliseconds 2050; return $tab }
            }
            return @{ Current = @{ ProcessId = $owner; IsOffscreen = $hidden; BoundingRectangle = $bounds } }
        }

        $restored = Save-PreviewCapture $first (Join-Path $directory 'restored.png') -WholeWindow -Surface 'overviewTab'
        $retry = Get-Content -LiteralPath $trace -Tail 1 -Encoding UTF8 | ConvertFrom-Json
        if ($retry.outcome -ne 'saved' -or $retry.productPid -ne $client.Id -or
            $retry.attempts.state -join ',' -cne 'missing,query-error,query-error,offscreen,empty,outside,visible' -or
            $retry.attempts[1].error -ne 'ElementNotAvailableException' -or $retry.attempts[2].error -ne 'COMException' -or
            $retry.attempts[-1].endMs -ge 2000 -or $restored.viewport.Count -ne 4) { throw 'Incorrect retry history' }
        $wrong = Assert-RejectedCapture $first 'wrongPid' 'another process'
        if ($wrong.attempts.Count -ne 1 -or $wrong.attempts[0].state -ne 'wrong-process') {
            throw 'Unexpected retry of another process'
        }
        $late = Assert-RejectedCapture $first 'lateResult' 'not fully visible within 2000 ms'
        if ($late.outcome -ne 'timeout' -or $late.attempts[-1].endMs -lt 2000 -or
            $late.attempts[-1].state -ne 'visible' -or $steps.Count) { throw 'Accepted a late result' }
    }
}
if ($summary.outer.productPid -eq $summary.inner.productPid -or
    (Get-Content -LiteralPath $trace -Raw -Encoding UTF8).Contains($title)) { throw 'Wrong ownership or title leak' }
$summary.passed = $true
$summary | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $directory 'summary.json') -Encoding UTF8
$summary | ConvertTo-Json -Depth 4 -Compress
