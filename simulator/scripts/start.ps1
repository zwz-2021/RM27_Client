[CmdletBinding()]
param(
    [switch]$Install,
    [switch]$BrokerOnly,
    [switch]$ExternalBroker,
    [ValidateRange(1,65535)][int]$WebPort = 8000,
    [ValidateRange(1,65535)][int]$MqttPort,
    [string]$MqttHost = '127.0.0.1',
    [string]$TargetIP = '127.0.0.1',
    [ValidateSet(1,3,4,6,101,103,104,106)][int]$CurrentRobotId = 1,
    [string]$Python = 'python'
)

. (Join-Path $PSScriptRoot 'common.ps1')
$standalone = $BrokerOnly -or $ExternalBroker
$MqttPort = Resolve-SimulatorMqttPort $MqttPort $MqttHost $standalone
$useSeatBroker = -not $standalone -and (Test-LocalMqttHost $MqttHost)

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

function Get-SimulatorWebArguments {
    $arguments = @(
        '--web-host', '127.0.0.1',
        '--web-port', [string]$WebPort, '--mqtt-host', $MqttHost,
        '--mqtt-port', [string]$MqttPort, '--target-ip', $TargetIP,
        '--current-robot-id', [string]$CurrentRobotId
    )
    if ($useSeatBroker) { $arguments += '--local-broker' }
    return $arguments
}

function Wait-SimulatorWeb($Record) {
    $pollIntervalMs = 200
    $maxAttempts = 100
    for ($attempt = 0; $attempt -lt $maxAttempts; $attempt++) {
        if ($null -eq (Get-OwnedProcess $Record)) { break }
        $health = Get-SimulatorHealth $Record.webPort
        if ($health.status -eq 'ok' -and $health.instanceId -eq $Record.instanceId) {
            Write-Host "Simulator ready: http://127.0.0.1:$($Record.webPort) (PID $($Record.pid))"
            Write-Host "MQTT endpoint: $($health.transports.mqtt)"
            return
        }
        Start-Sleep -Milliseconds $pollIntervalMs
    }
    throw "Simulator did not become healthy. Inspect $($Record.stderr) and $($Record.stdout)."
}

function Show-RunningSimulator($Processes, [string[]]$WebArguments) {
    # 同参数重复启动只检查原实例，保留网页当前选席和测试数据。
    $existing = $Processes[0]
    if ($Processes.Count -ne 1 -or $existing.role -ne 'server' -or -not $existing.arguments -or
        (Compare-Object $existing.arguments $WebArguments -SyncWindow 0 -CaseSensitive)) {
        throw '本工作区已有不同配置的模拟器。请先选择「停止模拟器」，再按新配置启动。'
    }
    Wait-SimulatorWeb $existing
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
    if (-not $BrokerOnly) {
        $webArguments = Get-SimulatorWebArguments
        if ($state.processes.Count -gt 0) {
            Show-RunningSimulator $state.processes $webArguments
            return
        }
        if ($WebPort -eq $MqttPort -and (Test-LocalMqttHost $MqttHost)) {
            throw '本机网页与 MQTT 需要使用不同端口，请调整 -WebPort 或 -MqttPort。'
        }
        Assert-TcpPortFree $WebPort 'Web'
    }
    if ($useSeatBroker) { Assert-TcpPortFree $MqttPort 'MQTT' }

    $server = $null
    $startedBroker = $null
    try {
        if (-not $useSeatBroker) {
            Start-SimulatorBroker $MqttHost $MqttPort $state ([ref]$startedBroker)
        }
        if ($BrokerOnly) {
            Write-Host "MQTT ready: ${MqttHost}:$MqttPort"
            return
        }
        $server = Start-OwnedServer -Arguments $webArguments -WebPort $WebPort
        # 就绪前先落盘，启动中断时仍能按归属记录停止本次服务。
        $state.processes = @($server)
        Write-SimulatorState $state
        Wait-SimulatorWeb $server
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
    if (-not $BrokerOnly) { Assert-SimulatorEnvironment }
    $lock = Open-SimulatorLock
    try {
        Start-SimulatorSession
    } finally {
        $lock.Dispose()
    }
} finally {
    Pop-Location
}
