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

# 1. Python: se busca una version compatible (3.10 a 3.13) y, si no hay, se instala sola
$compatible = "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)"

function Buscar-Python {
    # a) instalaciones normales en la carpeta del usuario o en Archivos de programa
    foreach ($v in @("312", "313", "311", "310")) {
        foreach ($base in @("$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles", "$env:LOCALAPPDATA\Python")) {
            foreach ($ruta in @("$base\Python$v\python.exe", "$base\pythoncore-$($v.Insert(1,'.'))-64\python.exe")) {
                if (Test-Path $ruta) {
                    & $ruta -c $compatible 2>$null | Out-Null
                    if ($LASTEXITCODE -eq 0) { return ,@($ruta) }
                }
            }
        }
    }
    # b) el lanzador "py"
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in @("3.12", "3.13", "3.11", "3.10")) {
            & py "-$v" -c $compatible 2>$null | Out-Null
            if ($LASTEXITCODE -eq 0) { return ,@("py", "-$v") }
        }
    }
    # c) "python" en el PATH (salvo el acceso directo a la Microsoft Store)
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notlike "*WindowsApps*") {
        & $cmd.Source -c $compatible 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { return ,@($cmd.Source) }
    }
    return $null
}

$py = Buscar-Python
if (-not $py) {
    Write-Host "No encontre Python compatible. Instalando Python 3.12 (puede tardar unos minutos)..." -ForegroundColor Yellow
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install -e --id Python.Python.3.12 --scope user --silent --accept-source-agreements --accept-package-agreements | Out-Host
        $py = Buscar-Python
    }
    if (-not $py) {
        Write-Host "Descargando el instalador oficial desde python.org..."
        $ProgressPreference = "SilentlyContinue"
        $instalador = "$env:TEMP\python-3.12-instalador.exe"
        try {
            Invoke-WebRequest "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" -OutFile $instalador -UseBasicParsing
        } catch { Fallo "No pude descargar Python: $_" }
        Start-Process $instalador -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_test=0" -Wait
        $py = Buscar-Python
    }
    if (-not $py) { Fallo "No pude instalar Python. Instalalo a mano desde https://www.python.org/downloads/release/python-31210/ (marca 'Add python.exe to PATH') y volve a correr instalar.bat." }
}
$pyExe = $py[0]
$pyArgs = @($py | Select-Object -Skip 1)
Write-Host "Usando Python: $($py -join ' ')"

# 2. Entorno virtual y librerias
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    if (Test-Path ".venv") { Remove-Item ".venv" -Recurse -Force }  # restos de un intento fallido
    & $pyExe @pyArgs -m venv .venv
    if (-not (Test-Path ".venv\Scripts\python.exe")) { Fallo "No pude crear el entorno virtual de Python." }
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
    if (-not $env:CI) {
        # El Bloc de notas de Windows 11 (con pestanas) no avisa cuando se cierra: se pregunta con Enter.
        Start-Process notepad ".env"
        Read-Host "Cuando hayas pegado la clave y guardado (Ctrl+S), volve aca y apreta Enter"
    }
}

# 5. Prueba rapida
& .\.venv\Scripts\python.exe -m atlas.diagnostico

Write-Host ""
Write-Host "Listo. Para arrancar a Atlas: doble clic en iniciar.bat" -ForegroundColor Green
