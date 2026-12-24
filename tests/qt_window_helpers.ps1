#requires -Version 5.1
Add-Type -AssemblyName UIAutomationClient

if (-not ('RM27.ProductWindows' -as [type])) {
    Add-Type -Path (Join-Path $PSScriptRoot 'qt_window_native.cs')
}

function Get-ProductWindowHandle {
    if ($client.HasExited -or -not [RM27.ProductWindows]::OwnedBy($productHandle, $client.Id)) {
        throw 'The test window no longer belongs to the launched client'
    }
    return $productHandle
}

function Get-ProductWindow {
    $window = [System.Windows.Automation.AutomationElement]::FromHandle((Get-ProductWindowHandle))
    if ($window.Current.ProcessId -ne $client.Id -or $window.Current.Name -cne $WindowTitle) {
        throw 'The test window no longer matches the launched client'
    }
    return $window
}

function Get-Controls {
    $query = [Diagnostics.Stopwatch]::StartNew()
    while ($true) {
        try {
            $items = @{}
            $window = Get-ProductWindow
            foreach ($element in $window.FindAll([System.Windows.Automation.TreeScope]::Descendants,
                     [System.Windows.Automation.Condition]::TrueCondition)) {
                $id = $element.Current.AutomationId
                if ($id) { $items[$id.Split('.')[-1]] = $element }
            }
            return $items
        } catch [System.Windows.Automation.ElementNotAvailableException], [Runtime.InteropServices.COMException] {
            # Qt may rebuild the accessibility tree when a feedback label appears or disappears.
            if ($query.Elapsed.TotalSeconds -ge 2) { throw }
            Start-Sleep -Milliseconds 50
        }
    }
}

function Invoke-Control([string]$Name) {
    $element = (Get-Controls)[$Name]
    if (-not $element -or -not $element.Current.IsEnabled) { throw "$Name is unavailable" }
    $element.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}

function Invoke-ProductWindow([string]$ConfigFile, [string]$WindowTitle, [string]$Configuration,
                              [string]$LogDirectory, [scriptblock]$Exercise, [switch]$TraceSimulatedVideo) {
    $entry = Join-Path (Split-Path -Parent $PSScriptRoot) 'scripts/run.ps1'
    $arguments = @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $entry + '"'), '-SkipBuild',
        '-Configuration', $Configuration, '-ConfigFile', ('"' + $ConfigFile + '"'),
        '-LogDirectory', ('"' + $LogDirectory + '"'))
    if ($TraceSimulatedVideo) { $arguments += '-TraceSimulatedVideo' }
    if (-not $WindowTitle) { throw 'The expected product title must not be empty' }
    $launcher = Start-Process powershell.exe -PassThru -WindowStyle Hidden -ArgumentList $arguments
    $client = $null
    $productHandle = [IntPtr]::Zero
    $failure = $null
    $shutdown = @()
    $timer = [Diagnostics.Stopwatch]::StartNew()
    try {
        while (-not $launcher.HasExited -and $timer.Elapsed.TotalSeconds -lt 15) {
            if (-not $client) { $client = [RM27.ProductWindows]::Child($launcher) }
            if ($client) {
                if ($client.HasExited) { break }
                $productHandle = [RM27.ProductWindows]::Find($client.Id, $WindowTitle)
                if ($productHandle -ne [IntPtr]::Zero) { break }
            }
            Start-Sleep -Milliseconds 100
        }
        if ($productHandle -eq [IntPtr]::Zero) { throw "No product window for $WindowTitle" }
        $timer.Stop()
        & $Exercise $client
    } catch {
        $failure = $_
    } finally {
        $timer.Stop()
        $exit = [Diagnostics.Stopwatch]::StartNew()
        try {
            # A slow startup can finish after the readiness deadline. Keep
            # looking within the existing shutdown budget, without accepting
            # the late window as ready or exercising it.
            while (-not $launcher.HasExited -and $exit.ElapsedMilliseconds -lt 7000) {
                if (-not $client) { $client = [RM27.ProductWindows]::Child($launcher) }
                if ($client -and -not $client.HasExited) {
                    if ($productHandle -eq [IntPtr]::Zero) {
                        $productHandle = [RM27.ProductWindows]::Find($client.Id, '')
                    }
                    if ($productHandle -ne [IntPtr]::Zero) {
                        $target = Get-ProductWindowHandle
                        if (-not [RM27.ProductWindows]::PostMessage($target, 0x10, [IntPtr]::Zero, [IntPtr]::Zero)) {
                            $shutdown += 'Could not post WM_CLOSE to the launched window'
                        }
                        break
                    }
                }
                [void]$launcher.WaitForExit(100)
            }
            $remaining = [Math]::Max(0, 7000 - [int]$exit.ElapsedMilliseconds)
            if (-not $launcher.WaitForExit($remaining)) { $shutdown += 'Product failed to exit normally' }
            elseif ($launcher.ExitCode -ne 0) { $shutdown += "Launcher returned $($launcher.ExitCode)" }
        } catch {
            $shutdown += $_.Exception.Message
        }
        # Stop the launcher first if startup stalled. Look once more for
        # a child created between the last poll and the launcher's exit.
        foreach ($kind in @('launcher', 'client')) {
            if ($kind -eq 'client' -and -not $client) {
                try { $client = [RM27.ProductWindows]::Child($launcher) }
                catch { $shutdown += $_.Exception.Message }
            }
            $owned = if ($kind -eq 'launcher') { $launcher } else { $client }
            if (-not $owned -or $owned.HasExited) { continue }
            $shutdown += "Forced exit of PID $($owned.Id)"
            try {
                $owned.Kill()
                if (-not $owned.WaitForExit(2000)) { $shutdown += "PID $($owned.Id) still active" }
            } catch {
                $shutdown += $_.Exception.Message
            }
        }
        $exit.Stop()
    }
    $launcherId = $launcher.Id
    $productId = if ($client) { $client.Id } else { 0 }
    $launcher.Dispose()
    if ($client) { $client.Dispose() }
    if ($failure -or $shutdown) {
        $reason = if ($failure) { $failure.Exception.Message } else { 'Window check completed' }
        $outcome = if ($shutdown) { $shutdown -join ', ' } else { 'normal exit' }
        $detail = "launcherPid=$launcherId productPid=$productId readyMs=$($timer.ElapsedMilliseconds) exitMs=$($exit.ElapsedMilliseconds)"
        if ($failure) { $detail += [Environment]::NewLine + $failure.ScriptStackTrace }
        throw "$reason. Shutdown: $outcome. $detail"
    }
    return @{ observation = 'closed'; productPid = $productId; launcherPid = $launcherId
              readyMs = $timer.ElapsedMilliseconds; exitMs = $exit.ElapsedMilliseconds }
}
