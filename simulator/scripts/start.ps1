[CmdletBinding()]
param(
    [switch]$Install,
    [switch]$BrokerOnly,
    [switch]$ExternalBroker,
    [string]$VideoFile,
    [switch]$VideoOnly,
    [ValidateRange(1,65535)][int]$WebPort = 8000,
    [ValidateRange(1,65535)][int]$MqttPort = 3333,
    [string]$MqttHost = '127.0.0.1',
    [string]$TargetIP = '127.0.0.1',
    [ValidateSet(1,3,4,6,101,103,104,106)][int]$CurrentRobotId = 1,
    [string]$Python = 'python'
)

. (Join-Path $PSScriptRoot 'common.ps1')

function Install-SimulatorEnvironment([string]$Interpreter) {
    if (-not (Test-Path -LiteralPath $script:VenvPython -PathType Leaf)) {
        & $Interpreter -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 or newer is required. Supply -Python with its executable path.' }
        & $Interpreter -m venv (Join-Path $script:SimulatorRoot '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Creating the simulator virtual environment failed.' }
    }
    & $script:VenvPython -m pip install -e $script:SimulatorRoot
    if ($LASTEXITCODE -ne 0) { throw 'Installing the independent simulator dependencies failed.' }
    Write-Host 'Installed simulator/.venv. Run check.ps1, then start.ps1 without -Install to start services.'
}

function Resolve-SimulatorVideo([string]$File) {
    if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
        throw 'FFmpeg is required for -VideoFile. Add ffmpeg to PATH before starting.'
    }
    if (-not [IO.Path]::IsPathRooted($File)) {
        $File = Join-Path $script:SimulatorRoot $File
    }
    if (-not (Test-Path -LiteralPath $File -PathType Leaf)) {
        throw "Video input does not exist: $File"
    }
    return (Resolve-Path -LiteralPath $File).Path
}

function Assert-SimulatorOptions {
    if ($BrokerOnly -and ($VideoOnly -or $VideoFile)) {
        throw '-BrokerOnly cannot be combined with simulator/video options.'
    }
    if ($VideoOnly -and -not $VideoFile) { throw '-VideoOnly requires -VideoFile.' }
    if ($BrokerOnly) { return }
    if (-not (Test-Path -LiteralPath $script:VenvPython -PathType Leaf)) {
        throw 'Simulator environment missing. Run simulator/scripts/start.ps1 -Install first.'
    }
    & $script:VenvPython -m simulator.server.main --check
    if ($LASTEXITCODE -ne 0) { throw 'Simulator dependency/asset check failed.' }
    if (-not $VideoOnly) { Assert-WebPortFree $WebPort }
}

function Start-SimulatorWeb {
    $arguments = @(
        'simulator.server.main', '--web-host', '127.0.0.1',
        '--web-port', [string]$WebPort, '--mqtt-host', $MqttHost,
        '--mqtt-port', [string]$MqttPort, '--target-ip', $TargetIP,
        '--current-robot-id', [string]$CurrentRobotId
    )
    if ($script:UseSeatBroker) { $arguments += '--local-broker' }
    $settings = @{
        Role = 'server'
        Arguments = $arguments
        InstanceId = [guid]::NewGuid().ToString('N')
        ShutdownToken = [guid]::NewGuid().ToString('N')
        WebPort = $WebPort
    }
    return Start-OwnedPython @settings
}

function Wait-SimulatorWeb($Record) {
    $pollIntervalMs = 200
    $maxAttempts = 100
    for ($attempt = 0; $attempt -lt $maxAttempts; $attempt++) {
        if ($null -eq (Get-OwnedProcess $Record)) { break }
        $health = Get-SimulatorHealth $Record.webPort
        if ($null -ne $health -and $health.instanceId -eq $Record.instanceId) {
            Write-Host "Simulator ready: http://127.0.0.1:$($Record.webPort) (PID $($Record.pid))"
            return
        }
        Start-Sleep -Milliseconds $pollIntervalMs
    }
    throw "Simulator did not become healthy. Inspect $($Record.stderr) and $($Record.stdout)."
}

