param([Parameter(Position=0)][string]$Action = 'status', [switch]$Open)

$ErrorActionPreference = 'Stop'
$base    = 'E:\AI\PolyStrata\terminal'
$python  = Join-Path $base '.venv\Scripts\python.exe'
$server  = Join-Path $base 'serve\server.py'
$config  = Join-Path $base 'strata-inkling-ud-q3_k_xl.json'
$port    = 8080
$settings = Join-Path $env:APPDATA 'PolyStrata-Control\settings.json'
try {
    if (Test-Path $settings) {
        $p = [int]((Get-Content -Raw -Encoding UTF8 $settings | ConvertFrom-Json).port)
        if ($p -ge 1024 -and $p -le 65535) { $port = $p }
    }
} catch {}
$url     = "http://127.0.0.1:$port/v1/models"
$monitor = "http://127.0.0.1:$port/"
$apiKey  = ''
try { $apiKey = (Get-Content -Raw -Encoding UTF8 $config | ConvertFrom-Json).api_key } catch {}
$headers = @{}
if ($apiKey) { $headers['Authorization'] = "Bearer $apiKey" }

function Test-Ready {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 2 -Headers $headers
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

function Stop-Poly {
    $procs = Get-CimInstance Win32_Process | Where-Object {
        ($_.Name -eq 'strata-poly.exe') -or
        ($_.Name -eq 'python.exe' -and $_.CommandLine -like '*PolyStrata*serve*server.py*')
    }
    foreach ($p in $procs) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    if ($procs) { Write-Host "Stopped PolyStrata ($($procs.Count) process(es))." }
    else { Write-Host "PolyStrata is not running." }
}

switch ($Action.ToLower()) {
    'start' {
        if (Test-Ready) {
            Write-Host "PolyStrata is already running: $monitor"
        } else {
            Write-Host "Starting PolyStrata (Inkling 2 Mini)..."
            Start-Process -FilePath $python -ArgumentList @("`"$server`"", '--engine', 'strata', '--config', "`"$config`"", '--port', "$port") -WorkingDirectory $base -WindowStyle Minimized
            $ok = $false
            for ($i = 0; $i -lt 180; $i += 3) {
                Start-Sleep -Seconds 3
                if (Test-Ready) { $ok = $true; break }
                if ($i % 15 -eq 0) { Write-Host "  loading... ($i s)" }
            }
            if ($ok) {
                Write-Host "Ready: API http://127.0.0.1:$port/v1  |  Monitor: $monitor"
                $hostCfg = ''
                try { $hostCfg = (Get-Content -Raw -Encoding UTF8 $config | ConvertFrom-Json).host } catch {}
                if ($hostCfg -eq '0.0.0.0') {
                    Write-Host "LAN:   API http://192.168.18.209:$port/v1  (Authorization: Bearer $apiKey)"
                    Write-Host "       Monitor http://192.168.18.209:$port/"
                }
            } else {
                Write-Host "Timed out waiting for the model. Check log: $base\strata-inkling-ud-q3_k_xl.log"
                exit 1
            }
        }
        if ($Open) { Start-Process $monitor }
    }
    'stop' { Stop-Poly }
    'restart' {
        Stop-Poly
        Start-Sleep -Seconds 2
        & $PSCommandPath start
    }
    default {
        if (Test-Ready) {
            Write-Host "PolyStrata is RUNNING. Monitor: $monitor"
            $gpu = & nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>$null
            if ($gpu) { Write-Host "GPU memory: $gpu" }
            $os = Get-CimInstance Win32_OperatingSystem
            Write-Host ("Free RAM: {0:N1} GB" -f ($os.FreePhysicalMemory / 1MB))
            try { (Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 3 -Headers $headers).Content } catch {}
        } else {
            Write-Host "PolyStrata is STOPPED."
        }
    }
}
