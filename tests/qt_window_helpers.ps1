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

# Keep only elements from this window. Names, including a changed clock, are
# read from Current on every call; a failed read invalidates the whole group.
function Get-ProductLabelValue($Element, [string]$Name) {
    $current = $Element.Current
    $id = $current.AutomationId
    if ($current.ProcessId -ne $client.Id -or -not $id -or $id.Split('.')[-1] -cne $Name) {
        throw "Unexpected control identity for $Name"
    }
    return $current.Name
}

function Get-ProductLabels([hashtable]$Cache, [string[]]$Names) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $firstFailure = $null
    $lookups = 0
    $attempts = 0
    while ($timer.ElapsedMilliseconds -lt 12000) {
        $attempts++
        try {
            $null = Get-ProductWindow
            if ($Cache.Count) {
                if ($Cache.productPid -ne $client.Id -or $Cache.hwnd -ne $productHandle.ToInt64()) {
                    throw 'Label cache belongs to a different product window'
                }
            } else {
                $lookups++
                $all = Get-Controls
                $selected = @{}
                foreach ($name in $Names) {
                    if (-not $all[$name]) {
                        throw [System.Windows.Automation.ElementNotAvailableException]::new("Missing $name")
                    }
                    $selected[$name] = $all[$name]
                }
                $Cache.productPid = $client.Id
                $Cache.hwnd = $productHandle.ToInt64()
                $Cache.labels = $selected
            }
            $view = @{}
            foreach ($name in $Names) {
                $view[$name] = Get-ProductLabelValue $Cache.labels[$name] $name
            }
            $null = Get-ProductWindow
            if ($timer.ElapsedMilliseconds -ge 12000) { break }
            $view.labelQuery = @{ productPid = $client.Id; hwnd = $Cache.hwnd; attempts = $attempts
                                  lookups = $lookups; queryMs = $timer.ElapsedMilliseconds }
            return $view
        } catch [System.Windows.Automation.ElementNotAvailableException], [Runtime.InteropServices.COMException] {
            if (-not $firstFailure) { $firstFailure = $_ }
            $Cache.Clear()
            if ($client.HasExited) { throw }
            Start-Sleep -Milliseconds 50
        }
    }
    if ($firstFailure) { throw $firstFailure }
    throw 'Late label query'
}

