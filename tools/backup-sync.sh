#!/usr/bin/env bash
# Onion Post 电脑端备份同步：从手机 ADB 拉取 age 加密备份并推送到私有备份仓库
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

PHONE_BACKUP="${PHONE_BACKUP:-/sdcard/onion-backups/onionpost-latest.tar.gz.age}"
REPO="${MAILSBACK_REPO:-$HOME/mailsback}"
REMOTE="${MAILSBACK_URL:-https://github.com/torweb321/mailsback.git}"
AGE_KEY="${BACKUP_AGE_KEY:-$HOME/.config/onionpost-backup/age.key}"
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
ENC="$TMP/onionpost-latest.tar.gz.age"

if ! "$ADB" -s "$DEV" pull "$PHONE_BACKUP" "$ENC" >/dev/null 2>&1; then
  echo "$(date '+%F %T') no encrypted backup on phone yet"
  exit 0
fi
if [ ! -s "$ENC" ]; then
  echo "$(date '+%F %T') pulled empty backup; skipping"
  exit 1
fi
if ! LC_ALL=C head -n 1 "$ENC" | grep -qx 'age-encryption.org/v1'; then
  echo "$(date '+%F %T') pulled file is not an age-encrypted backup; refusing to upload"
  exit 1
fi
if [ -n "$AGE_BIN" ] && [ -x "$AGE_BIN" ] && [ -f "$AGE_KEY" ]; then
  if ! "$AGE_BIN" -d -i "$AGE_KEY" "$ENC" | tar tzf - >/dev/null 2>&1; then
    echo "$(date '+%F %T') backup decrypt/archive verification failed"
    exit 1
  fi
fi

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
if [ -f "$REPO/backups/onionpost-latest.tar.gz.age" ] && cmp -s "$ENC" "$REPO/backups/onionpost-latest.tar.gz.age"; then
  echo "$(date '+%F %T') backup unchanged"
  exit 0
fi
cp "$ENC" "$REPO/backups/onionpost-latest.tar.gz.age"
chmod 600 "$REPO/backups/onionpost-latest.tar.gz.age"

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
if [ ! -f "$REPO/README.md" ]; then
  cat > "$REPO/README.md" <<'EOF'
# Onion Post encrypted backups

This private repository stores only client-side age-encrypted backups of the Onion Post node.
Never commit unencrypted backups, private keys, tokens, or node configuration.

- Latest backup: `backups/onionpost-latest.tar.gz.age`
- Decrypt (keep the age private key offline):
  `age -d -i /path/to/age.key backups/onionpost-latest.tar.gz.age > onionpost.tar.gz`
- Restore on a node checkout:
  `bash restore.sh onionpost.tar.gz --force`
EOF
fi
git add .gitignore README.md backups/onionpost-latest.tar.gz.age
if git diff --cached --quiet; then
  echo "$(date '+%F %T') backup unchanged"
  exit 0
fi
git commit -m "Update encrypted backup $(date -u '+%Y-%m-%dT%H:%M:%SZ')" >/dev/null
git push -u origin main >/dev/null 2>&1
echo "$(date '+%F %T') encrypted backup uploaded ($(wc -c < "$REPO/backups/onionpost-latest.tar.gz.age") bytes)"
