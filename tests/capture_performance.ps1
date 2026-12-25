#requires -Version 5.1
# Called by the normal window driver with capture_qt_preview.ps1 loaded.
# The footer clips the workbench above the bottom of the HWND. Qt can report
# IsOffscreen=false even when a label is completely behind that footer.
function Show-PerformancePanel($Controls) {
    $page = $Controls['overviewPage']
    $panel = $Controls['performancePanel']
    if (-not $page -or -not $panel -or $page.Current.IsOffscreen) {
        throw 'The performance panel requires a visible workbench'
    }

    $range = $null
    for ($attempt = 0; $attempt -le 8; $attempt++) {
        $view = $page.Current.BoundingRectangle
        $area = $panel.Current.BoundingRectangle
        if ($view.IsEmpty -or $area.IsEmpty -or $area.Height -gt $view.Height -or
            $area.Left -lt $view.Left -or $area.Right -gt $view.Right) { break }
        if ($view.Contains($area)) { return $attempt }
        if ($attempt -eq 8) { break }
        if (-not $range) {
            # Only move the vertical scrollbar belonging to this client's overview.
            $condition = [System.Windows.Automation.PropertyCondition]::new(
                [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
                [System.Windows.Automation.ControlType]::ScrollBar)
            $bars = @($page.FindAll([System.Windows.Automation.TreeScope]::Children, $condition) |
                Where-Object { $_.Current.BoundingRectangle.Height -gt $_.Current.BoundingRectangle.Width })
            if ($bars.Count -ne 1) { throw "Expected one vertical workbench scrollbar, got $($bars.Count)" }
            $range = $bars[0].GetCurrentPattern([System.Windows.Automation.RangeValuePattern]::Pattern)
            $low, $high = $range.Current.Minimum, $range.Current.Maximum
        }
        # Content height varies with the seat, diagnostics and scale. Search
        # the actual scroll range, measuring the panel after each move.
        if ($area.Top -lt $view.Top) { $high = $range.Current.Value }
        else { $low = $range.Current.Value }
        $range.SetValue(($low + $high) / 2)
        Start-Sleep -Milliseconds 50
    }
    throw "Performance panel not fully visible: panel=$area, workbench=$view"
}

function Get-PerformanceFrame($Controls) {
    $outer = New-Object 'RM27.PreviewCapture+Rect'
    if (-not [RM27.PreviewCapture]::GetWindowRect((Get-ProductWindowHandle), [ref]$outer)) {
        throw 'Cannot measure the test window'
    }
    $bounds = [ordered]@{}
    $text = [ordered]@{}
    foreach ($key in @('overviewPage', 'performancePanel', 'performanceFreshness', 'performanceChassis', 'performanceShooter')) {
        $item = $Controls[$key]
        if (-not $item -or $item.Current.IsOffscreen) { throw "Missing or hidden $key" }
        $area = $item.Current.BoundingRectangle
        if ($area.IsEmpty -or $area.Width -le 0 -or $area.Height -le 0) { throw "Empty $key" }
        $bounds[$key] = @([int]($area.X - $outer.Left), [int]($area.Y - $outer.Top), [int]$area.Width, [int]$area.Height)
        if ($key -notin @('overviewPage', 'performancePanel')) { $text[$key] = $item.Current.Name }
    }
    # Identity and round can change while the three labels still show dashes.
    # Ignore the running clock and score after the round indicator.
    return [ordered]@{
        bounds = $bounds
        text = $text
        identity = $Controls['identityValue'].Current.Name
        round = ($Controls['gameSummary'].Current.Name -split '\s{2,}', 2)[0]
    }
}

function Save-PerformanceCapture([string]$Destination) {
    $previous = [RM27.PreviewCapture]::SetThreadDpiAwarenessContext([IntPtr](-4))
    if (-not $previous.ToInt64()) { throw 'Cannot measure the workbench in physical pixels' }
    try {
        $controls = Get-Controls
        $moves = Show-PerformancePanel $controls
        $frame = Get-PerformanceFrame $controls
        $image = Save-PreviewCapture (Get-ProductWindowHandle) $Destination -WholeWindow -Surface 'performanceShooter'
        $after = Get-PerformanceFrame $controls
        if ((ConvertTo-Json $frame -Depth 4 -Compress) -cne (ConvertTo-Json $after -Depth 4 -Compress)) {
            throw 'Performance layout or text changed during capture'
        }

        # A valid rectangle alone cannot distinguish a painted value from a
        # blank capture. Even the single dash has dark ink on a light card.
        $bitmap = [Drawing.Bitmap]::new($Destination)
        try {
            foreach ($key in $frame.text.Keys) {
                $x, $y, $w, $h = $frame.bounds[$key]
                $ink = $paper = $false
                for ($j = $y; $j -lt $y + $h -and -not ($ink -and $paper); $j++) {
                    for ($i = $x; $i -lt $x + $w -and -not ($ink -and $paper); $i++) {
                        $light = $bitmap.GetPixel($i, $j).GetBrightness()
                        if ($light -lt 0.6) { $ink = $true }
                        if ($light -gt 0.9) { $paper = $true }
                    }
                }
                if (-not ($ink -and $paper)) { throw "No visible text for $key in the captured window" }
            }
        } finally { $bitmap.Dispose() }
        $image.bounds = $frame.bounds
        $image.text = $frame.text
        $image.identity = $frame.identity
        $image.round = $frame.round
        $image.scrollMoves = $moves
        return $image
    } finally {
        [void][RM27.PreviewCapture]::SetThreadDpiAwarenessContext($previous)
    }
}
