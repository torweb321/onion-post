#!/usr/bin/env bash
# Onion Post（洋葱驿站）一键卸载脚本（Termux / Linux / macOS）
# 用法: bash uninstall.sh [选项]
#   -y, --yes             不再询问，直接卸载
#   --keep-data           保留邮件数据（mail.db*、attachments/、oneshots/），删除配置与密钥
#   --keep-keys           保留密钥、配置与邮件数据（只停止服务并清理日志/缓存/pid，便于稍后重新启动）
#   --no-backup           不自动创建卸载前备份
#   --purge-backups       删除 ~/onion-backups 下所有 onionpost-*.tar.gz* 备份（不自动新建备份）
#   --keep-boot           保留 Termux:Boot 开机自启脚本
#   --remove-boot         强制删除 ~/.termux/boot/onionpost.sh（即使不是指向本目录）
#   --remove-cron         删除用户 crontab 中引用本目录 start.sh 的启动项
#   --no-unannounce       不向种子目录发送节点下架请求
#   --dry-run             只显示将要执行的操作，不做任何修改
#   -h, --help            显示本帮助
set -u

BASE="$(cd "$(dirname "$0")" && pwd)"
BASE_REAL="$(cd "$BASE" && pwd -P 2>/dev/null || printf '%s' "$BASE")"
cd "$BASE" || exit 1

usage() {
  cat <<'EOF'
Onion Post（洋葱驿站）一键卸载脚本（Termux / Linux / macOS）
用法: bash uninstall.sh [选项]
  -y, --yes             不再询问，直接卸载
  --keep-data           保留邮件数据（mail.db*、attachments/、oneshots/），删除配置与密钥
  --keep-keys           保留密钥、配置与邮件数据（只停止服务并清理日志/缓存/pid，便于稍后重新启动）
  --no-backup           不自动创建卸载前备份
  --purge-backups       删除 ~/onion-backups 下所有 onionpost-*.tar.gz* 备份（不自动新建备份）
  --keep-boot           保留 Termux:Boot 开机自启脚本
  --remove-boot         强制删除 ~/.termux/boot/onionpost.sh（即使不是指向本目录）
  --remove-cron         删除用户 crontab 中引用本目录 start.sh 的启动项
  --no-unannounce       不向种子目录发送节点下架请求
  --dry-run             只显示将要执行的操作，不做任何修改
  -h, --help            显示本帮助
说明: 默认会先创建卸载前备份，再停止服务、向种子目录发送签名下架请求（非种子节点）、
清理运行时配置/密钥/数据/日志与 Termux:Boot 自启；源码、文档、.git 与已有备份不会被删除。
EOF
}

ASSUME_YES=0
KEEP_DATA=0
KEEP_KEYS=0
NO_BACKUP=0
PURGE_BACKUPS=0
KEEP_BOOT=0
REMOVE_BOOT=0
REMOVE_CRON=0
NO_UNANNOUNCE=0
DRY_RUN=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    -y|--yes) ASSUME_YES=1; shift ;;
    --keep-data) KEEP_DATA=1; shift ;;
    --keep-keys) KEEP_KEYS=1; shift ;;
    --no-backup) NO_BACKUP=1; shift ;;
    --purge-backups) PURGE_BACKUPS=1; shift ;;
    --keep-boot) KEEP_BOOT=1; shift ;;
    --remove-boot) REMOVE_BOOT=1; shift ;;
    --remove-cron) REMOVE_CRON=1; shift ;;
    --no-unannounce) NO_UNANNOUNCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [ "$PURGE_BACKUPS" = "1" ]; then
  NO_BACKUP=1
fi

TERMUX=0
if [ -d /data/data/com.termux/files/usr ] || [ "${PREFIX:-}" = "/data/data/com.termux/files/usr" ]; then
  TERMUX=1
fi

BACKUP_DIR="$HOME/onion-backups"
BOOT_FILE="$HOME/.termux/boot/onionpost.sh"
BACKUP_ARCHIVE=""
UNANNOUNCE_STATUS=""
REMOVED_COUNT=0

cfg_get() {
  local k="$1" def="${2:-}" v=""
  if [ -f "$BASE/config.env" ]; then
    v="$(grep -E "^${k}=" "$BASE/config.env" 2>/dev/null | tail -n 1 | cut -d= -f2- | tr -d '\r')"
    v="${v%\"}"; v="${v#\"}"; v="${v%\'}"; v="${v#\'}"
  fi
  if [ -n "$v" ]; then printf '%s' "$v"; else printf '%s' "$def"; fi
}

