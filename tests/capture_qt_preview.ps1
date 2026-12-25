#requires -Version 5.1
# Capture the test process's HWND for a preview crop or a diagnostics screenshot.
Add-Type -AssemblyName System.Drawing
Add-Type -Namespace RM27 -Name PreviewCapture -MemberDefinition @'
    [System.Runtime.InteropServices.StructLayout(System.Runtime.InteropServices.LayoutKind.Sequential)]
    public struct Rect { public int Left, Top, Right, Bottom; }
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    public static extern bool GetWindowRect(IntPtr hwnd, out Rect rect);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    public static extern bool IsIconic(IntPtr hwnd);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    public static extern bool ShowWindowAsync(IntPtr hwnd, int command);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
'@

# Walk just the owned Qt tree, stopping at the requested object. Enumerating
# every live delegate can fail when another section refreshes during FindAll.
function Find-CaptureSurface([string]$Surface, $Timer, [int]$LimitMs) {
    $root = Get-ProductWindow
    $walker = [System.Windows.Automation.TreeWalker]::RawViewWalker
    $parents = New-Object System.Collections.Stack
    $element = $walker.GetFirstChild($root)
    while ($element) {
        if ($Timer.ElapsedMilliseconds -ge $LimitMs) { throw [TimeoutException]::new() }
        $id = $element.Current.AutomationId
        if ($id -and $id.Split('.')[-1] -ceq $Surface) { return $element }
        $child = $walker.GetFirstChild($element)
        if ($child) {
            $parents.Push($element)
            $element = $child
        } else {
            $element = $walker.GetNextSibling($element)
            while (-not $element -and $parents.Count) {
                $element = $walker.GetNextSibling($parents.Pop())
            }
        }
    }
}

function Get-CaptureRegion($Element, [int]$Owner, [Drawing.Rectangle]$Frame) {
    if (-not $Element) { return @{ state = 'missing' } }
    $current = $Element.Current
    if ($current.ProcessId -ne $Owner) { return @{ state = 'wrong-process' } }
    if ($current.IsOffscreen) { return @{ state = 'offscreen' } }
    $area = $current.BoundingRectangle
    if (-not $area -or $area.IsEmpty -or $area.Width -le 0 -or $area.Height -le 0) {
        return @{ state = 'empty' }
    }
    $rect = [Drawing.Rectangle]::new([Math]::Round($area.X - $Frame.Left), [Math]::Round($area.Y - $Frame.Top),
                                    [Math]::Round($area.Width), [Math]::Round($area.Height))
    $state = 'visible'
    if ($rect.Width -le 0 -or $rect.Height -le 0) { $state = 'empty' }
    elseif ($rect.X -lt 0 -or $rect.Y -lt 0 -or $rect.Right -gt $Frame.Width -or $rect.Bottom -gt $Frame.Height) {
        $state = 'outside'
    }
    return @{ state = $state; region = @($rect.X, $rect.Y, $rect.Width, $rect.Height) }
}

function Get-CaptureFrame([IntPtr]$Handle) {
    if ($Handle -ne (Get-ProductWindowHandle)) { throw 'Capture handle is not the launched window' }
    $bounds = New-Object 'RM27.PreviewCapture+Rect'
    if (-not [RM27.PreviewCapture]::GetWindowRect($Handle, [ref]$bounds)) { throw 'No HWND bounds' }
    return [Drawing.Rectangle]::FromLTRB($bounds.Left, $bounds.Top, $bounds.Right, $bounds.Bottom)
}

function Wait-CaptureRegion([IntPtr]$Handle, [string]$Surface, $Trace) {
    $limitMs = 2000
    $clock = [Diagnostics.Stopwatch]::StartNew()
    do {
        $sample = @{ startMs = $clock.ElapsedMilliseconds; state = 'window-error' }
        $Trace.attempts.Add($sample)
        try {
            $frame = Get-CaptureFrame $Handle
            $sample.frame = @($frame.X, $frame.Y, $frame.Width, $frame.Height)
            if ([RM27.PreviewCapture]::IsIconic($Handle)) {
                [void][RM27.PreviewCapture]::ShowWindowAsync($Handle, 4) # SW_SHOWNOACTIVATE
                $sample.state = 'minimized'
            } elseif ($frame.Width -le 0 -or $frame.Height -le 0) {
                $sample.state = 'empty-window'
            } elseif ($Surface) {
                $sample.state = 'query-error'
                try {
                    $element = Find-CaptureSurface $Surface $clock $limitMs
                    $result = Get-CaptureRegion $element $client.Id $frame
                    $sample.state = $result.state
                    if ($result.region) { $sample.region = $result.region }
                } catch [System.Windows.Automation.ElementNotAvailableException], [Runtime.InteropServices.COMException] {
                    $failure = $_.Exception.GetBaseException()
                    $sample.error = $failure.GetType().Name
                    $sample.hresult = $failure.HResult
                } catch [TimeoutException] {
                    $sample.state = 'query-timeout'
                }
                if ($sample.state -eq 'wrong-process') { throw 'Capture element belongs to another process' }
            } else {
                $sample.state = 'visible'
            }
            if ($sample.state -eq 'visible') {
                $sample.state = 'window-error'
                $sample.state = if ($frame.Equals((Get-CaptureFrame $Handle))) { 'visible' } else { 'moved' }
            }
        } finally {
            $sample.endMs = $clock.ElapsedMilliseconds
        }
        # Never accept a late result, even if the last UI Automation call succeeded.
        if ($sample.endMs -ge $limitMs) { break }
        if ($sample.state -eq 'visible') { return $sample }
        Start-Sleep -Milliseconds 40
    } while ($clock.ElapsedMilliseconds -lt $limitMs)
    $Trace.outcome = 'timeout'
    throw "$Surface not fully visible within $limitMs ms (last state: $($sample.state)). See capture-queries.jsonl"
}

