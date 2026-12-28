[CmdletBinding()]
param(
    [switch]$Runtime,
    [ValidateRange(1,65535)][int]$WebPort = 8000,
    [ValidateRange(1,65535)][int]$MqttPort,
    [string]$MqttHost = '127.0.0.1',
    [switch]$BrokerOnly
)

. (Join-Path $PSScriptRoot 'common.ps1')
$checksFailed = $false
Push-Location -LiteralPath $script:RepositoryRoot
try {
    # 只有独立 Broker 可能用到 Docker。本机联调只需 Python，推流另需 FFmpeg。
    if ($BrokerOnly) {
        $docker = Get-Command docker -ErrorAction SilentlyContinue
        if ($docker) {
            & docker compose version
            if ($LASTEXITCODE -ne 0) { Write-Host 'Docker Compose: unavailable.' }
            & docker info --format '{{.ServerVersion}}'
            if ($LASTEXITCODE -ne 0) { Write-Host 'Docker daemon: unavailable.' }
        } else { Write-Host 'Docker: unavailable; no container deployment test can run.' }
    } else {
        try {
            Assert-SimulatorEnvironment
        } catch {
            Write-Warning $_
            $checksFailed = $true
        }
    }
    if ($Runtime) {
        if (-not $BrokerOnly) {
            $health = Get-SimulatorHealth $WebPort
            if ($null -ne $health -and $health.status -eq 'ok') {
                Write-Host "Simulator HTTP health: passed (instance $($health.instanceId))."
            } else { Write-Host 'Simulator HTTP health: failed.'; $checksFailed = $true }
        }
        $MqttPort = Resolve-SimulatorMqttPort $MqttPort $MqttHost ($BrokerOnly -or $health.localBroker -eq $false)
        if (Test-MqttBroker $MqttHost $MqttPort) { Write-Host "MQTT handshake: passed at ${MqttHost}:$MqttPort" }
        else { Write-Host "MQTT handshake: failed at ${MqttHost}:$MqttPort."; $checksFailed = $true }
    }
} finally { Pop-Location }
if ($checksFailed) { exit 1 }
exit 0
