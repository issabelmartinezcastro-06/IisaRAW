# Crea "instalador\Instalar IisaRAW.exe".
# Necesita: .venv con rawpy, numpy, pillow y pyinstaller, e Inno Setup 6.
Set-Location $PSScriptRoot

# 1. Empaquetar la app con Python y sus librerias en dist\IisaRAW
& .venv\Scripts\python.exe -m PyInstaller app.pyw --name IisaRAW --windowed --noconfirm --clean `
    --icon icono.ico --add-data "icono.ico;." --add-data "fuentes;fuentes" `
    --copy-metadata rawpy --copy-metadata numpy --copy-metadata pillow
if ($LASTEXITCODE -ne 0) { throw "PyInstaller ha fallado" }

# 2. Meterlo en un asistente de instalacion
$iscc = @("$env:LOCALAPPDATA\Programs", ${env:ProgramFiles(x86)}, $env:ProgramFiles) |
    ForEach-Object { "$_\Inno Setup 6\ISCC.exe" } | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "No encuentro Inno Setup 6" }
& $iscc instalador.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup ha fallado" }
