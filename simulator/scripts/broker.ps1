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

function Get-OwnedBroker($Record) {
    if ($null -eq $Record -or -not (Get-Command docker -ErrorAction SilentlyContinue)) { return $null }
    try {
        $raw = & docker inspect ([string]$Record.id) 2>$null
        if ($LASTEXITCODE -ne 0) { return $null }
        $container = @($raw | ConvertFrom-Json)[0]
        $labels = $container.Config.Labels
        # 同名的 Compose 项目可能来自另一个工作区，需验证原配置文件。
        $configuration = [string]$labels.'com.docker.compose.project.config_files'
        $actualPath = $configuration.Replace('\', '/').ToLowerInvariant()
        $expectedPath = $script:ComposeFile.Replace('\', '/').ToLowerInvariant()
        if ($container.Id -ne $Record.id -or
            $labels.'com.docker.compose.project' -ne $script:ComposeProject -or
            $labels.'com.docker.compose.service' -ne 'broker' -or
            $actualPath -ne $expectedPath) {
            return $null
        }
        return $container
    } catch { return $null }
}

function Assert-SimulatorBrokerReusable([string]$ContainerId) {
    if (-not $ContainerId) { return }
    $existing = Get-OwnedBroker ([pscustomobject]@{id = $ContainerId})
    if ($null -eq $existing) {
        throw 'An existing Compose broker belongs to another configuration. It will not be replaced.'
    }
    if ($existing.State.Running) {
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
    if ($Address -notin @('127.0.0.1', 'localhost')) {
        throw 'The requested remote MQTT broker did not accept an MQTT connection. It will not be replaced by a local broker.'
    }
    Assert-TcpPortFree $Port 'MQTT'
    $oldPort = $env:RM_SIM_MQTT_PORT
    try {
        $env:RM_SIM_MQTT_PORT = [string]$Port
        $before = Get-BrokerContainer
        Assert-SimulatorBrokerReusable $before
        Invoke-SimulatorCompose -ComposeArguments @('up', '-d', 'broker') | Out-Null
        $containerId = Get-BrokerContainer
        if (-not $containerId) { throw 'Docker Compose did not return a broker container ID.' }

        # 握手超时也要能回收本次启动的容器。已有但未经接管的容器不写入归属记录。
        if (-not $before -or ($null -ne $State.broker -and $State.broker.id -eq $containerId)) {
            $record = [pscustomobject]@{
                id = $containerId
                project = $script:ComposeProject
                service = 'broker'
                port = $Port
            }
            $StartedBroker.Value = $record
            $State.broker = $record
            Write-SimulatorState $State
        } else {
            Write-Host 'Reused a pre-existing broker container; stop.ps1 will leave it running.'
        }
        Wait-SimulatorBroker $Address $Port
    } finally {
        $env:RM_SIM_MQTT_PORT = $oldPort
    }
}

function Stop-OwnedBroker($Record) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker is unavailable; the owned broker could not be inspected or stopped. Its ownership record must be retained.'
    }
    $container = Get-OwnedBroker $Record
    if ($null -eq $container) {
        & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw 'Docker daemon is unavailable; the owned broker could not be inspected or stopped. Its ownership record must be retained.'
        }
        Write-Host 'No matching script-owned broker container; no container will be stopped.'
        return $true
    }
    if ($container.State.Running) {
        & docker stop --time 5 ([string]$Record.id) | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Could not stop the owned broker container.' }
    }
    return $true
}
