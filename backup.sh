#!/usr/bin/env bash
# Onion Post 备份脚本：SQLite 在线备份；数据与密钥分开，age 加密后落盘
set -euo pipefail
BASE="$(cd "$(dirname "$0")" && pwd)"
DEST="${1:-$HOME/onion-backups}"
TS="$(date +%Y%m%d-%H%M%S)"
umask 077
mkdir -p "$DEST"
chmod 700 "$DEST"
TMP="$(mktemp -d)"
chmod 700 "$TMP"
OUT_DATA=""
OUT_KEYS=""
cleanup() {
  rc=$?
  rm -rf "$TMP"
  if [ "$rc" -ne 0 ]; then
    [ -n "$OUT_DATA" ] && rm -f "$OUT_DATA"
    [ -n "$OUT_KEYS" ] && rm -f "$OUT_KEYS"
  fi
}
trap cleanup EXIT

AGE_BIN="${AGE_BIN:-$(command -v age 2>/dev/null || true)}"
if [ -z "$AGE_BIN" ] && [ -x /data/data/com.termux/files/usr/bin/age ]; then
  AGE_BIN=/data/data/com.termux/files/usr/bin/age
fi
if [ -z "$AGE_BIN" ] && [ -x "$HOME/.local/bin/age" ]; then
  AGE_BIN="$HOME/.local/bin/age"
fi
if [ -z "$AGE_BIN" ] || [ ! -x "$AGE_BIN" ]; then
  echo "错误: 找不到 age 命令，拒绝生成明文备份" >&2
  exit 1
fi

DATA_RECIPIENT_FILE="$BASE/backup-recipient.txt"
KEYS_RECIPIENT_FILE="$BASE/backup-keys-recipient.txt"
for f in "$DATA_RECIPIENT_FILE" "$KEYS_RECIPIENT_FILE"; do
  if [ ! -s "$f" ]; then
    echo "错误: 缺少备份公钥 $f，拒绝生成明文备份" >&2
    exit 1
  fi
done
DATA_RECIPIENT="$(tr -d '\r\n' < "$DATA_RECIPIENT_FILE")"
KEYS_RECIPIENT="$(tr -d '\r\n' < "$KEYS_RECIPIENT_FILE")"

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
  chmod 600 "$TMP/mail.db"
  HAS_DB=1
else
  echo "警告: 未找到 mail.db，备份将不包含邮件数据库" >&2
fi

DATA_ITEMS=()
for x in attachments mail.py mailproto.py fedcrypto.py admin_cli.py notify.py \
         start.sh watchdog.sh netmode.sh backup.sh restore.sh install-termux.sh; do
  [ -e "$BASE/$x" ] && DATA_ITEMS+=("$x")
done
if [ "$HAS_DB" = "0" ] && [ "${#DATA_ITEMS[@]}" = "0" ]; then
  echo "错误: 没有可备份的数据" >&2
  exit 1
fi

OUT_DATA="$DEST/onionpost-data-$TS.tar.gz.age"
if [ "$HAS_DB" = "1" ] && [ "${#DATA_ITEMS[@]}" -gt 0 ]; then
  tar czf - -C "$TMP" mail.db -C "$BASE" "${DATA_ITEMS[@]}" \
    | "$AGE_BIN" -r "$DATA_RECIPIENT" -o "$OUT_DATA"
elif [ "$HAS_DB" = "1" ]; then
  tar czf - -C "$TMP" mail.db | "$AGE_BIN" -r "$DATA_RECIPIENT" -o "$OUT_DATA"
else
  tar czf - -C "$BASE" "${DATA_ITEMS[@]}" | "$AGE_BIN" -r "$DATA_RECIPIENT" -o "$OUT_DATA"
fi
chmod 600 "$OUT_DATA"

KEY_ITEMS=()
for x in hs fed session.key config.env admin.txt torrc torrc.snowflake.bak \
         torrc.lanbridge.bak peers.json relays.json \
         backup-recipient.txt backup-keys-recipient.txt; do
  [ -e "$BASE/$x" ] && KEY_ITEMS+=("$x")
done
if [ "${#KEY_ITEMS[@]}" -gt 0 ]; then
  OUT_KEYS="$DEST/onionpost-keys-$TS.tar.gz.age"
  tar czf - -C "$BASE" "${KEY_ITEMS[@]}" \
    | "$AGE_BIN" -r "$KEYS_RECIPIENT" -o "$OUT_KEYS"
  chmod 600 "$OUT_KEYS"
else
  echo "警告: 未找到密钥/配置文件，未生成密钥备份" >&2
fi

ls -1t "$DEST"/onionpost-data-*.tar.gz.age 2>/dev/null | tail -n +11 | xargs -r rm -f
ls -1t "$DEST"/onionpost-keys-*.tar.gz.age 2>/dev/null | tail -n +11 | xargs -r rm -f

if [ -d /sdcard ] || [ -n "${BACKUP_PUBLISH_DIR:-}" ]; then
  PUB_DIR="${BACKUP_PUBLISH_DIR:-/sdcard/onion-backups}"
  if mkdir -p "$PUB_DIR" 2>/dev/null; then
    if [ -n "$OUT_DATA" ] && [ -f "$OUT_DATA" ]; then
      tmp="$PUB_DIR/.onionpost-data-latest.tmp"
      if cp "$OUT_DATA" "$tmp" && mv -f "$tmp" "$PUB_DIR/onionpost-data-latest.tar.gz.age"; then
        chmod 600 "$PUB_DIR/onionpost-data-latest.tar.gz.age" 2>/dev/null || true
      else
        echo "警告: 发布数据加密备份失败" >&2
      fi
    fi
    if [ -n "$OUT_KEYS" ] && [ -f "$OUT_KEYS" ]; then
      tmp="$PUB_DIR/.onionpost-keys-latest.tmp"
      if cp "$OUT_KEYS" "$tmp" && mv -f "$tmp" "$PUB_DIR/onionpost-keys-latest.tar.gz.age"; then
        chmod 600 "$PUB_DIR/onionpost-keys-latest.tar.gz.age" 2>/dev/null || true
      else
        echo "警告: 发布密钥加密备份失败" >&2
      fi
    fi
  else
    echo "警告: 无法写入发布目录 $PUB_DIR" >&2
  fi
fi

echo "$OUT_DATA"
[ -n "$OUT_KEYS" ] && echo "$OUT_KEYS"
