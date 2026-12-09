#!/usr/bin/env bash
# 拉取线上 demo.db 的一致性快照到本地，供 Navicat / DBeaver 只读查看。
#
# 用法（在 Git Bash 里执行）：
#   bash backend/tools/pull_online_snapshot.sh
# 不想用 Git Bash 的话，Windows 下可改用同目录的 pull_online_snapshot.ps1（PowerShell）。
#
# 说明：
#   - 线上是 SQLite 单文件，不能在 Navicat 里用 SSH 隧道直连，
#     只能先做快照再拉到本地打开；快照是某一时刻的副本，改了不会同步回线上。
#   - 使用 sqlite3 的 backup API 生成快照，避免直接 scp 正在写入的库导致不一致。
#   - 输出固定为 demo_online_latest.db：Navicat 只需连接一次，之后重复执行本脚本
#     再刷新连接即可；带 --history 时额外保留一份时间戳副本。

set -euo pipefail

SSH_KEY="/c/Users/那年夏天/.ssh/id_ed25519"
KNOWN_HOSTS="C:/Users/那年夏天/.ssh/known_hosts"
HOST="deploy@8.148.72.215"
REMOTE_DIR="/opt/pdflearning"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${SCRIPT_DIR}/../demo_online_latest.db"
# Navicat 老版本打不开含中文的路径，额外镜像一份到纯英文目录
MIRROR_DIR="${MIRROR_DIR:-/e/pdfdb}"
MIRROR="${MIRROR_DIR}/demo_online_latest.db"

echo "[1/2] 线上生成一致性快照..."
ssh -i "$SSH_KEY" -o UserKnownHostsFile="$KNOWN_HOSTS" "$HOST" \
  "cd ${REMOTE_DIR} && python3 -c \"import sqlite3
s = sqlite3.connect('demo.db')
d = sqlite3.connect('/tmp/online_snapshot.db')
s.backup(d)
d.close(); s.close()
print('snapshot ok')\""

echo "[2/2] 下载到本地..."
TMP="${DEST}.tmp"
scp -i "$SSH_KEY" -o UserKnownHostsFile="$KNOWN_HOSTS" \
  "$HOST:/tmp/online_snapshot.db" "$TMP"

# 先写临时文件再替换：Navicat 正打开旧文件时，先提示而不是破坏旧快照
if ! mv -f "$TMP" "$DEST" 2>/dev/null; then
  echo "[warn] 覆盖失败：Navicat 可能正在使用 ${DEST}"
  echo "       请在 Navicat 中断开该连接后重试。临时文件保留在 ${TMP}"
  exit 1
fi

if [ "${1:-}" = "--history" ]; then
  cp "$DEST" "${SCRIPT_DIR}/../demo_online_$(date +%Y%m%d_%H%M%S).db"
fi

# 镜像到纯英文路径，供 Navicat 直接打开（规避中文路径无法打开的问题）
mkdir -p "$MIRROR_DIR"
if cp -f "$DEST" "$MIRROR" 2>/dev/null; then
  echo "镜像: ${MIRROR}  （Navicat 请连这个路径）"
else
  echo "[warn] 无法写入镜像 ${MIRROR}，请先在 Navicat 中断开该连接"
fi

echo "完成: $DEST"
echo "Navicat 连接已指向该路径的话，直接刷新即可看到最新数据。"

