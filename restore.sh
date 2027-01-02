#!/usr/bin/env bash
# Onion Post 恢复脚本：需要 --force 才执行；会先备份当前数据
set -euo pipefail
BASE="$(cd "$(dirname "$0")" && pwd)"
if [ "${1:-}" = "" ] || [ "${2:-}" != "--force" ]; then
  echo "用法: $0 <backup.tar.gz> --force"
  echo "加密备份需先用 age 解密数据/密钥两份并合并为 tar.gz。"
  echo "恢复前会自动备份当前数据，并短暂停止 mail.py。"
  exit 2
fi
ARC="$1"
[ -f "$ARC" ] || { echo "找不到备份文件: $ARC"; exit 1; }
cd "$BASE"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
tar xzf "$ARC" -C "$TMP"
[ -f "$TMP/mail.db" ] || { echo "备份里没有 mail.db"; exit 1; }
bash "$BASE/backup.sh" >/dev/null 2>&1 || true
if [ -f "$BASE/mail.pid" ]; then
  kill "$(cat "$BASE/mail.pid")" 2>/dev/null || true
  rm -f "$BASE/mail.pid"
  sleep 2
fi
if [ -f "$BASE/tor.pid" ]; then
  kill "$(cat "$BASE/tor.pid")" 2>/dev/null || true
  rm -f "$BASE/tor.pid"
  sleep 1
fi
cp -f "$TMP/mail.db" "$BASE/mail.db"
chmod 600 "$BASE/mail.db"
if [ -d "$TMP/attachments" ]; then
  rm -rf "$BASE/attachments"
  cp -a "$TMP/attachments" "$BASE/attachments"
fi
for x in hs fed session.key relays.json peers.json admin.txt config.env torrc torrc.snowflake.bak torrc.lanbridge.bak; do
  if [ -e "$TMP/$x" ]; then
    rm -rf "$BASE/$x"
    cp -a "$TMP/$x" "$BASE/$x"
  fi
done
if [ -f "$BASE/start.sh" ]; then
  bash "$BASE/start.sh" >/dev/null 2>&1 || true
fi
echo "恢复完成: $ARC"
