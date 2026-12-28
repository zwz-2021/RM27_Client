function Test-MqttBroker([string]$Address, [int]$Port) {
    $timeoutMs = 1500
    $connection = New-Object Net.Sockets.TcpClient
    try {
        $attempt = $connection.ConnectAsync($Address, $Port)
        if (-not $attempt.Wait($timeoutMs)) { return $false }
        if (-not $connection.Connected) { return $false }
        $stream = $connection.GetStream()
        $stream.ReadTimeout = $timeoutMs
        $stream.WriteTimeout = $timeoutMs
        # MQTT 3.1.1，清理会话，保活 5 秒，探测客户端标识为 rm27ps。仅 TCP 可连不足以复用。
        [byte[]]$connect = @(
            0x10, 0x12, 0, 4, 77, 81, 84, 84, 4, 2, 0, 5,
            0, 6, 114, 109, 50, 55, 112, 115
        )
        $stream.Write($connect, 0, $connect.Length)
        [byte[]]$acknowledgement = @(0, 0, 0, 0)
        $received = 0
        while ($received -lt $acknowledgement.Length) {
            $count = $stream.Read($acknowledgement, $received, $acknowledgement.Length - $received)
            if ($count -eq 0) { return $false }
            $received += $count
        }
        return ($acknowledgement[0] -eq 0x20 -and $acknowledgement[1] -eq 2 -and
            $acknowledgement[2] -eq 0 -and $acknowledgement[3] -eq 0)
    } catch {
        return $false
    } finally {
        $connection.Dispose()
    }
}

function Invoke-SimulatorCompose([string[]]$ComposeArguments) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker is required to start the standalone broker. Install/start Docker Desktop or reuse an existing MQTT broker.'
    }
    $result = & docker compose --project-directory $script:ComposeRoot -f $script:ComposeFile `
        -p $script:ComposeProject @ComposeArguments
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed: $($ComposeArguments -join ' ')" }
    return $result
}

function Get-BrokerContainer {
    $result = Invoke-SimulatorCompose -ComposeArguments @('ps', '-aq', 'broker')
    $identifier = (@($result) -join '').Trim()
    if (-not $identifier) { return $null }
    return $identifier
}

function Get-ProjectBroker([string]$ContainerId) {
    if (-not $ContainerId) { return $null }
    try {
        $raw = & docker inspect $ContainerId 2>$null
        if ($LASTEXITCODE -ne 0) { return $null }
        $container = @($raw | ConvertFrom-Json)[0]
        $labels = $container.Config.Labels
        # 同名的 Compose 项目可能来自另一个工作区，需验证原配置文件。
        $configuration = [string]$labels.'com.docker.compose.project.config_files'
        $actualPath = $configuration.Replace('\', '/').ToLowerInvariant()
        $expectedPath = $script:ComposeFile.Replace('\', '/').ToLowerInvariant()
        if ($container.Id -ne $ContainerId -or
            $labels.'com.docker.compose.project' -ne $script:ComposeProject -or
            $labels.'com.docker.compose.service' -ne 'broker' -or
            $actualPath -ne $expectedPath) {
            return $null
        }
        # 同一容器手动重启后 ID 不变，用启动时间区分本次运行。
        return [pscustomobject]@{
            id = $container.Id
            running = $container.State.Running
            startTicks = if ($container.State.Running) {
                ([DateTimeOffset]$container.State.StartedAt).UtcTicks.ToString()
            }
        }
    } catch { return $null }
}

function Assert-SimulatorBrokerReusable([string]$ContainerId) {
    if (-not $ContainerId) { return }
    $existing = Get-ProjectBroker $ContainerId
    if ($null -eq $existing) {
        throw 'An existing Compose broker belongs to another configuration. It will not be replaced.'
    }
    if ($existing.running) {
        throw 'A Compose broker is already running but does not accept MQTT at the requested endpoint. It will not be recreated or reconfigured.'
    }
}

function Wait-SimulatorBroker([string]$Address, [int]$Port) {
    $maxAttempts = 40
    $pollIntervalMs = 250
    for ($attempt = 0; $attempt -lt $maxAttempts; $attempt++) {
        if (Test-MqttBroker $Address $Port) { return }
        Start-Sleep -Milliseconds $pollIntervalMs
    }
    throw 'Broker did not complete an MQTT handshake before the startup timeout.'
}

function Start-SimulatorBroker([string]$Address, [int]$Port, $State, [ref]$StartedBroker) {
    if (Test-MqttBroker $Address $Port) {
        Write-Host "Reusing MQTT broker at ${Address}:$Port; its ownership is unchanged."
        return
    }
    if (-not (Test-LocalMqttHost $Address)) {
        throw 'The requested remote MQTT broker did not accept an MQTT connection. It will not be replaced by a local broker.'
    }
    Assert-TcpPortFree $Port 'MQTT'
    $oldPort = $env:RM_SIM_MQTT_PORT
    try {
        $env:RM_SIM_MQTT_PORT = [string]$Port
        Assert-SimulatorBrokerReusable (Get-BrokerContainer)
        Invoke-SimulatorCompose -ComposeArguments @('up', '-d', 'broker') | Out-Null
        $container = Get-ProjectBroker (Get-BrokerContainer)
        if (-not $container.running) { throw 'Cannot verify the running broker for this workspace.' }

        # 已在线的服务在握手成功时直接返回。新建和从停止状态拉起的容器都归本次脚本回收。
        $record = [pscustomobject]@{
            id = $container.id
            startTicks = $container.startTicks
            project = $script:ComposeProject
            service = 'broker'
            port = $Port
        }
        $StartedBroker.Value = $record
        $State.broker = $record
        Write-SimulatorState $State
        Wait-SimulatorBroker $Address $Port
    } finally {
        $env:RM_SIM_MQTT_PORT = $oldPort
    }
}

function Stop-OwnedBroker($Record) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker is unavailable; the owned broker could not be inspected or stopped. Its ownership record must be retained.'
    }
    $container = Get-ProjectBroker $Record.id
    if ($null -eq $container) {
        & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw 'Docker daemon is unavailable; the owned broker could not be inspected or stopped. Its ownership record must be retained.'
        }
        Write-Host 'No matching script-owned broker container; no container will be stopped.'
        return $true
    }
    if (-not $container.running) { return $true }
    if ($Record.startTicks -and $Record.startTicks -ne $container.startTicks) {
        Write-Host 'Broker restarted outside this session. Leaving it running.'
        return $true
    }
    & docker stop -t 5 $container.id | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Could not stop the owned broker container.' }
    return $true
}
