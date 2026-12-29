$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$python=(conda env list --json | ConvertFrom-Json).envs | Where-Object { (Split-Path $_ -Leaf) -eq 'PyQt' } | Select-Object -First 1
if(!$python){throw "Missing PyQt conda environment"}
& "$python/python.exe" -m PyInstaller --noconfirm --onedir --windowed --name LabDeskStudio --icon LabDeskStudio.ico --add-data "LabDeskStudio.ico;." --add-data "hosts;." --add-data "board.json;." --collect-submodules pygments.lexers --hidden-import serial.tools.list_ports_windows studio.py
if($LASTEXITCODE){throw "Studio packaging failed"}
