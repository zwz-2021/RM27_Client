[CmdletBinding()]
param(
    [switch]$Install,
    [switch]$BrokerOnly,
    [switch]$ExternalBroker,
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

function Start-SimulatorWeb([bool]$UseSeatBroker) {
    $arguments = @(
        '--web-host', '127.0.0.1',
        '--web-port', [string]$WebPort, '--mqtt-host', $MqttHost,
        '--mqtt-port', [string]$MqttPort, '--target-ip', $TargetIP,
        '--current-robot-id', [string]$CurrentRobotId
    )
    if ($UseSeatBroker) { $arguments += '--local-broker' }
    return Start-OwnedServer -Arguments $arguments -WebPort $WebPort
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

function Undo-SimulatorStartup($State, $Server, $StartedBroker) {
    if ($null -ne $Server) {
        try {
            Stop-OwnedProcess $Server
            if ($null -eq (Get-OwnedProcess $Server)) {
                $State.processes = @($State.processes | Where-Object { $_.instanceId -ne $Server.instanceId })
            } else {
                Write-Warning 'Owned server is still running; its record was retained.'
            }
        } catch {
            Write-Warning $_
        }
    }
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

    $server = $null
    $startedBroker = $null
    try {
        # 日常联调由网页服务内置分席 MQTT，视频只在网页选源后开启。
        $useSeatBroker = -not ($ExternalBroker -or $BrokerOnly) -and $MqttHost -in @('127.0.0.1', 'localhost')
        if ($useSeatBroker) {
            Assert-TcpPortFree $MqttPort 'MQTT'
        } else {
            Start-SimulatorBroker $MqttHost $MqttPort $state ([ref]$startedBroker)
        }
        if (-not $BrokerOnly) {
            $server = Start-SimulatorWeb $useSeatBroker
            # 就绪前先落盘，启动中断时仍能按归属记录停止本次服务。
            $state.processes = @($server)
            Write-SimulatorState $state
            Wait-SimulatorWeb $server
        }
        Write-Host "MQTT ready: ${MqttHost}:$MqttPort. Stop only this session with simulator/scripts/stop.ps1."
    } catch {
        $failure = $_
        Undo-SimulatorStartup $state $server $startedBroker
        throw $failure
    }
}

Push-Location -LiteralPath $script:RepositoryRoot
try {
    if ($Install) {
        Install-SimulatorEnvironment $Python
        exit 0
    }
    if (-not $BrokerOnly) {
        Assert-SimulatorEnvironment
        Assert-TcpPortFree $WebPort 'Web'
    }
    $lock = Open-SimulatorLock
    try {
        Start-SimulatorSession
    } finally {
        $lock.Dispose()
    }
} finally {
    Pop-Location
}