FED_DIRECTORY_VAL="$(cfg_get FED_DIRECTORY '0')"
FED_SEED_VAL="$(cfg_get FED_SEED_NODES '')"
FED_ANNOUNCE_VAL="$(cfg_get FED_ANNOUNCE '')"
if [ -z "$FED_ANNOUNCE_VAL" ]; then
  if [ -n "$FED_SEED_VAL" ]; then FED_ANNOUNCE_VAL=1; else FED_ANNOUNCE_VAL=0; fi
fi

pid_alive() {
  local pid="$1" st=""
  kill -0 "$pid" 2>/dev/null || return 1
  if [ -r "/proc/$pid/stat" ]; then
    st="$(sed -n 's/^[^)]*) \([A-Za-z]\).*/\1/p' "/proc/$pid/stat" 2>/dev/null || true)"
    [ "$st" = "Z" ] && return 1
  else
    st="$(ps -p "$pid" -o stat= 2>/dev/null | tr -d ' ' | head -c 1)"
    [ "$st" = "Z" ] && return 1
  fi
  return 0
}

proc_cmd() {
  local pid="$1" cmd=""
  if [ -r "/proc/$pid/cmdline" ]; then
    cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null || true)"
  else
    cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  fi
  printf '%s' "$cmd"
}

proc_cwd() {
  local pid="$1" cwd=""
  if [ -L "/proc/$pid/cwd" ]; then
    cwd="$(readlink "/proc/$pid/cwd" 2>/dev/null || true)"
  elif command -v lsof >/dev/null 2>&1; then
    cwd="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n 1)"
  fi
  printf '%s' "$cwd"
}

list_base_pids() {
  command -v python3 >/dev/null 2>&1 || return 0
  python3 - "$BASE_REAL" <<'PY'
import os, sys
base = os.path.realpath(sys.argv[1])
me = os.getpid()
exclude = {me}
p = os.getppid()
while p > 1 and p not in exclude:
    exclude.add(p)
    try:
        stat = open(f"/proc/{p}/stat", encoding="utf-8", errors="replace").read()
        p = int(stat.rsplit(")", 1)[1].split()[1])
    except Exception:
        break
if not os.path.isdir("/proc"):
    sys.exit(0)
for name in os.listdir("/proc"):
    if not name.isdigit():
        continue
    pid = int(name)
    if pid in exclude:
        continue
    try:
        cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
        cwd = os.path.realpath(f"/proc/{pid}/cwd")
    except Exception:
        continue
    if cwd != base:
        continue
    parts = cmd.split()
    if not parts:
        continue
    prog = os.path.basename(parts[0])
    if prog.startswith("python") and any(os.path.basename(a) == "mail.py" for a in parts[1:]):
        print(pid)
    elif prog in ("bash", "sh"):
        script = None
        for a in parts[1:]:
            if a.startswith("-"):
                continue
            script = a
            break
        if script and os.path.basename(script) in ("watchdog.sh", "netmode.sh", "start.sh"):
            print(pid)
    elif prog == "tor":
        print(pid)
    elif prog == "snowflake-client":
        print(pid)
PY
}

pid_matches() {
  local pid="$1" token="$2" cmd cwd
  cmd="$(proc_cmd "$pid")"
  [ -n "$cmd" ] || return 1
  cwd="$(proc_cwd "$pid")"
  if [ -n "$cwd" ]; then
    if [ "$cwd" != "$BASE" ] && [ "$cwd" != "$BASE_REAL" ]; then
      case "$cmd" in
        *"$BASE/"*|*"$BASE_REAL/"*) ;;
        *) return 1 ;;
      esac
    fi
  fi
  case "$token" in
    tor) printf '%s' "$cmd" | grep -Eq '(^|/)tor( |$)' ;;
    snowflake-client) printf '%s' "$cmd" | grep -q 'snowflake-client' ;;
    *) printf '%s' "$cmd" | grep -qF "$token" ;;
  esac
}

kill_pid_wait() {
  local pid="$1" label="$2" i
  echo "    停止 $label (PID $pid)..."
  kill "$pid" 2>/dev/null || true
  for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    pid_alive "$pid" || return 0
    sleep 0.2
  done
  kill -9 "$pid" 2>/dev/null || true
  sleep 0.3
  pid_alive "$pid" && return 1
  return 0
}

