#requires -Version 5.1
# Called by the normal window driver with capture_qt_preview.ps1 loaded.
# The footer clips the workbench above the bottom of the HWND. Qt can report
# IsOffscreen=false even when a label is completely behind that footer.
function Show-ReadoutPanel($Controls, [string]$PanelId) {
    $page = $Controls['overviewPage']
    $panel = $Controls[$PanelId]
    if (-not $page -or -not $panel -or $page.Current.IsOffscreen) {
        throw "$PanelId requires a visible workbench"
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
    throw "$PanelId not fully visible: panel=$area, workbench=$view"
}

function Get-ReadoutFrame($Controls, [string]$PanelId, [string[]]$Fields, [switch]$IncludeClock) {
    $outer = New-Object 'RM27.PreviewCapture+Rect'
    if (-not [RM27.PreviewCapture]::GetWindowRect((Get-ProductWindowHandle), [ref]$outer)) {
        throw 'Cannot measure the test window'
    }
    $bounds = [ordered]@{}
    $text = [ordered]@{}
    foreach ($key in @('overviewPage', $PanelId) + $Fields) {
        $item = $Controls[$key]
        if (-not $item -or $item.Current.IsOffscreen) { throw "Missing or hidden $key" }
        $area = $item.Current.BoundingRectangle
        if ($area.IsEmpty -or $area.Width -le 0 -or $area.Height -le 0) { throw "Empty $key" }
        $bounds[$key] = @([int]($area.X - $outer.Left), [int]($area.Y - $outer.Top), [int]$area.Width, [int]$area.Height)
        if ($key -in $Fields) { $text[$key] = $item.Current.Name }
    }
    # Identity and round can change while the labels still show dashes.
    $game = $Controls['gameSummary'].Current.Name
    $frame = [ordered]@{
        bounds = $bounds
        text = $text
        identity = $Controls['identityValue'].Current.Name
        round = ($game -split '\s{2,}', 2)[0]
    }
    # Only fixed-time scenarios can require the same clock across a screenshot.
    if ($IncludeClock) { $frame.gameSummary = $game }
    return $frame
}

function Save-ReadoutPanelCapture([string]$Destination, [string]$PanelId, [string[]]$Fields, [switch]$IncludeClock) {
    $previous = [RM27.PreviewCapture]::SetThreadDpiAwarenessContext([IntPtr](-4))
    if (-not $previous.ToInt64()) { throw 'Cannot measure the workbench in physical pixels' }
    try {
        $controls = Get-Controls
        $moves = Show-ReadoutPanel $controls $PanelId
        $frame = Get-ReadoutFrame $controls $PanelId $Fields -IncludeClock:$IncludeClock
        # Keep the original viewport field for the rightmost readout.
        $image = Save-PreviewCapture (Get-ProductWindowHandle) $Destination -WholeWindow -Surface ($Fields[-1])
        $after = Get-ReadoutFrame $controls $PanelId $Fields -IncludeClock:$IncludeClock
        if ((ConvertTo-Json $frame -Depth 4 -Compress) -cne (ConvertTo-Json $after -Depth 4 -Compress)) {
            throw "$PanelId layout or text changed during capture"
        }

        # A clipped top stroke at the footer can still leave a few dark
        # pixels. Even the single dash has ink in the middle half of the row.
        $bitmap = [Drawing.Bitmap]::new($Destination)
        try {
            foreach ($key in $frame.text.Keys) {
                $x, $y, $w, $h = $frame.bounds[$key]
                $ink = $paper = $false
                $inset = [Math]::Floor($h / 4)
                for ($j = $y + $inset; $j -lt $y + $h - $inset -and -not ($ink -and $paper); $j++) {
                    for ($i = $x; $i -lt $x + $w -and -not ($ink -and $paper); $i++) {
                        $light = $bitmap.GetPixel($i, $j).GetBrightness()
                        if ($light -lt 0.6) { $ink = $true }
                        if ($light -gt 0.9) { $paper = $true }
                    }
                }
                if (-not ($ink -and $paper)) { throw "No visible text for $key in the captured window" }
            }
        } finally { $bitmap.Dispose() }
        foreach ($key in $frame.Keys) { $image[$key] = $frame[$key] }
        $image.scrollMoves = $moves
        return $image
    } finally {
        [void][RM27.PreviewCapture]::SetThreadDpiAwarenessContext($previous)
    }
}
