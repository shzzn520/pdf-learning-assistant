# 拉取线上 demo.db 的一致性快照到本地，供 Navicat / DBeaver 只读查看。
#
# 用法（PowerShell）：
#   powershell -ExecutionPolicy Bypass -File backend\tools\pull_online_snapshot.ps1
#   powershell -ExecutionPolicy Bypass -File backend\tools\pull_online_snapshot.ps1 -History
#
# 说明：
#   - 与 pull_online_snapshot.sh 功能等价，改用 Windows 自带 OpenSSH，无需 Git Bash。
#   - 输出固定为 backend/demo_online_latest.db，并镜像一份到 E:\pdfdb\demo_online_latest.db
#     （Navicat 老版本打不开含中文的路径）。

param(
    [switch]$History,
    [string]$MirrorDir = "E:\pdfdb"
)

$ErrorActionPreference = "Stop"

$SshKey     = Join-Path $env:USERPROFILE ".ssh\id_ed25519"
$KnownHosts = Join-Path $env:USERPROFILE ".ssh\known_hosts"
$SshHost    = "deploy@8.148.72.215"
$RemoteDir  = "/opt/pdflearning"

$ScriptDir  = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Split-Path -Parent $ScriptDir
$Dest       = Join-Path $BackendDir "demo_online_latest.db"
$Mirror     = Join-Path $MirrorDir "demo_online_latest.db"

$SshOpts = @("-i", $SshKey, "-o", "UserKnownHostsFile=$KnownHosts")

# 1) 生成一个纯 ASCII 的临时 python 脚本并上传执行，避免 ssh 命令行的引号嵌套问题
$PyPath = Join-Path $env:TEMP "make_snapshot.py"
@'
import sqlite3
src = sqlite3.connect('demo.db')
dst = sqlite3.connect('/tmp/online_snapshot.db')
src.backup(dst)
dst.close()
src.close()
print('snapshot ok')
'@ | Set-Content -Path $PyPath -Encoding ASCII

Write-Host "[1/3] 上传快照脚本到服务器..."
& scp @SshOpts $PyPath "${SshHost}:/tmp/make_snapshot.py"
if ($LASTEXITCODE -ne 0) { throw "scp 上传失败，请检查 SSH 密钥" }

Write-Host "[2/3] 线上生成一致性快照..."
& ssh @SshOpts $SshHost "cd $RemoteDir && python3 /tmp/make_snapshot.py"
if ($LASTEXITCODE -ne 0) { throw "线上生成快照失败" }

Write-Host "[3/3] 下载到本地..."
$Tmp = "$Dest.tmp"
& scp @SshOpts "${SshHost}:/tmp/online_snapshot.db" $Tmp
if ($LASTEXITCODE -ne 0) { throw "scp 下载失败" }

# 先落到临时文件再替换：Navicat 正打开旧文件时只提示，不破坏已有快照
try {
    Move-Item -LiteralPath $Tmp -Destination $Dest -Force
} catch {
    Write-Host "[warn] 覆盖失败：Navicat 可能正在使用 $Dest" -ForegroundColor Yellow
    Write-Host "       请在 Navicat 中断开该连接后重试。临时文件保留在 $Tmp"
    exit 1
}

if ($History) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    Copy-Item -LiteralPath $Dest -Destination (Join-Path $BackendDir "demo_online_$stamp.db")
}

if (-not (Test-Path $MirrorDir)) {
    New-Item -ItemType Directory -Path $MirrorDir -Force | Out-Null
}
try {
    Copy-Item -LiteralPath $Dest -Destination $Mirror -Force
    Write-Host "镜像: $Mirror  （Navicat 请连这个路径）"
} catch {
    Write-Host "[warn] 无法写入镜像 $Mirror，请先在 Navicat 中断开该连接" -ForegroundColor Yellow
}

Write-Host "完成: $Dest"
Write-Host "Navicat 连接已指向该路径的话，直接刷新即可看到最新数据。"
