# LLM Inspector — Windows startup script
# Launches: HTTP server + token proxy + heartbeat + native toolbar
# Run: powershell -ExecutionPolicy Bypass -File startup_inspector.ps1

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $ScriptDir

# Find real Python — skip Store sandbox, Git/MinGW, Cygwin (no network/GUI on Windows)
$uvPy = "$env:APPDATA\uv\python\cpython-3.12.11-windows-x86_64-none\python.exe"
$candidates = @(
    $uvPy,
    (Get-Command python -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*WindowsApps*' -and $_.Source -notlike '*Git*' -and $_.Source -notlike '*msys*' -and $_.Source -notlike '*cygwin*' } | Select-Object -First 1).Source,
    (Get-Command python3 -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*WindowsApps*' -and $_.Source -notlike '*Git*' } | Select-Object -First 1).Source
)
$py = ($candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1)
if (-not $py) { $py = 'python' }  # fallback
Write-Output "Python: $py"

$config = Get-Content "inspector_config.json" -Raw | ConvertFrom-Json
$httpPort = if ($config.http_port) { $config.http_port } else { 8765 }
$proxyPort = if ($config.proxy_port) { $config.proxy_port } else { 11436 }
$ollamaPort = if ($config.ollama_port) { $config.ollama_port } else { 11434 }

# 1. HTTP server (for HTML dashboard - optional, native window is primary UI)
$alreadyHttp = netstat -ano 2>$null | Select-String ":$httpPort " | Select-String "LISTENING"
if (-not $alreadyHttp) {
    Start-Process $py -ArgumentList "inspector_server.py", "$httpPort" -WindowStyle Hidden
    Write-Output "HTTP server on :$httpPort"
} else {
    Write-Output "HTTP server already on :$httpPort"
}

# 2. Token proxy (intercepts Ollama API)
Start-Process $py -ArgumentList "llm_inspector_proxy.py", "--port", "$proxyPort", "--ollama", "$ollamaPort" -WindowStyle Hidden
Write-Output "Token proxy on :$proxyPort -> Ollama :$ollamaPort"

# 3. Heartbeat tracker
Start-Process $py -ArgumentList "llm_inspector_tracker.py" -WindowStyle Hidden
Write-Output "Heartbeat started"

# 4. Native always-on-top toolbar window (tkinter, no browser needed)
Start-Process $py -ArgumentList "llm_inspector_window.py" -WindowStyle Normal
Write-Output "Native toolbar started (always-on-top, right-click to close)"

Pop-Location
Write-Output ""
Write-Output "LLM Inspector is running."
Write-Output "  Proxy:   http://localhost:$proxyPort (use this instead of :$ollamaPort)"
Write-Output "  Dashboard: http://localhost:$httpPort/llm_inspector.html (optional)"