stop_pidfile() {
  local pf="$1" token="$2" pid="" rc=0
  [ -f "$BASE/$pf" ] || return 0
  pid="$(tr -dc '0-9' < "$BASE/$pf" 2>/dev/null || true)"
  if [ -z "$pid" ] || ! pid_alive "$pid"; then
    rm -f "$BASE/$pf"
    return 0
  fi
  if ! pid_matches "$pid" "$token"; then
    echo "    跳过 $pf: PID $pid 不是本节点的 $token 进程（清理过期 pid 文件）"
    rm -f "$BASE/$pf"
    return 0
  fi
  kill_pid_wait "$pid" "$token" || rc=1
  rm -f "$BASE/$pf"
  return $rc
}

stop_scanned() {
  local pattern="$1" pid cmd rc=0
  for pid in $(list_base_pids); do
    pid_alive "$pid" || continue
    cmd="$(proc_cmd "$pid")"
    printf '%s' "$cmd" | grep -Eq "$pattern" || continue
    kill_pid_wait "$pid" "残留进程" || rc=1
  done
  return $rc
}

stop_node_processes() {
  local failed=0 pid
  echo "==> 停止节点进程..."
  stop_pidfile watchdog.pid watchdog.sh || failed=1
  stop_scanned 'watchdog\.sh|netmode\.sh|start\.sh' || true
  stop_pidfile mail.pid mail.py || failed=1
  stop_scanned 'mail\.py' || true
  stop_pidfile tor.pid tor || failed=1
  stop_scanned '(^|/)tor( |$)|snowflake-client' || true
  for pid in $(list_base_pids); do
    pid_alive "$pid" || continue
    kill_pid_wait "$pid" "残留进程" || failed=1
  done
  if [ "$failed" = "0" ]; then
    echo "    服务已停止"
  else
    echo "    警告: 仍有进程未能停止，请手动检查后再删除文件" >&2
  fi
  return $failed
}

show_running() {
  local any=0 pid pf
  for pf in watchdog.pid mail.pid tor.pid; do
    if [ -f "$BASE/$pf" ]; then
      pid="$(tr -dc '0-9' < "$BASE/$pf" 2>/dev/null || true)"
      if [ -n "$pid" ] && pid_alive "$pid"; then
        echo "    运行中: $pf -> PID $pid"
        any=1
      fi
    fi
  done
  for pid in $(list_base_pids); do
    pid_alive "$pid" || continue
    echo "    检测到进程: PID $pid ($(proc_cmd "$pid"))"
    any=1
  done
  [ "$any" = "1" ] || echo "    未检测到运行中的节点进程"
}

remove_path() {
  local rel="$1" p="$BASE/$1"
  if [ -e "$p" ] || [ -L "$p" ]; then
    if [ "$DRY_RUN" = "1" ]; then
      echo "    [dry-run] 删除 $rel"
    else
      if rm -rf "$p"; then
        echo "    删除 $rel"
      else
        echo "    警告: 无法删除 $rel" >&2
      fi
    fi
    REMOVED_COUNT=$((REMOVED_COUNT + 1))
  fi
}

remove_glob() {
  local pat="$1" f rel
  shopt -s nullglob
  for f in "$BASE"/$pat; do
    rel="${f#$BASE/}"
    remove_path "$rel"
  done
  shopt -u nullglob
}

remove_runtime_files() {
  local rel pat
  echo "==> 清理运行时文件..."
  for rel in tor.pid mail.pid watchdog.pid .netmode .netmode.tmp .netstamp .netstreak .purgeday tor-data __pycache__; do
    remove_path "$rel"
  done
  for pat in 'mail.log*' 'tor.log*' 'watchdog.log*' 'netmode.log*' 'autopurge.log*' 'snowflake-client.log*' 'boot.log*'; do
    remove_glob "$pat"
  done
  if [ "$KEEP_KEYS" = "1" ]; then
    return 0
  fi
  for rel in config.env torrc torrc.snowflake.bak torrc.lanbridge.bak admin.txt peers.json session.key hs fed; do
    remove_path "$rel"
  done
  if [ "$KEEP_DATA" != "1" ]; then
    for rel in mail.db mail.db-journal mail.db-wal mail.db-shm attachments oneshots; do
      remove_path "$rel"
    done
  fi
}

