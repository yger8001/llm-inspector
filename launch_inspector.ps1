# LLM Inspector — launch only the native toolbar (assumes services already running)
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $ScriptDir

# Find real Python (skip Store sandbox, Git/MinGW/Cygwin)
$uvPy = "$env:APPDATA\uv\python\cpython-3.12.11-windows-x86_64-none\python.exe"
$candidates = @(
    $uvPy,
    (Get-Command python -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*WindowsApps*' -and $_.Source -notlike '*Git*' -and $_.Source -notlike '*msys*' -and $_.Source -notlike '*cygwin*' } | Select-Object -First 1).Source
)
$py = ($candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1)
if (-not $py) { $py = 'python' }

Start-Process $py -ArgumentList "llm_inspector_window.py"
Write-Output "Native toolbar launched"
Pop-Location