# Walk just the owned Qt tree, stopping at the requested object. Enumerating
# every live delegate can fail when another section refreshes during FindAll.
function Find-ProductElement([string]$Name, $Timer, [int]$LimitMs) {
    $root = Get-ProductWindow
    $walker = [System.Windows.Automation.TreeWalker]::RawViewWalker
    $parents = New-Object System.Collections.Stack
    $element = $walker.GetFirstChild($root)
    while ($element) {
        if ($Timer.ElapsedMilliseconds -ge $LimitMs) { throw [TimeoutException]::new() }
        $id = $element.Current.AutomationId
        if ($id -and $id.Split('.')[-1] -ceq $Name) { return $element }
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

# Only locating a control and acquiring its pattern are safe to retry.
function Get-ControlPattern([string]$Name, $Trace) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $limitMs = 2000
    $firstError = $null
    do {
        $sample = @{ startMs = $clock.ElapsedMilliseconds; state = 'lookup' }
        if ($sample.startMs -ge $limitMs) { break }
        $Trace.attempts.Add($sample)
        try {
            $element = Find-ProductElement $Name $clock $limitMs
            if (-not $element) {
                $sample.state = 'missing'
                throw "$Name is unavailable"
            }
            $sample.state = 'identity'
            $current = $element.Current
            if ($current.ProcessId -ne $client.Id -or $current.AutomationId.Split('.')[-1] -cne $Name) {
                throw "Unexpected control identity for $Name"
            }
            if (-not $current.IsEnabled) {
                $sample.state = 'disabled'
                throw "$Name is unavailable"
            }
            $sample.state = 'pattern'
            $pattern = $element.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
            if (-not $pattern) { throw "$Name has no invoke pattern" }
            $sample.state = 'window'
            $null = Get-ProductWindow
            $sample.state = 'ready'
        } catch [System.Windows.Automation.ElementNotAvailableException], [Runtime.InteropServices.COMException], [TimeoutException] {
            $cause = $_.Exception.GetBaseException()
            $sample.error = $cause.GetType().Name
            $sample.hresult = $cause.HResult
            if (-not $firstError) { $firstError = $_ }
        } finally {
            $sample.endMs = $clock.ElapsedMilliseconds
            $Trace.queryMs = $sample.endMs
        }
        # A synchronous UI Automation call may return after the deadline.
        if ($sample.endMs -ge $limitMs) { break }
        if ($sample.state -eq 'ready') { return $pattern }
        Start-Sleep -Milliseconds ([Math]::Min(50, $limitMs - [int]$sample.endMs))
    } while ($clock.ElapsedMilliseconds -lt $limitMs)
    $Trace.queryMs = $clock.ElapsedMilliseconds
    $Trace.outcome = 'timeout'
    if ($firstError) { throw $firstError }
    throw "Late control query for $Name after $limitMs ms"
}

function Invoke-Control([string]$Name) {
    # Some checks deliberately block the product log directory.
    $log = Join-Path (Split-Path -Parent $ConfigFile) 'control-queries.jsonl'
    $trace = @{ productPid = $client.Id; hwnd = $productHandle.ToInt64(); control = $Name
                attempts = [Collections.Generic.List[object]]::new(); outcome = 'rejected' }
    try {
        $pattern = Get-ControlPattern $Name $trace
        $trace.outcome = 'invoke-error'
        $pattern.Invoke()
        $trace.outcome = 'invoked'
    } catch {
        $cause = $_.Exception.GetBaseException()
        $trace.error = $cause.GetType().Name
        $trace.hresult = $cause.HResult
        throw
    } finally {
        try {
            $line = ConvertTo-Json $trace -Depth 4 -Compress
            [IO.File]::AppendAllText($log, $line + [Environment]::NewLine)
        } catch {
            if ($trace.outcome -eq 'invoked') { throw }
            [Console]::Error.WriteLine("Could not write control query evidence: $($_.Exception.Message)")
        }
    }
}

function Get-ShortcutState([hashtable]$Controls) {
    $button = $Controls['competitionActionButton']
    $feedback = $Controls['actionFeedbackLabel']
    $text = if ($feedback) { $feedback.Current.Name } else { '' }
    $focused = $button -and $button.Current.HasKeyboardFocus
    $window = [RM27.ProductWindows]::Focus((Get-ProductWindowHandle), $client.Id)
    $state = @{} + $window
    $state.buttonFocus = $focused
    $state.feedback = $text
    $state.ticks = [Diagnostics.Stopwatch]::GetTimestamp()
    return $state
}

function Invoke-ActionShortcut([string]$Directory) {
    $target = Get-ProductWindowHandle
    $trace = @{ productPid = $client.Id; hwnd = $target.ToInt64(); keyDown = $false; keyUp = $false
                frequency = [Diagnostics.Stopwatch]::Frequency }
    try {
        $controls = Get-Controls
        $trace.initial = Get-ShortcutState $controls
        if (-not $trace.initial.target) { throw 'F6 target is not the focused window' }
        if ($trace.initial.feedback) { throw 'Old feedback before F6' }
        $button = $controls['competitionActionButton']
        if (-not $button -or -not $button.Current.IsEnabled) { throw 'F6 button unavailable' }
        if (-not $trace.initial.buttonFocus) { $button.SetFocus() }
        $trace.beforeKey = Get-ShortcutState (Get-Controls)
        $at = $trace.beforeKey
        if (-not $at.target -or -not $at.buttonFocus -or $at.feedback) {
            throw 'F6 requires a focused action button and cleared feedback'
        }
        [RM27.ProductWindows]::SendF6($target, $client.Id, $true)
        $trace.keyDown = $true
        [RM27.ProductWindows]::SendF6($target, $client.Id, $false)
        $trace.keyUp = $true
        $trace.afterKey = Get-ShortcutState (Get-Controls)
    } catch {
        $trace.error = $_.Exception.Message
        throw
    } finally {
        $line = ConvertTo-Json $trace -Depth 4 -Compress
        [IO.File]::AppendAllText((Join-Path $Directory 'shortcut.jsonl'), $line + [Environment]::NewLine)
    }
}

# 在原进程中操作选机窗口。WindowTitle 供 Get-ProductWindow 校验，不能匹配到另一个客户端。
function Select-ProductConnection($Settings, [string]$WindowTitle, [string]$WorkbenchTitle) {
    $robotId = [int]$Settings.mqtt.robotId
    $target = [array]::IndexOf(@(1, 3, 4, 6), [int]($robotId % 100))
    if ($target -lt 0 -or $robotId -lt 1 -or $robotId -gt 106) {
        throw "测试样例没有可选的接入编号 $robotId"
    }
    if (!$Settings.mqtt.host -or !$Settings.mqtt.port) {
        throw '窗口检查样例须指定要连接的 MQTT 主机和端口。'
    }
    switch -CaseSensitive ($Settings.mode) {
        'simulation' { Invoke-Control 'chooseSimulation' }
        'official' { Invoke-Control 'chooseOfficial' }
        default { throw '窗口检查样例缺少有效的运行环境。' }
    }
    if ($robotId -gt 100) { Invoke-Control 'chooseBlue' }
    else { Invoke-Control 'chooseRed' }
    Invoke-Control "chooseTarget$target"

    # 本机已保存的设置优先于开发样例。冲突时不碰个人配置，也不向意外端点发起连接。
    $controls = Get-Controls
    $summary = Get-ProductLabelValue $controls['selectionSummary'] 'selectionSummary'
    $endpoints = Get-ProductLabelValue $controls['selectionEndpoints'] 'selectionEndpoints'
    $broker = "MQTT $($Settings.mqtt.host):$($Settings.mqtt.port) "
    if (!$summary.EndsWith("编号 $robotId") -or !$endpoints.StartsWith($broker)) {
        throw "选机结果与检查样例不符，请核对环境、接入编号和测试端口。$summary"
    }
    Invoke-Control 'connectSelection'
    $opening = [Diagnostics.Stopwatch]::StartNew()
    while (!$client.HasExited -and $opening.ElapsedMilliseconds -lt 10000) {
        $workbench = [RM27.ProductWindows]::Find($client.Id, $WorkbenchTitle)
        if ($workbench -ne [IntPtr]::Zero) { return $workbench }
        Start-Sleep -Milliseconds 80
    }
    throw "未打开本次选机的工作台 $WorkbenchTitle"
}

function Invoke-ProductWindow([string]$ConfigFile, [string]$WindowTitle, [string]$Configuration,
                              [string]$LogDirectory, [scriptblock]$Exercise, [switch]$TraceSimulatedVideo,
                              [switch]$TraceSimulatedReplay, [switch]$TraceSimulatedTimeline) {
    $entry = Join-Path (Split-Path -Parent $PSScriptRoot) 'scripts/run.ps1'
    $arguments = @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $entry + '"'), '-SkipBuild',
        '-Configuration', $Configuration, '-ConfigFile', ('"' + $ConfigFile + '"'),
        '-LogDirectory', ('"' + $LogDirectory + '"'))
    if ($TraceSimulatedTimeline) { $arguments += '-TraceSimulatedTimeline' }
    elseif ($TraceSimulatedReplay) { $arguments += '-TraceSimulatedReplay' }
    elseif ($TraceSimulatedVideo) { $arguments += '-TraceSimulatedVideo' }
    if (-not $WindowTitle) { throw 'The expected product title must not be empty' }
    $productFixture = Get-Content -LiteralPath $ConfigFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $isPreviewMode = $productFixture.mode -ceq 'preview'
    $initialTitle = if ($isPreviewMode) { $WindowTitle } else { 'RM27 Client · 选机' }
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
                $productHandle = [RM27.ProductWindows]::Find($client.Id, $initialTitle)
                if ($productHandle -ne [IntPtr]::Zero) { break }
            }
            Start-Sleep -Milliseconds 100
        }
        if ($productHandle -eq [IntPtr]::Zero) { throw "No product window for $initialTitle" }
        if (!$isPreviewMode) {
            $productHandle = Select-ProductConnection $productFixture $initialTitle $WindowTitle
        }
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
                    # 选机页可能刚刚隐藏。只向本进程当前可见的顶层窗口请求正常退出。
                    $productHandle = [RM27.ProductWindows]::Find($client.Id, '')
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
