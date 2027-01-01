#!/usr/bin/env bash
# Onion Post 备份脚本：SQLite 在线备份 + 压缩数据/密钥/附件
set -euo pipefail
BASE="$(cd "$(dirname "$0")" && pwd)"
DEST="${1:-$HOME/onion-backups}"
TS="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$DEST"
chmod 700 "$DEST"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cd "$BASE"
HAS_DB=0
if [ -f "$BASE/mail.db" ]; then
  python3 - "$BASE/mail.db" "$TMP/mail.db" <<'PY'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
dst.close()
src.close()
PY
  HAS_DB=1
else
  echo "警告: 未找到 mail.db，备份将不包含邮件数据库" >&2
fi
ITEMS=()
for x in attachments hs session.key relays.json peers.json config.env admin.txt fed \
         torrc torrc.snowflake.bak torrc.lanbridge.bak \
         mail.py mailproto.py fedcrypto.py admin_cli.py \
         start.sh watchdog.sh netmode.sh backup.sh restore.sh install-termux.sh; do
  [ -e "$BASE/$x" ] && ITEMS+=("$x")
done
if [ "$HAS_DB" = "0" ] && [ "${#ITEMS[@]}" = "0" ]; then
  echo "错误: 没有可备份的文件" >&2
  exit 1
fi
OUT="$DEST/onionpost-$TS.tar.gz"
if [ "$HAS_DB" = "1" ] && [ "${#ITEMS[@]}" -gt 0 ]; then
  tar czf "$OUT" -C "$TMP" mail.db -C "$BASE" "${ITEMS[@]}"
elif [ "$HAS_DB" = "1" ]; then
  tar czf "$OUT" -C "$TMP" mail.db
else
  tar czf "$OUT" -C "$BASE" "${ITEMS[@]}"
fi
chmod 600 "$OUT"
echo "$OUT"
# 只保留最近 10 份
ls -1t "$DEST"/onionpost-*.tar.gz 2>/dev/null | tail -n +11 | xargs -r rm -f