handle_boot() {
  [ -f "$BOOT_FILE" ] || return 0
  if [ "$KEEP_BOOT" = "1" ]; then
    echo "==> 保留 Termux:Boot 自启脚本: $BOOT_FILE"
    return 0
  fi
  local match=0
  if grep -qF "$BASE/start.sh" "$BOOT_FILE" 2>/dev/null || grep -qF "$BASE_REAL/start.sh" "$BOOT_FILE" 2>/dev/null; then
    match=1
  fi
  if [ "$match" = "1" ] || [ "$REMOVE_BOOT" = "1" ]; then
    if [ "$DRY_RUN" = "1" ]; then
      echo "    [dry-run] 删除开机自启脚本 $BOOT_FILE"
    else
      rm -f "$BOOT_FILE"
      rmdir "$(dirname "$BOOT_FILE")" 2>/dev/null || true
      echo "==> 已移除 Termux:Boot 自启脚本: $BOOT_FILE"
    fi
  else
    echo "提示: $BOOT_FILE 未指向本节点目录，已保留（如需强制删除请加 --remove-boot）"
  fi
}

handle_cron() {
  command -v crontab >/dev/null 2>&1 || return 0
  local txt
  txt="$(crontab -l 2>/dev/null || true)"
  if printf '%s\n' "$txt" | grep -qF "$BASE/start.sh"; then
    if [ "$REMOVE_CRON" = "1" ]; then
      if [ "$DRY_RUN" = "1" ]; then
        echo "    [dry-run] 移除 crontab 中引用 $BASE/start.sh 的行"
      else
        printf '%s\n' "$txt" | grep -vF "$BASE/start.sh" | crontab -
        echo "==> 已移除 crontab 中本节点启动项"
      fi
    else
      echo "提示: crontab 中存在引用 $BASE/start.sh 的启动项，可用 --remove-cron 移除"
    fi
  fi
  if printf '%s\n' "$txt" | grep -qF "$BASE/sync-directory.sh"; then
    echo "提示: crontab 中的节点目录同步任务（sync-directory.sh）不会被卸载脚本移除。"
  fi
}

make_backup() {
  [ "$NO_BACKUP" = "1" ] && return 0
  if [ ! -f "$BASE/backup.sh" ]; then
    echo "错误: 找不到 backup.sh，无法创建卸载前备份；确认直接卸载请加 --no-backup。" >&2
    exit 1
  fi
  if [ ! -f "$BASE/mail.db" ]; then
    echo "==> 未找到 mail.db，跳过卸载前备份（仅清理残留运行时文件）"
    return 0
  fi
  echo "==> 创建卸载前备份..."
  local out rc
  out="$(cd "$BASE" && bash "$BASE/backup.sh" 2>&1)"
  rc=$?
  if [ "$rc" != "0" ]; then
    echo "错误: 备份失败，已中止卸载（如确认不备份请加 --no-backup）：" >&2
    printf '%s\n' "$out" >&2
    exit 1
  fi
  local files
  files="$(printf '%s\n' "$out" | grep -E '^/' || true)"
  BACKUP_ARCHIVE="$(printf '%s\n' "$files" | head -n 1)"
  if [ -z "$BACKUP_ARCHIVE" ] || [ ! -s "$BACKUP_ARCHIVE" ]; then
    echo "错误: 备份文件未生成，已中止卸载。" >&2
    exit 1
  fi
  echo "    备份已保存:"
  printf '%s\n' "$files" | sed 's/^/      /'
}

