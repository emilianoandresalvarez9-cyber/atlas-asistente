# Instalador de Atlas para Windows. Uso: clic derecho > "Ejecutar con PowerShell"
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "== Instalando Atlas ==" -ForegroundColor Cyan

# 1. Python
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "No encontré Python. Instalándolo con winget..." -ForegroundColor Yellow
    winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
    Write-Host "Cerrá esta ventana y volvé a ejecutar instalar.ps1" -ForegroundColor Yellow
    exit
}

# 2. Entorno virtual y librerías
if (-not (Test-Path ".venv")) { py -3 -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Modelo de voz local para la palabra de activación (unos 40 MB)
if (-not (Get-ChildItem modelos -Directory -Filter "vosk-model-*" -ErrorAction SilentlyContinue)) {
    New-Item -ItemType Directory -Force modelos | Out-Null
    Write-Host "Descargando el modelo de reconocimiento de voz en español..."
    Invoke-WebRequest "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip" -OutFile "modelos\vosk.zip"
    Expand-Archive "modelos\vosk.zip" -DestinationPath modelos -Force
    Remove-Item "modelos\vosk.zip"
}

# 4. Archivo de configuración
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Creé el archivo .env. Completá tu GEMINI_API_KEY (y Telegram si querés) y guardalo." -ForegroundColor Yellow
    notepad .env
}

Write-Host ""
Write-Host "Listo. Para arrancar a Atlas: doble clic en iniciar.bat" -ForegroundColor Green