function Start-SimulatorVideo {
    $settings = @{
        Role = 'video'
        Arguments = @('simulator.tools.video_sender', $VideoFile, $TargetIP, '3334')
        InstanceId = [guid]::NewGuid().ToString('N')
        ShutdownToken = ''
        WebPort = 0
    }
    return Start-OwnedPython @settings
}

function Wait-SimulatorVideo($Record) {
    $startupDelayMs = 1200
    Start-Sleep -Milliseconds $startupDelayMs
    if ($null -eq (Get-OwnedProcess $Record)) {
        throw "Video sender exited during startup. Inspect $($Record.stderr) and $($Record.stdout)."
    }
    Write-Host "HEVC UDP video sender ready: ${TargetIP}:3334 (PID $($Record.pid))"
}

function Add-SimulatorProcess($State, $Started, $Record) {
    # 先留本轮回收清单，再持久化。即使写盘或等待就绪失败，也能定位刚启动的进程。
    $Started.Add($Record)
    $State.processes = @($State.processes) + @($Record)
    Write-SimulatorState $State
}

function Undo-SimulatorStartup($State, $Started, $StartedBroker) {
    $stoppedIds = @()
    foreach ($record in @($Started | Sort-Object -Property role -Descending)) {
        try {
            Stop-OwnedProcess $record
            if ($null -eq (Get-OwnedProcess $record)) {
                $stoppedIds += $record.pid
            } else {
                Write-Warning "Owned $($record.role) is still running; its record was retained."
            }
        } catch {
            Write-Warning $_
        }
    }
    $State.processes = @($State.processes | Where-Object { $_.pid -notin $stoppedIds })
    if ($null -ne $StartedBroker) {
        try {
            Stop-OwnedBroker $StartedBroker | Out-Null
            if ($null -ne $State.broker -and $State.broker.id -eq $StartedBroker.id) {
                $State.broker = $null
            }
        } catch {
            Write-Warning $_
        }
    }
    Write-SimulatorState $State
}

function Start-SimulatorSession {
    $state = Read-SimulatorState
    $state.processes = @($state.processes | Where-Object { $null -ne (Get-OwnedProcess $_) })
    if ($state.processes.Count -gt 0 -and -not $BrokerOnly) {
        throw 'This workspace already has owned simulator processes. Run stop.ps1 before starting another session.'
    }

    $started = [Collections.Generic.List[object]]::new()
    $startedBroker = $null
    try {
        $script:UseSeatBroker = -not ($ExternalBroker -or $BrokerOnly -or $VideoOnly) -and
            $MqttHost -in @('127.0.0.1', 'localhost')
        if ($script:UseSeatBroker) {
            if (Test-MqttBroker $MqttHost $MqttPort) {
                throw "MQTT port $MqttPort is already occupied. Stop the existing service, change -MqttPort, or use -ExternalBroker for a dedicated single-seat Broker."
            }
        } else {
            Start-SimulatorBroker $MqttHost $MqttPort $state ([ref]$startedBroker)
        }
        if (-not $BrokerOnly -and -not $VideoOnly) {
            $record = Start-SimulatorWeb
            Add-SimulatorProcess $state $started $record
            Wait-SimulatorWeb $record
        }
        if ($VideoFile) {
            $record = Start-SimulatorVideo
            Add-SimulatorProcess $state $started $record
            Wait-SimulatorVideo $record
        }
        Write-SimulatorState $state
        Write-Host "MQTT ready: ${MqttHost}:$MqttPort. Stop only this session with simulator/scripts/stop.ps1."
    } catch {
        $failure = $_
        Undo-SimulatorStartup $state $started $startedBroker
        throw $failure
    }
}

Push-Location -LiteralPath $script:RepositoryRoot
try {
    if ($Install) {
        Install-SimulatorEnvironment $Python
        exit 0
    }
    Assert-SimulatorOptions
    if ($VideoFile) { $VideoFile = Resolve-SimulatorVideo $VideoFile }
    $lock = Open-SimulatorLock
    try {
        Start-SimulatorSession
    } finally {
        $lock.Dispose()
    }
} finally {
    Pop-Location
}
