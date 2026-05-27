# 后台启动服务（供计划任务 / 开机自启使用）
$ProjectDir = $PSScriptRoot
Set-Location $ProjectDir

$env:PORT = "17890"
$LogDir = Join-Path $ProjectDir "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$LogFile = Join-Path $LogDir "server.log"

# 若已在运行则跳过
try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:$env:PORT/api/health" -UseBasicParsing -TimeoutSec 3
    if ($r.StatusCode -eq 200) {
        Add-Content $LogFile "[$(Get-Date -Format o)] 服务已在端口 $env:PORT 运行，跳过启动"
        exit 0
    }
} catch {}

$Python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $Python) {
    Add-Content $LogFile "[$(Get-Date -Format o)] 错误: 未找到 python"
    exit 1
}

Add-Content $LogFile "[$(Get-Date -Format o)] 启动服务 端口=$env:PORT"
Start-Process -FilePath $Python -ArgumentList "app.py" -WorkingDirectory $ProjectDir -WindowStyle Hidden `
    -RedirectStandardOutput $LogFile -RedirectStandardError $LogFile
