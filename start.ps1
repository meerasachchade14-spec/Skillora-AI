<#
.SYNOPSIS
    Starts Skillora AI (MongoDB check, Django backend on 127.0.0.1:8000, Vite frontend on localhost:5173).
.DESCRIPTION
    Run from the repository root:
        .\start.ps1
    Press Ctrl+C to cleanly stop both the frontend and backend servers.
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RootDir 'backend'
$FrontendDir = Join-Path $RootDir 'frontend'
$PythonExe = Join-Path $BackendDir 'venv\Scripts\python.exe'
$EnvFile = Join-Path $BackendDir '.env'

function Test-TcpPortListening {
    param(
        [string]$HostName,
        [int]$Port
    )
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($HostName, $Port, $null, $null)
        if ($async.AsyncWaitHandle.WaitOne(500)) {
            $client.EndConnect($async)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

Write-Host '=== Skillora AI Startup ===' -ForegroundColor Cyan

# 1. Verify backend environment and dependencies
if (-not (Test-Path $EnvFile)) {
    throw "Missing backend\.env. Copy backend\.env.example to backend\.env and configure your settings."
}
if (-not (Test-Path $PythonExe)) {
    throw "Missing Python virtual environment at $PythonExe. Create it with: cd backend; py -3 -m venv venv; .\venv\Scripts\Activate.ps1; pip install -r requirements.txt"
}
if (-not (Test-Path (Join-Path $FrontendDir 'node_modules'))) {
    Write-Host 'Installing frontend dependencies (npm ci)...' -ForegroundColor Yellow
    Push-Location $FrontendDir
    try { npm ci } finally { Pop-Location }
}

# 2. Ensure MongoDB is running
$mongoSvc = Get-Service -Name 'MongoDB' -ErrorAction SilentlyContinue
if ($mongoSvc -and $mongoSvc.Status -ne 'Running') {
    Write-Host 'Starting MongoDB Windows service...' -ForegroundColor Yellow
    Start-Service -Name 'MongoDB'
    Start-Sleep -Seconds 2
}

$mongoCheck = & $PythonExe -c "
import os, sys, pymongo
from dotenv import load_dotenv
load_dotenv(r'$EnvFile')
uri = os.getenv('MONGO_URI', 'mongodb://localhost:27017/')
try:
    client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=4000)
    client.admin.command('ping')
    print('MongoDB connected:', uri)
except Exception as exc:
    print('MongoDB connection failed:', exc, file=sys.stderr)
    sys.exit(1)
"
if ($LASTEXITCODE -ne 0) {
    throw 'MongoDB is not reachable. Start the MongoDB service or verify MONGO_URI in backend\.env.'
}
Write-Host $mongoCheck -ForegroundColor Green

# 3. Check for port collisions before starting
if (Test-TcpPortListening -HostName '127.0.0.1' -Port 8000) {
    throw 'Port 8000 is already in use by another process. Stop the conflicting server before starting Skillora AI.'
}
if ((Test-TcpPortListening -HostName '127.0.0.1' -Port 5173) -or (Test-TcpPortListening -HostName '::1' -Port 5173)) {
    throw 'Port 5173 is already in use by another process. Stop the conflicting server before starting Skillora AI.'
}

if ($CheckOnly) {
    Write-Host 'Preflight checks passed. Ready to start.' -ForegroundColor Green
    exit 0
}

$backendProc = $null
$frontendProc = $null

try {
    Write-Host 'Starting Django backend on http://127.0.0.1:8000 ...' -ForegroundColor Cyan
    $backendProc = Start-Process -FilePath $PythonExe `
        -ArgumentList 'manage.py', 'runserver', '127.0.0.1:8000' `
        -WorkingDirectory $BackendDir `
        -PassThru `
        -NoNewWindow

    # Wait for Django + MongoDB health endpoint
    $healthy = $false
    for ($i = 0; $i -lt 30; $i++) {
        if ($backendProc.HasExited) {
            throw "Django backend exited unexpectedly with code $($backendProc.ExitCode)."
        }
        try {
            $resp = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/health/' -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) {
                $healthy = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $healthy) {
        throw 'Django backend did not become healthy at http://127.0.0.1:8000/api/health/ within 30 seconds.'
    }
    Write-Host 'Backend API & MongoDB healthy at http://127.0.0.1:8000/api/health/' -ForegroundColor Green

    Write-Host 'Starting Vite frontend on http://localhost:5173 ...' -ForegroundColor Cyan
    $frontendProc = Start-Process -FilePath 'cmd.exe' `
        -ArgumentList '/c', 'npm', 'run', 'dev', '--', '--port', '5173', '--strictPort' `
        -WorkingDirectory $FrontendDir `
        -PassThru `
        -NoNewWindow

    Write-Host ''
    Write-Host 'Skillora AI is running:' -ForegroundColor Green
    Write-Host '  Frontend: http://localhost:5173'
    Write-Host '  Backend:  http://127.0.0.1:8000/api/'
    Write-Host 'Press Ctrl+C to stop both servers.' -ForegroundColor Yellow

    while (-not $backendProc.HasExited -and -not $frontendProc.HasExited) {
        Start-Sleep -Seconds 1
    }
} finally {
    Write-Host 'Stopping Skillora AI servers...' -ForegroundColor Yellow
    foreach ($proc in @($frontendProc, $backendProc)) {
        if ($proc -and -not $proc.HasExited) {
            & taskkill.exe /PID $proc.Id /T /F 2>$null | Out-Null
        }
    }
}
