#!/usr/bin/env bash
# Onion Post 电脑端备份同步：从手机 ADB 拉取 age 加密的数据/密钥备份并推送到私有备份仓库
set -euo pipefail

BASE="$(cd "$(dirname "$0")/.." && pwd)"
ADB="${ADB:-$(command -v adb 2>/dev/null || true)}"
if [ -z "$ADB" ] && [ -x "$HOME/Android/platform-tools/adb" ]; then
  ADB="$HOME/Android/platform-tools/adb"
fi
if [ -z "$ADB" ] || [ ! -x "$ADB" ]; then
  echo "adb not found; skipping"
  exit 0
fi

DEV="${ANDROID_SERIAL:-}"
if [ -z "$DEV" ]; then
  DEV="$("$ADB" devices 2>/dev/null | awk 'NR > 1 && $2 == "device" { print $1; exit }')"
fi
if [ -z "$DEV" ]; then
  echo "no adb device; skipping"
  exit 0
fi

PHONE_DATA="${PHONE_DATA:-/sdcard/onion-backups/onionpost-data-latest.tar.gz.age}"
PHONE_KEYS="${PHONE_KEYS:-/sdcard/onion-backups/onionpost-keys-latest.tar.gz.age}"
REPO="${MAILSBACK_REPO:-$HOME/mailsback}"
REMOTE="${MAILSBACK_URL:-https://github.com/torweb321/mailsback.git}"
DATA_KEY="${BACKUP_DATA_KEY:-$HOME/.config/onionpost-backup/age.key}"
KEYS_KEY="${BACKUP_KEYS_KEY:-$HOME/.config/onionpost-backup/keys.age.key}"
AGE_BIN="${AGE_BIN:-$(command -v age 2>/dev/null || true)}"
if [ -z "$AGE_BIN" ] && [ -x "$HOME/.local/bin/age" ]; then
  AGE_BIN="$HOME/.local/bin/age"
fi

notify_fail() {
  if [ -f "$BASE/notify.py" ]; then
    python3 "$BASE/notify.py" --cooldown 1800 "备份同步失败" "$1" >/dev/null 2>&1 || true
  fi
}

TMP="$(mktemp -d)"
cleanup() {
  rc=$?
  rm -rf "$TMP"
  if [ "$rc" -ne 0 ]; then
    notify_fail "同步脚本异常退出（exit $rc），请检查 backup-sync.log"
  fi
}
trap cleanup EXIT

DATA_ENC="$TMP/onionpost-data-latest.tar.gz.age"
KEYS_ENC="$TMP/onionpost-keys-latest.tar.gz.age"
if ! "$ADB" -s "$DEV" pull "$PHONE_DATA" "$DATA_ENC" >/dev/null 2>&1 \
   || ! "$ADB" -s "$DEV" pull "$PHONE_KEYS" "$KEYS_ENC" >/dev/null 2>&1; then
  echo "$(date '+%F %T') split encrypted backups not found on phone yet"
  exit 0
fi

for pair in "data:$DATA_ENC:$DATA_KEY" "keys:$KEYS_ENC:$KEYS_KEY"; do
  label="${pair%%:*}"
  rest="${pair#*:}"
  file="${rest%%:*}"
  key="${rest#*:}"
  if [ ! -s "$file" ]; then
    echo "$(date '+%F %T') pulled empty $label backup; skipping"
    exit 1
  fi
  if ! LC_ALL=C head -n 1 "$file" | grep -qx 'age-encryption.org/v1'; then
    echo "$(date '+%F %T') $label file is not an age-encrypted backup; refusing to upload"
    exit 1
  fi
  if [ -n "$AGE_BIN" ] && [ -x "$AGE_BIN" ] && [ -f "$key" ]; then
    if ! "$AGE_BIN" -d -i "$key" "$file" | tar tzf - >/dev/null 2>&1; then
      echo "$(date '+%F %T') $label backup decrypt/archive verification failed"
      exit 1
    fi
  fi
done

export GIT_TERMINAL_PROMPT=0

if [ ! -d "$REPO/.git" ]; then
  mkdir -p "$(dirname "$REPO")"
  git clone "$REMOTE" "$REPO" >/dev/null 2>&1
fi
cd "$REPO"
if git rev-parse --verify HEAD >/dev/null 2>&1; then
  git fetch origin main >/dev/null 2>&1 || true
  if git rev-parse --verify origin/main >/dev/null 2>&1; then
    git merge --ff-only origin/main >/dev/null 2>&1 || { echo "backup repo diverged from origin/main"; exit 1; }
  fi
else
  git checkout -B main >/dev/null 2>&1
fi

mkdir -p "$REPO/backups"
DATA_OUT="$REPO/backups/onionpost-data-latest.tar.gz.age"
KEYS_OUT="$REPO/backups/onionpost-keys-latest.tar.gz.age"
if [ -f "$DATA_OUT" ] && [ -f "$KEYS_OUT" ] \
   && cmp -s "$DATA_ENC" "$DATA_OUT" && cmp -s "$KEYS_ENC" "$KEYS_OUT" \
   && [ ! -f "$REPO/backups/onionpost-latest.tar.gz.age" ]; then
  echo "$(date '+%F %T') backups unchanged"
  exit 0
fi
cp "$DATA_ENC" "$DATA_OUT"
cp "$KEYS_ENC" "$KEYS_OUT"
chmod 600 "$DATA_OUT" "$KEYS_OUT"
rm -f "$REPO/backups/onionpost-latest.tar.gz.age"

if [ ! -f "$REPO/.gitignore" ]; then
  cat > "$REPO/.gitignore" <<'EOF'
# Only client-side age-encrypted backups belong in this repository.
*.tar.gz
*.tar
*.db
*.key
*.env
*.log
*.txt
*.bak*
hs/
fed/
attachments/
session.key
admin.txt
config.env
peers.json
relays.json
torrc*
mail.py
EOF
fi
cat > "$REPO/README.md" <<'EOF'
# Onion Post encrypted backups

This private repository stores only client-side age-encrypted backups of the Onion Post node.
Data and node/application secrets are encrypted to separate age keys.
Never commit unencrypted backups, private keys, tokens, or node configuration.

- Latest data backup: `backups/onionpost-data-latest.tar.gz.age`
- Latest keys/config backup: `backups/onionpost-keys-latest.tar.gz.age`
- Decrypt (keep both age private keys offline):
  `age -d -i /path/to/data.age.key backups/onionpost-data-latest.tar.gz.age > data.tar.gz`
  `age -d -i /path/to/keys.age.key backups/onionpost-keys-latest.tar.gz.age > keys.tar.gz`
- Combine and restore on a node checkout:
  `mkdir restore && tar xzf data.tar.gz -C restore && tar xzf keys.tar.gz -C restore`
  `tar czf onionpost-restore.tar.gz -C restore .`
  `bash restore.sh onionpost-restore.tar.gz --force`
EOF
git add -A backups .gitignore README.md
if git diff --cached --quiet; then
  echo "$(date '+%F %T') backups unchanged"
  exit 0
fi
git commit -m "Update encrypted backups $(date -u '+%Y-%m-%dT%H:%M:%SZ')" >/dev/null
git push -u origin main >/dev/null 2>&1
echo "$(date '+%F %T') encrypted data+keys backups uploaded ($(wc -c < "$DATA_OUT") + $(wc -c < "$KEYS_OUT") bytes)"
