# 注册 Windows 开机自启任务（用户登录时启动行业及竞品扫描）
# 以管理员身份运行 PowerShell 后执行： .\install-autostart.ps1

$ErrorActionPreference = "Stop"
$ProjectDir = $PSScriptRoot
$Python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $Python) {
    throw "未找到 python，请先安装 Python 并加入 PATH"
}

$TaskName = "ResearchScan-AutoStart"
$RunScript = Join-Path $ProjectDir "run-background.ps1"

$Action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -File `"$RunScript`""

$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 5)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null

Write-Host "已注册开机自启任务: $TaskName"
Write-Host "启动脚本: $RunScript"
Write-Host "取消自启: Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