do_unannounce() {
  if [ "$NO_UNANNOUNCE" = "1" ]; then
    UNANNOUNCE_STATUS="已按参数跳过种子目录下架请求"
    return 0
  fi
  if [ "$KEEP_KEYS" = "1" ]; then
    UNANNOUNCE_STATUS="保留密钥模式，未发送下架请求（节点仍保留在种子目录中）"
    return 0
  fi
  if [ "$FED_DIRECTORY_VAL" = "1" ]; then
    UNANNOUNCE_STATUS="本节点是种子目录节点，无需下架"
    return 0
  fi
  if [ "$FED_ANNOUNCE_VAL" != "1" ] || [ -z "$FED_SEED_VAL" ]; then
    UNANNOUNCE_STATUS="未启用公共目录上报，无需下架"
    return 0
  fi
  if [ ! -f "$BASE/fed/key.json" ] || [ ! -f "$BASE/hs/hostname" ] || [ ! -f "$BASE/config.env" ]; then
    UNANNOUNCE_STATUS="缺少节点密钥、洋葱地址或配置，跳过下架请求"
    return 0
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    UNANNOUNCE_STATUS="缺少 python3，跳过下架请求"
    return 0
  fi
  echo "==> 向种子目录发送签名下架请求..."
  local out rc line
  if command -v timeout >/dev/null 2>&1; then
    out="$(cd "$BASE" && timeout 90 python3 mail.py --unannounce 2>&1)"
    rc=$?
  else
    out="$(cd "$BASE" && python3 mail.py --unannounce 2>&1)"
    rc=$?
  fi
  line="$(printf '%s\n' "$out" | tail -n 1)"
  if [ "$rc" = "0" ] && printf '%s' "$line" | grep -Eq '"ok":[[:space:]]*true'; then
    if printf '%s' "$line" | grep -Eq '"removed":[[:space:]]*true'; then
      UNANNOUNCE_STATUS="已从种子目录下架"
    else
      UNANNOUNCE_STATUS="种子目录中未登记或已下架"
    fi
    echo "    $UNANNOUNCE_STATUS"
  else
    UNANNOUNCE_STATUS="下架请求未成功（${line:-无响应}）；节点失联 30 天后会被种子目录自动清理"
    echo "    警告: $UNANNOUNCE_STATUS" >&2
  fi
  return 0
}

purge_backups() {
  [ "$PURGE_BACKUPS" = "1" ] || return 0
  if [ "$DRY_RUN" = "1" ]; then
    echo "    [dry-run] 删除 $BACKUP_DIR/onionpost-*.tar.gz*"
    return 0
  fi
  PURGE_FILES=()
  shopt -s nullglob
  PURGE_FILES=("$BACKUP_DIR"/onionpost-*.tar.gz*)
  shopt -u nullglob
  if [ "${#PURGE_FILES[@]}" -gt 0 ]; then
    rm -f "${PURGE_FILES[@]}"
    echo "==> 已删除 ${#PURGE_FILES[@]} 份备份（$BACKUP_DIR/onionpost-*.tar.gz*）"
  else
    echo "==> 未找到可删除的备份（$BACKUP_DIR/onionpost-*.tar.gz*）"
  fi
  rmdir "$BACKUP_DIR" 2>/dev/null || true
}

HAS_RUNTIME=0
for rel in config.env torrc mail.db session.key admin.txt peers.json hs fed tor-data attachments oneshots \
           mail.pid tor.pid watchdog.pid mail.log tor.log watchdog.log netmode.log autopurge.log \
           snowflake-client.log boot.log; do
  if [ -e "$BASE/$rel" ]; then
    HAS_RUNTIME=1
    break
  fi
done
if [ "$HAS_RUNTIME" = "0" ] && [ -n "$(list_base_pids)" ]; then
  HAS_RUNTIME=1
fi
if [ "$HAS_RUNTIME" = "0" ]; then
  echo "未检测到已安装的 Onion Post 运行时（$BASE 看起来只有源码）。"
  echo "无需卸载；源码、文档与 .git 不会被本脚本删除。"
  exit 0
fi

echo "即将卸载 Onion Post 节点: $BASE"
echo "----------------------------------------"
echo "  停止服务: watchdog / mail.py / tor（及残留 snowflake-client）"
if [ "$KEEP_KEYS" = "1" ]; then
  echo "  保留: 密钥、配置与邮件数据（hs/ fed/ config.env torrc* admin.txt peers.json session.key mail.db* attachments/ oneshots/）"
  echo "  清理: 日志、pid、tor-data/、__pycache__、网络状态文件"
elif [ "$KEEP_DATA" = "1" ]; then
  echo "  保留: 邮件数据（mail.db*、attachments/、oneshots/）"
  echo "  删除: 配置、密钥（hs/ fed/ session.key）、tor-data/、日志、pid 等"
else
  echo "  删除: 配置、密钥（hs/ fed/ session.key）、邮件数据库、附件、tor-data/、日志、pid 等全部运行时文件"
fi
echo "  保留源码与 git 仓库: $BASE（mail.py、static/、docs/、.git/、uninstall.sh 等）"
if [ "$PURGE_BACKUPS" = "1" ]; then
  echo "  删除已有备份: $BACKUP_DIR/onionpost-*.tar.gz*（不创建新备份）"
elif [ "$NO_BACKUP" = "1" ]; then
  echo "  不创建卸载前备份"
