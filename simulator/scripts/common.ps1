# Simulator-only helpers. Compatible with Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = 'Stop'
$script:SimulatorRoot = Split-Path -Parent $PSScriptRoot
$script:RepositoryRoot = Split-Path -Parent $script:SimulatorRoot
$script:RuntimeRoot = Join-Path $script:SimulatorRoot '.runtime'
$script:StatePath = Join-Path $script:RuntimeRoot 'state.json'
$script:ComposeRoot = Join-Path $script:SimulatorRoot 'docker'
$script:ComposeFile = Join-Path $script:ComposeRoot 'docker-compose.yml'
$script:VenvPython = Join-Path $script:SimulatorRoot '.venv\Scripts\python.exe'
$script:ComposeProject = 'rm27-simulator'

function Open-SimulatorLock {
    New-Item -ItemType Directory -Path $script:RuntimeRoot -Force | Out-Null
    try {
        return [IO.File]::Open((Join-Path $script:RuntimeRoot 'lifecycle.lock'),
            [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    } catch {
        throw 'Another simulator start/stop operation is active. Retry after it finishes.'
    }
}

function Read-SimulatorState {
    if (Test-Path -LiteralPath $script:StatePath) {
        $state = Get-Content -LiteralPath $script:StatePath -Encoding UTF8 -Raw | ConvertFrom-Json
        if ($state.version -ne 1 -or $state.root -ne $script:SimulatorRoot) {
            throw 'The simulator ownership record belongs to another workspace or version.'
        }
        return $state
    }
    return [pscustomobject]@{
        version = 1
        root = $script:SimulatorRoot
        processes = @()
        broker = $null
    }
}

function Write-SimulatorState($State) {
    # 同目录写完临时文件再替换，启停均由外层锁保护。
    $temporary = Join-Path $script:RuntimeRoot ('state-' + [guid]::NewGuid().ToString('N') + '.tmp')
    $json = $State | ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText($temporary, $json, [Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $temporary -Destination $script:StatePath -Force
}

function Assert-SimulatorEnvironment {
    if (-not (Test-Path -LiteralPath $script:VenvPython -PathType Leaf)) {
        throw 'Simulator environment missing. Run simulator/scripts/start.ps1 -Install first.'
    }
    & $script:VenvPython -m simulator.server.main --check
    if ($LASTEXITCODE -ne 0) { throw 'Simulator dependency/asset check failed.' }
}

function Assert-TcpPortFree([int]$Port, [string]$Purpose) {
    $listener = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, $Port)
    try { $listener.Start() }
    catch { throw "$Purpose port $Port is occupied. Choose another port or stop its owner yourself." }
    finally { $listener.Stop() }
}

function Get-SimulatorHealth([int]$Port) {
    try { return Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 2 }
    catch { return $null }
}

. (Join-Path $PSScriptRoot 'process.ps1')
. (Join-Path $PSScriptRoot 'broker.ps1')
