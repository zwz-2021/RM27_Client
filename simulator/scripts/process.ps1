# 只管理由当前模拟器记录的进程。相同 PID、启动时间和程序路径缺一不可。
function New-SimulatorProcessRecord($Process) {
    return [pscustomobject]@{
        pid = $Process.Id
        executable = $Process.Path
        startTicks = $Process.StartTime.ToUniversalTime().Ticks.ToString()
    }
}

function Get-OwnedProcess($Record) {
    if ($null -eq $Record -or [int]$Record.pid -le 0) { return $null }
    $process = Get-Process -Id ([int]$Record.pid) -ErrorAction SilentlyContinue
    if ($null -eq $process) { return $null }
    try {
        $actual = New-SimulatorProcessRecord $process
        if ($actual.startTicks -ne [string]$Record.startTicks) { return $null }
        if ($actual.executable -ne [string]$Record.executable) { return $null }
        return $process
    } catch {
        return $null
    }
}

function Invoke-SimulatorLauncher(
    [string]$RequestPath,
    [string]$HostRecord,
    [string]$InstanceId,
    [string]$ShutdownToken
) {
    $oldInstance = $env:RM_SIM_INSTANCE_ID
    $oldToken = $env:RM_SIM_SHUTDOWN_TOKEN
    $oldUtf8 = $env:PYTHONUTF8
    $oldHostRecord = $env:RM_SIM_HOST_RECORD
    try {
        $env:RM_SIM_INSTANCE_ID = $InstanceId
        $env:RM_SIM_SHUTDOWN_TOKEN = $ShutdownToken
        $env:PYTHONUTF8 = '1'
        $env:RM_SIM_HOST_RECORD = $HostRecord
        $result = & $script:VenvPython -m simulator.scripts.process_host --spawn $RequestPath
        if ($LASTEXITCODE -ne 0) { throw 'The detached Python launcher failed.' }
        $identity = $result | ConvertFrom-Json
        return Get-Process -Id ([int]$identity.pid) -ErrorAction Stop
    } finally {
        $env:RM_SIM_INSTANCE_ID = $oldInstance
        $env:RM_SIM_SHUTDOWN_TOKEN = $oldToken
        $env:PYTHONUTF8 = $oldUtf8
        $env:RM_SIM_HOST_RECORD = $oldHostRecord
        [IO.File]::Delete($RequestPath)
    }
}

function Wait-SimulatorHost($Process, $Launcher, [string]$Path, [string]$InstanceId, $Request) {
    # Windows 虚拟环境的启动器和实际持有作业的解释器可能是两个进程。
    $pollIntervalMs = 50
    $maxAttempts = 100
    for ($attempt = 0; $attempt -lt $maxAttempts; $attempt++) {
        if ((Test-Path -LiteralPath $Path) -or $Process.HasExited) { break }
        Start-Sleep -Milliseconds $pollIntervalMs
    }
    if (-not (Test-Path -LiteralPath $Path)) {
        $ownedLauncher = Get-OwnedProcess $Launcher
        if ($null -ne $ownedLauncher) { Stop-Process -Id $ownedLauncher.Id -Force }
        throw "Python host failed before reporting ownership. Inspect $($Request.stderr) and $($Request.stdout)."
    }
    $identity = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    if ($identity.instanceId -ne $InstanceId) { throw 'Python host ownership handshake did not match.' }
    return Get-Process -Id ([int]$identity.pid) -ErrorAction Stop
}

function Start-OwnedServer([string[]]$Arguments, [int]$WebPort) {
    $instanceId = [guid]::NewGuid().ToString('N')
    $shutdownToken = [guid]::NewGuid().ToString('N')
    $requestPath = Join-Path $script:RuntimeRoot "spawn-$instanceId.json"
    $hostRecord = Join-Path $script:RuntimeRoot "host-$instanceId.json"
    $request = @{
        arguments = $Arguments
        cwd = $script:RepositoryRoot
        stdout = Join-Path $script:RuntimeRoot "server-$instanceId.log"
        stderr = Join-Path $script:RuntimeRoot "server-$instanceId.error.log"
    }
    [IO.File]::WriteAllText($requestPath, ($request | ConvertTo-Json -Depth 5), [Text.UTF8Encoding]::new($false))

    $process = Invoke-SimulatorLauncher $requestPath $hostRecord $instanceId $shutdownToken
    $launcher = New-SimulatorProcessRecord $process
    $hostProcess = Wait-SimulatorHost $process $launcher $hostRecord $instanceId $request
    if ($hostProcess.Id -eq $process.Id) { $launcher = $null }
    $owner = New-SimulatorProcessRecord $hostProcess
    return [pscustomobject]@{
        role = 'server'
        pid = $owner.pid
        startTicks = $owner.startTicks
        executable = $owner.executable
        instanceId = $instanceId
        launcher = $launcher
        shutdownToken = $shutdownToken
        webPort = $WebPort
        arguments = $Arguments
        stdout = $request.stdout
        stderr = $request.stderr
    }
}

function Request-SimulatorShutdown($Record, $Process) {
    $health = Get-SimulatorHealth ([int]$Record.webPort)
    if ($null -eq $health -or $health.instanceId -ne $Record.instanceId) { return }
    $request = @{
        Method = 'Post'
        Uri = "http://127.0.0.1:$($Record.webPort)/api/shutdown"
        Headers = @{'X-Simulator-Token' = $Record.shutdownToken}
        TimeoutSec = 2
    }
    try {
        Invoke-RestMethod @request | Out-Null
    } catch {
        Write-Host 'Graceful shutdown was unavailable; checking the owned process again.'
    }
    $Process.WaitForExit(8000) | Out-Null
}

function Stop-OwnedProcess($Record) {
    $process = Get-OwnedProcess $Record
    if ($null -eq $process) {
        Write-Host "No matching owned $($Record.role) process; nothing will be terminated."
        return
    }
    if ($Record.role -eq 'server') {
        Request-SimulatorShutdown $Record $process
    }

    # 等待期间 PID 可能已被复用，每次强制停止前都重新核对。
    $matching = Get-OwnedProcess $Record
    if ($null -ne $matching) {
        Stop-Process -Id $matching.Id -Force -ErrorAction Stop
        $matching.WaitForExit(5000) | Out-Null
    }

    $launcher = Get-OwnedProcess $Record.launcher
    if ($null -eq $launcher) { return }
    $launcher.WaitForExit(2000) | Out-Null
    $launcher = Get-OwnedProcess $Record.launcher
    if ($null -ne $launcher) { Stop-Process -Id $launcher.Id -Force }
}
