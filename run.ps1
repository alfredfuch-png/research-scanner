# 本地启动行业及竞品扫描
$env:PORT = "17890"
Set-Location $PSScriptRoot
Write-Host "启动服务: http://127.0.0.1:$env:PORT"
python app.py
