#!/usr/bin/env bash
# 拉取线上 demo.db 的一致性快照到本地，供 Navicat / DBeaver 只读查看。
#
# 用法（在 Git Bash 里执行）：
#   bash backend/tools/pull_online_snapshot.sh
#
# 说明：
#   - 线上是 SQLite 单文件，不能在 Navicat 里用 SSH 隧道直连，
#     只能先做快照再拉到本地打开；快照是某一时刻的副本，改了不会同步回线上。
#   - 使用 sqlite3 的 backup API 生成快照，避免直接 scp 正在写入的库导致不一致。

set -euo pipefail

SSH_KEY="/c/Users/那年夏天/.ssh/id_ed25519"
KNOWN_HOSTS="C:/Users/那年夏天/.ssh/known_hosts"
HOST="deploy@8.148.72.215"
REMOTE_DIR="/opt/pdflearning"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${SCRIPT_DIR}/../demo_online_$(date +%Y%m%d_%H%M%S).db"

echo "[1/2] 线上生成一致性快照..."
ssh -i "$SSH_KEY" -o UserKnownHostsFile="$KNOWN_HOSTS" "$HOST" \
  "cd ${REMOTE_DIR} && python3 -c \"import sqlite3
s = sqlite3.connect('demo.db')
d = sqlite3.connect('/tmp/online_snapshot.db')
s.backup(d)
d.close(); s.close()
print('snapshot ok')\""

echo "[2/2] 下载到本地..."
scp -i "$SSH_KEY" -o UserKnownHostsFile="$KNOWN_HOSTS" \
  "$HOST:/tmp/online_snapshot.db" "$DEST"

echo "完成: $DEST"
echo "Navicat 里新建 SQLite 连接，数据库文件选择上面这个路径即可（只读快照）。"
