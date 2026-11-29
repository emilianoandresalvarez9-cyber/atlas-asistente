# Instalador de Atlas para Windows. Uso: doble clic en instalar.bat
$ErrorActionPreference = "Continue"  # los errores se revisan con $LASTEXITCODE
Set-Location $PSScriptRoot

function Fallo($mensaje) {
    Write-Host ""
    Write-Host "ERROR: $mensaje" -ForegroundColor Red
    Write-Host "Mandale una foto de esta ventana a Claude para que lo revise."
    exit 1
}

Write-Host "== Instalando Atlas ==" -ForegroundColor Cyan

# 1. Python: se busca una version compatible (3.10 a 3.13)
$version = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    foreach ($v in @("3.12", "3.13", "3.11", "3.10")) {
        & py "-$v" -c "import sys" 2>$null
        if ($LASTEXITCODE -eq 0) { $version = $v; break }
    }
}
if (-not $version) {
    Write-Host "No encontre Python 3.10-3.13. Instalando Python 3.12 con winget..." -ForegroundColor Yellow
    winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) { Fallo "No pude instalar Python. Instalalo desde https://www.python.org/downloads/ (marca 'Add to PATH') y volve a correr instalar.bat." }
    Write-Host "Python instalado. Cerra esta ventana y volve a ejecutar instalar.bat" -ForegroundColor Yellow
    exit 0
}
Write-Host "Usando Python $version"

# 2. Entorno virtual y librerias
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    & py "-$version" -m venv .venv
    if ($LASTEXITCODE -ne 0) { Fallo "No pude crear el entorno virtual." }
}
& .\.venv\Scripts\python.exe -m pip install --upgrade pip --quiet
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fallo "No pude instalar las librerias (revisa tu conexion a internet)." }

# 3. Modelo de voz local para la palabra de activacion (unos 40 MB)
if (-not (Get-ChildItem modelos -Directory -Filter "vosk-model-*" -ErrorAction SilentlyContinue)) {
    New-Item -ItemType Directory -Force modelos | Out-Null
    Write-Host "Descargando el modelo de reconocimiento de voz en espanol..."
    $ProgressPreference = "SilentlyContinue"  # acelera mucho la descarga en PowerShell 5
    try {
        Invoke-WebRequest "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip" -OutFile "modelos\vosk.zip" -UseBasicParsing
        Expand-Archive "modelos\vosk.zip" -DestinationPath modelos -Force
        Remove-Item "modelos\vosk.zip"
    } catch {
        Fallo "No pude descargar el modelo de voz: $_"
    }
}

# 4. Archivo de configuracion
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Cree el archivo .env. Completa tu GEMINI_API_KEY (y Telegram si queres) y guardalo." -ForegroundColor Yellow
    Start-Process notepad ".env" -Wait
}

# 5. Prueba rapida
& .\.venv\Scripts\python.exe -m atlas.diagnostico

Write-Host ""
Write-Host "Listo. Para arrancar a Atlas: doble clic en iniciar.bat" -ForegroundColor Green