function Save-PreviewCapture([IntPtr]$Handle, [string]$Destination, [switch]$WholeWindow,
                             [string]$Surface = "") {
    if (-not $Surface -and -not $WholeWindow) { $Surface = "videoPreviewSurface" }
    $trace = @{ productPid = $client.Id; hwnd = $Handle.ToInt64(); surface = $Surface
                wholeWindow = [bool]$WholeWindow; attempts = [Collections.Generic.List[object]]::new()
                outcome = 'failed' }
    $log = Join-Path (Split-Path -Parent $Destination) 'capture-queries.jsonl'
    # UI Automation supplies physical screen coordinates even on a scaled display.
    $oldContext = [RM27.PreviewCapture]::SetThreadDpiAwarenessContext([IntPtr](-4))
    $window = $graphics = $preview = $rect = $null
    try {
        $measurement = Wait-CaptureRegion $Handle $Surface $trace
        $width = $measurement.frame[2]
        $height = $measurement.frame[3]
        if ($Surface) {
            $x, $y, $w, $h = $measurement.region
            $rect = [Drawing.Rectangle]::new($x, $y, $w, $h)
        }
        $window = [Drawing.Bitmap]::new($width, $height)
        $graphics = [Drawing.Graphics]::FromImage($window)
        $dc = $graphics.GetHdc()
        try {
            if (-not [RM27.PreviewCapture]::PrintWindow($Handle, $dc, 2)) { throw 'Window capture failed' }
        } finally { $graphics.ReleaseHdc($dc) }

        if ($WholeWindow) {
            $window.Save($Destination, [Drawing.Imaging.ImageFormat]::Png)
            $result = @{ width = $width; height = $height }
            if ($rect) { $result.viewport = @($rect.X, $rect.Y, $rect.Width, $rect.Height) }
            $trace.outcome = 'saved'
            return $result
        }
        try { $preview = $window.Clone($rect, $window.PixelFormat) }
        catch { throw "Preview capture failed for $rect on ${width}x${height}: $($_.Exception.Message)" }
        $preview.Save($Destination, [Drawing.Imaging.ImageFormat]::Png)
        # Sample inside the fitted 16:9 picture, away from status text and edges.
        $width = [Math]::Min($rect.Width, $rect.Height * 16 / 9)
        $height = $width * 9 / 16
        $samples = foreach ($v in @(0.3, 0.7)) {
            foreach ($u in @(0.3, 0.7)) {
                $x = [int](($rect.Width - $width) / 2 + $u * $width)
                $y = [int](($rect.Height - $height) / 2 + $v * $height)
                $pixel = $preview.GetPixel($x, $y)
                ,@([int]$pixel.R, [int]$pixel.G, [int]$pixel.B)
            }
        }
        $margin = @()
        if (($rect.Width - $width) / 2 -gt 10) {
            $x = [int](($rect.Width - $width) / 2 - 5)
            $pixel = $preview.GetPixel($x, [int]($rect.Height / 2))
            $margin = @([int]$pixel.R, [int]$pixel.G, [int]$pixel.B)
        }
        $trace.outcome = 'saved'
        return @{ width = $rect.Width; height = $rect.Height; rgb = $samples; sideMargin = $margin }
    } finally {
        if ($preview) { $preview.Dispose() }
        if ($graphics) { $graphics.Dispose() }
        if ($window) { $window.Dispose() }
        [void][RM27.PreviewCapture]::SetThreadDpiAwarenessContext($oldContext)
        $line = ConvertTo-Json $trace -Depth 5 -Compress
        [IO.File]::AppendAllText($log, $line + [Environment]::NewLine)
    }
}