else
  echo "  卸载前备份: $BACKUP_DIR/onionpost-data-<时间>.tar.gz.age 与 onionpost-keys-<时间>.tar.gz.age"
fi
if [ -f "$BOOT_FILE" ]; then
  if [ "$KEEP_BOOT" = "1" ]; then
    echo "  保留 Termux:Boot 自启: $BOOT_FILE"
  else
    echo "  移除 Termux:Boot 自启: $BOOT_FILE"
  fi
fi
if [ "$REMOVE_CRON" = "1" ]; then
  echo "  移除 crontab 中本目录 start.sh 启动项"
fi
if [ "$NO_UNANNOUNCE" = "1" ]; then
  echo "  不发送种子目录下架请求"
elif [ "$KEEP_KEYS" = "1" ]; then
  echo "  保留密钥模式：不发送种子目录下架请求"
elif [ "$FED_DIRECTORY_VAL" = "1" ]; then
  echo "  本节点是种子目录节点：跳过下架请求"
elif [ "$FED_ANNOUNCE_VAL" = "1" ] && [ -n "$FED_SEED_VAL" ]; then
  echo "  卸载前尝试向种子目录发送签名下架请求"
fi
echo "----------------------------------------"

if [ "$DRY_RUN" = "1" ]; then
  echo "==> [dry-run] 当前进程状态:"
  show_running
  remove_runtime_files
  handle_boot
  handle_cron
  purge_backups
  echo "==> dry-run 完成，未做任何修改。"
  exit 0
fi

if [ "$ASSUME_YES" != "1" ]; then
  if [ ! -t 0 ]; then
    echo "非交互环境请加 --yes 确认卸载（或先运行 --dry-run 查看将执行的操作）。" >&2
    exit 2
  fi
  printf "确认卸载? 输入 y 继续，其他取消: "
  read -r ans || true
  case "${ans:-}" in
    y|Y|yes|YES) ;;
    *) echo "已取消，未做任何修改。"; exit 0 ;;
  esac
fi

make_backup
do_unannounce
if ! stop_node_processes; then
  echo "错误: 仍有节点进程未停止，已中止卸载（未删除任何运行时文件）。" >&2
  exit 1
fi
if [ "$TERMUX" = "1" ]; then
  termux-wake-unlock 2>/dev/null || true
fi
handle_boot
handle_cron
remove_runtime_files
purge_backups

for f in mail.py start.sh backup.sh uninstall.sh .git; do
  if [ ! -e "$BASE/$f" ]; then
    echo "提示: 源码目录中未找到 $f（本脚本不会删除源码）" >&2
  fi
done

echo "==> 卸载完成"
echo "----------------------------------------"
echo " 已停止服务并清理运行时文件（共处理 $REMOVED_COUNT 项）"
if [ -n "$BACKUP_ARCHIVE" ]; then
  echo " 卸载前备份: $BACKUP_ARCHIVE"
fi
if [ "$KEEP_KEYS" = "1" ]; then
  echo " 已保留密钥、配置与邮件数据；可运行 bash \"$BASE/start.sh\" 重新启动，或 bash \"$BASE/install.sh\" 重新检查启动。"
elif [ "$KEEP_DATA" = "1" ]; then
  echo " 已保留邮件数据（mail.db*、attachments/、oneshots/）；重新安装会生成新的洋葱地址与密钥。"
  echo " 重新安装: bash \"$BASE/install.sh\""
else
  echo " 已删除节点配置、密钥与邮件数据；源码、文档、.git 与已有备份保留。"
  echo " 重新安装: bash \"$BASE/install.sh\""
fi
if [ -n "$UNANNOUNCE_STATUS" ]; then
  echo " 种子目录: $UNANNOUNCE_STATUS"
fi
if [ "$FED_DIRECTORY_VAL" = "1" ]; then
  echo " 注意: 本节点是种子目录节点，下架后请更新 GitHub 镜像 nodes.json 并通知其他节点移除本节点。"
elif [ "$KEEP_KEYS" != "1" ] && [ "$NO_UNANNOUNCE" != "1" ]; then
  echo " 其他节点若仍保留本节点为 peer，可在对方 /peers 页面手工移除，或等待失联 30 天自动清理。"
fi
if [ "$PURGE_BACKUPS" = "1" ]; then
  echo " 已按 --purge-backups 清理 $BACKUP_DIR/onionpost-*.tar.gz*"
fi
echo " 源码目录保留: $BASE"
echo "----------------------------------------"
