# Hace que Atlas arranque solo al prender la computadora (se puede quitar borrando el acceso directo).
$inicio = [Environment]::GetFolderPath("Startup")
$acceso = (New-Object -ComObject WScript.Shell).CreateShortcut("$inicio\Atlas.lnk")
$acceso.TargetPath = "$PSScriptRoot\iniciar.bat"
$acceso.WorkingDirectory = $PSScriptRoot
$acceso.WindowStyle = 7  # minimizado
$acceso.Save()
Write-Host "Atlas va a arrancar solo con Windows. Para quitarlo, borrá Atlas en: $inicio" -ForegroundColor Green
