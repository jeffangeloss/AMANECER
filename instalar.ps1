# Instala lo necesario en Windows. Uso: powershell -ExecutionPolicy Bypass -File .\instalar.ps1
Set-Location -LiteralPath $PSScriptRoot
# "python" puede ser el alias de la Microsoft Store, que existe pero no instala nada
$ok = $false
if (Get-Command python -ErrorAction SilentlyContinue) {
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
    $ok = ($LASTEXITCODE -eq 0)
}
if (-not $ok) {
    Write-Host "Falta Python 3.10 o superior. Instalalo desde https://www.python.org/downloads/ (no el de la Microsoft Store), marca 'Add python.exe to PATH', abre una terminal nueva y vuelve a correr este script."
    exit 1
}
python -m pip install --upgrade -r requirements.txt
if ($LASTEXITCODE -ne 0) {
    Write-Host "Fallo la instalacion de las librerias. Revisa la conexion y vuelve a correr este script."
    exit 1
}
$chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
            "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
            "$env:LocalAppData\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ }
if (-not $chrome) {
    Write-Host "Falta Google Chrome: instalalo desde https://www.google.com/chrome/ antes de usar bb-todo."
    exit 1
}
Write-Host "`nListo. Ahora corre: powershell -ExecutionPolicy Bypass -File .\bb-todo.ps1"
