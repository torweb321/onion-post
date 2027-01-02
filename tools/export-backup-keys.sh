#!/usr/bin/env bash
# 导出 Onion Post 备份私钥到离线介质目录（如 U 盘或密码管理器导入目录）。
# 默认只复制，不删除本机私钥；确认离线副本可用后再手动删除或使用 --remove-local。
set -euo pipefail

BASE="$(cd "$(dirname "$0")/.." && pwd)"
SRC_DIR="${ONIONPOST_BACKUP_KEY_DIR:-$HOME/.config/onionpost-backup}"
REMOVE_LOCAL=0
DEST=""
for arg in "$@"; do
  case "$arg" in
    --remove-local) REMOVE_LOCAL=1 ;;
    -h|--help)
      echo "用法: $0 <离线目录> [--remove-local]"
      echo "导出 age.key / age.pub / keys.age.key / keys.age.pub、SHA256SUMS 和恢复说明。"
      echo "--remove-local: 校验导出目录后删除本机私钥（请先确认已复制到离线介质）。"
      exit 0 ;;
    -*) echo "未知参数: $arg" >&2; exit 2 ;;
    *) [ -z "$DEST" ] || { echo "只能指定一个输出目录" >&2; exit 2; }; DEST="$arg" ;;
  esac
done
if [ -z "$DEST" ]; then
  echo "用法: $0 <离线目录> [--remove-local]" >&2
  exit 2
fi

DEST_ABS="$(realpath -m "$DEST")"
BASE_ABS="$(realpath -m "$BASE")"
SRC_ABS="$(realpath -m "$SRC_DIR")"
case "$DEST_ABS/" in
  "$BASE_ABS/"*) echo "错误: 不要把备份私钥导出到源码或节点目录内" >&2; exit 1 ;;
  "$SRC_ABS/"*) echo "错误: 导出目录不能是密钥来源目录本身" >&2; exit 1 ;;
esac

for f in age.key age.pub keys.age.key keys.age.pub; do
  if [ ! -s "$SRC_DIR/$f" ]; then
    echo "错误: 缺少 $SRC_DIR/$f" >&2
    exit 1
  fi
done

umask 077
mkdir -p "$DEST_ABS"
chmod 700 "$DEST_ABS"
for f in age.key age.pub keys.age.key keys.age.pub; do
  cp "$SRC_DIR/$f" "$DEST_ABS/$f"
  chmod 600 "$DEST_ABS/$f"
done

cat > "$DEST_ABS/README.txt" <<'EOF'
Onion Post backup keys / 洋葱驿站备份密钥

Files:
- age.key / age.pub: data backup private/public key (onionpost-data-*.tar.gz.age)
- keys.age.key / keys.age.pub: node keys/config backup private/public key (onionpost-keys-*.tar.gz.age)
- SHA256SUMS: verify this copy with: sha256sum -c SHA256SUMS

Keep this medium offline (USB drive, encrypted offline disk, or password manager).
Never commit these files or store them on the node or backup repository.

Restore / 恢复:
  age -d -i /path/to/age.key backups/onionpost-data-latest.tar.gz.age > data.tar.gz
  age -d -i /path/to/keys.age.key backups/onionpost-keys-latest.tar.gz.age > keys.tar.gz
  mkdir restore && tar xzf data.tar.gz -C restore && tar xzf keys.tar.gz -C restore
  tar czf onionpost-restore.tar.gz -C restore .
  bash restore.sh onionpost-restore.tar.gz --force

Losing these private keys makes encrypted backups unrecoverable.
EOF
chmod 600 "$DEST_ABS/README.txt"

(
  cd "$DEST_ABS"
  sha256sum age.key age.pub keys.age.key keys.age.pub > SHA256SUMS
  chmod 600 SHA256SUMS
  sha256sum -c SHA256SUMS >/dev/null
)

echo "已导出备份密钥到: $DEST_ABS"
echo "请将整个目录复制到离线介质并校验 SHA256SUMS，不要把私钥留在节点上。"
if [ "$REMOVE_LOCAL" = "1" ]; then
  rm -f "$SRC_DIR/age.key" "$SRC_DIR/keys.age.key"
  echo "已删除本机私钥: $SRC_DIR/age.key $SRC_DIR/keys.age.key"
  echo "请确保离线介质已安全弹出；公钥文件和 backup-recipient.txt 仍保留在本机。"
else
  echo "确认离线副本可用后，可删除本机私钥或重新运行: $0 $DEST_ABS --remove-local"
fi
