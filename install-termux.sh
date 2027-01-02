#!/usr/bin/env bash
# Onion Post（洋葱驿站）一键安装脚本（Termux / Linux / macOS 等命令行环境）
# 用法: bash install-termux.sh [选项]（也可用 bash install.sh）
#   -y, --yes                 全部使用默认值，非交互安装
#   --domain <后缀>           邮局短域名后缀（每个节点需唯一，如 yourname；装好后不可修改）
#   --name <显示名称>         邮局显示名称（留空为默认“洋葱驿站 / Onion Post”）
#   --admin <用户名>          管理员用户名（默认 admin）
#   --admin-password <密码>   管理员密码（非交互时省略则随机生成）
#   --port/--smtp-port/--pop3-port/--imap-port <端口>
#   --ext-web-port/--ext-smtp-port <端口>   隐藏服务对外端口（默认 80 / 25）
#   --tor <snowflake|bridge>  Tor 接入方式（默认 snowflake；缺少 snowflake-client 时会提示并尝试安装）
#   --bridge-port <端口> --bridge-fp <指纹>  局域网网桥（bridge 模式）
#   --tor-socks-port <端口>   本机 Tor SOCKS 端口（默认 9050）
#   --policy <open|allowlist> 联邦策略（默认 open）
#   --seed <onion[,onion]>    种子目录节点（默认第一个公共种子节点）
#   --no-announce             不上报公共节点目录
#   --no-auto-peers           不自动同步目录节点
#   --no-boot                 不配置 Termux:Boot 自启
#   --restore <backup.tar.gz> 从备份恢复（保留备份中的身份与密钥）
#   --push-github             安装/续报后自动执行 sync-directory.sh --push 更新 GitHub 节点目录
#   --skip-deps               跳过依赖自动安装
set -u

BASE="$(cd "$(dirname "$0")" && pwd)"
cd "$BASE" || exit 1
SEED_DEFAULT="hjgpdipiedartwqgrzjnwluwieyrvdioaimvds7fdnigajjvw2xy4cid.onion"

ASSUME_YES=0
SKIP_DEPS=0
NO_BOOT=0
DOMAIN=""
MAIL_NAME=""
ADMIN_USER="admin"
ADMIN_PASS=""
WEB_PORT=8100
SMTP_PORT=2525
POP3_PORT=1110
IMAP_PORT=1143
EXT_WEB=80
EXT_SMTP=25
TOR_MODE="snowflake"
BRIDGE_PORT=9001
BRIDGE_FP=""
TOR_SOCKS=9050
POLICY="open"
SEED="$SEED_DEFAULT"
ANNOUNCE=1
AUTO_PEERS=1
RESTORE_PATH=""
PUSH_GITHUB=0
ANN_WAIT="${ANNOUNCE_WAIT:-180}"

SET_DOMAIN=0
SET_NAME=0
SET_ADMIN=0
SET_PORTS=0
SET_TOR=0
SET_BRIDGE_PORT=0
SET_BRIDGE_FP=0
SET_POLICY=0
SET_TOR_SOCKS=0
SET_SEED=0
SET_ANNOUNCE=0
SET_AUTO_PEERS=0

usage() {
  sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
}

need_val() {
  if [ "$#" -lt 2 ]; then
    echo "参数 $1 需要一个值" >&2
    exit 2
  fi
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    -y|--yes) ASSUME_YES=1; shift ;;
    --skip-deps) SKIP_DEPS=1; shift ;;
    --no-boot) NO_BOOT=1; shift ;;
    --domain) need_val "$@"; DOMAIN="$2"; SET_DOMAIN=1; shift 2 ;;
    --name) need_val "$@"; MAIL_NAME="$2"; SET_NAME=1; shift 2 ;;
    --admin) need_val "$@"; ADMIN_USER="$2"; SET_ADMIN=1; shift 2 ;;
    --admin-password) need_val "$@"; ADMIN_PASS="$2"; shift 2 ;;
    --port) need_val "$@"; WEB_PORT="$2"; SET_PORTS=1; shift 2 ;;
    --smtp-port) need_val "$@"; SMTP_PORT="$2"; SET_PORTS=1; shift 2 ;;
    --pop3-port) need_val "$@"; POP3_PORT="$2"; SET_PORTS=1; shift 2 ;;
    --imap-port) need_val "$@"; IMAP_PORT="$2"; SET_PORTS=1; shift 2 ;;
    --ext-web-port) need_val "$@"; EXT_WEB="$2"; SET_PORTS=1; shift 2 ;;
    --ext-smtp-port) need_val "$@"; EXT_SMTP="$2"; SET_PORTS=1; shift 2 ;;
    --tor) need_val "$@"; TOR_MODE="$2"; SET_TOR=1; shift 2 ;;
    --bridge-port) need_val "$@"; BRIDGE_PORT="$2"; SET_BRIDGE_PORT=1; shift 2 ;;
    --bridge-fp) need_val "$@"; BRIDGE_FP="$2"; SET_BRIDGE_FP=1; shift 2 ;;
    --tor-socks-port) need_val "$@"; TOR_SOCKS="$2"; SET_TOR_SOCKS=1; shift 2 ;;
    --policy) need_val "$@"; POLICY="$2"; SET_POLICY=1; shift 2 ;;
    --seed) need_val "$@"; SEED="$2"; SET_SEED=1; shift 2 ;;
    --no-announce) ANNOUNCE=0; SET_ANNOUNCE=1; shift ;;
    --no-auto-peers) AUTO_PEERS=0; SET_AUTO_PEERS=1; shift ;;
    --restore) need_val "$@"; RESTORE_PATH="$2"; shift 2 ;;
    --push-github) PUSH_GITHUB=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数: $1" >&2; usage >&2; exit 2 ;;
  esac
done

TERMUX=0
if [ -d /data/data/com.termux/files/usr ] || [ "${PREFIX:-}" = "/data/data/com.termux/files/usr" ]; then
  TERMUX=1
fi

cfg_get() {
  local k="$1" def="${2:-}" v=""
  if [ -f "$BASE/config.env" ]; then
    v="$(grep -E "^${k}=" "$BASE/config.env" 2>/dev/null | tail -n 1 | cut -d= -f2-)"
  fi
  if [ -n "$v" ]; then printf '%s' "$v"; else printf '%s' "$def"; fi
}

ask_var() {
  local __v="$1" __p="$2" __d="${3:-}" __a=""
  if [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ]; then
    printf -v "$__v" '%s' "$__d"
    return
  fi
  if [ -n "$__d" ]; then
    read -r -p "$__p [$__d]: " __a || true
  else
    read -r -p "$__p: " __a || true
  fi
  [ -z "$__a" ] && __a="$__d"
  printf -v "$__v" '%s' "$__a"
}

ask_yn() {
  local __v="$1" __p="$2" __d="${3:-y}" __a="" __hint="y/N"
  if [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ]; then
    printf -v "$__v" '%s' "$__d"
    return
  fi
  [ "$__d" = "y" ] && __hint="Y/n"
  read -r -p "$__p [$__hint]: " __a || true
  [ -z "$__a" ] && __a="$__d"
  case "$__a" in
    [Yy]*) printf -v "$__v" '%s' "y" ;;
    *) printf -v "$__v" '%s' "n" ;;
  esac
}

ask_pass() {
  local __v="$1" __p="$2" __a="" __a2=""
  if [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ]; then
    printf -v "$__v" '%s' "${ADMIN_PASS:-}"
    return
  fi
  while true; do
    read -r -s -p "$__p（至少 8 位）: " __a || true
    echo
    if [ "${#__a}" -lt 8 ]; then
      echo "密码至少 8 位，请重试。"
      continue
    fi
    read -r -s -p "再输入一次: " __a2 || true
    echo
    if [ "$__a" = "$__a2" ]; then
      printf -v "$__v" '%s' "$__a"
      return
    fi
    echo "两次输入不一致，请重试。"
  done
}

ask_free_port() {
  local __v="$1" __p="$2" __d="$3" __val=""
  while true; do
    ask_var "$__v" "$__p" "$__d"
    __val="${!__v}"
    if ! valid_port "$__val"; then
      echo "端口需为 1024-65535"
      [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ] && return 1
      continue
    fi
    if check_port_free "$__val"; then
      return 0
    fi
    echo "端口 127.0.0.1:$__val 已被占用，请换一个端口。"
    if [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ]; then
      return 1
    fi
    if [ "$__val" = "9050" ]; then __d="9060"; fi
  done
}

ensure_port_free() {
  local __v="$1" __l="$2" __val="${!1}"
  if ! valid_port "$__val"; then
    echo "错误: 本机端口无效: $__val" >&2
    exit 2
  fi
  if check_port_free "$__val"; then
    return 0
  fi
  if [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ]; then
    echo "错误: 本机端口 127.0.0.1:$__val 已被占用。" >&2
    echo "      Web/SMTP/POP3/IMAP 可用 --port/--smtp-port/--pop3-port/--imap-port 修改；" >&2
    echo "      Tor SOCKS 端口可用 --tor-socks-port 修改（例如系统已有 Tor 占用 9050 时改用 9060）。" >&2
    exit 1
  fi
  echo "端口 127.0.0.1:$__val 已被占用，请为 $__l 选择其他端口。"
  local __def="$__val"
  [ "$__val" = "9050" ] && __def="9060"
  ask_free_port "$__v" "$__l 端口" "$__def" || exit 1
}

valid_domain() {
  [[ "$1" =~ ^[a-z0-9]([a-z0-9.-]{0,38}[a-z0-9])?$ ]] && [[ "$1" != *.onion ]] && [ "${#1}" -ge 2 ]
}

valid_user() {
  [[ "$1" =~ ^[a-z0-9][a-z0-9._-]{2,19}$ ]]
}

valid_port() {
  [[ "$1" =~ ^[0-9]+$ ]] && [ "$1" -ge 1024 ] && [ "$1" -le 65535 ]
}

valid_ext_port() {
  [[ "$1" =~ ^[0-9]+$ ]] && [ "$1" -ge 1 ] && [ "$1" -le 65535 ]
}

check_port_free() {
  python3 - "$1" <<'PY'
import socket, sys
s = socket.socket()
try:
    s.bind(("127.0.0.1", int(sys.argv[1])))
except OSError:
    sys.exit(1)
finally:
    s.close()
PY
}

valid_onion_list() {
  local IFS=','
  local x
  for x in $1; do
    x="$(printf '%s' "$x" | tr 'A-Z' 'a-z' | tr -d ' ')"
    [[ "$x" =~ ^[a-z2-7]{56}\.onion$ ]] || return 1
  done
  return 0
}

wait_health() {
  local port="$1" tries="${2:-60}" i
  for i in $(seq 1 "$tries"); do
    if curl -sf -m 2 "http://127.0.0.1:$port/_health" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  return 1
}

push_github_mirror() {
  if [ ! -f "$BASE/sync-directory.sh" ]; then
    echo "    未找到 sync-directory.sh，跳过 GitHub 同步" >&2
    return 0
  fi
  if ! command -v git >/dev/null 2>&1; then
    echo "    未找到 git，跳过 GitHub 同步" >&2
    return 0
  fi
  if [ ! -d "$BASE/.git" ]; then
    echo "    当前目录不是 git 仓库，跳过 GitHub 同步（可在仓库目录执行 bash sync-directory.sh --push）" >&2
    return 0
  fi
  echo "==> 同步节点目录到 GitHub..."
  if bash "$BASE/sync-directory.sh" --push; then
    echo "    已同步到 GitHub 仓库"
  else
    echo "    GitHub 同步失败（可稍后运行 bash sync-directory.sh --push）" >&2
  fi
}

do_announce() {
  local seed_list="$1" wait_s="$2" deadline out ok=0
  [ -z "$seed_list" ] && return 1
  deadline=$(( $(date +%s) + wait_s ))
  while [ "$(date +%s)" -lt "$deadline" ]; do
    out="$(python3 mail.py --announce 2>&1 | tail -n 1)"
    if printf '%s' "$out" | grep -q '"ok": true'; then
      ok=1
      break
    fi
    sleep 5
  done
  [ "$ok" = "1" ]
}

# ---------- 已安装：保留身份与密钥，只确保服务在跑 ----------
if [ -f "$BASE/config.env" ] || [ -f "$BASE/fed/domain.lock" ]; then
  echo "==> 检测到已安装的 Onion Post，保留现有配置、邮件后缀与密钥（后缀不可修改）。"
  CUR_DOMAIN="$(cfg_get MAIL_DOMAIN "")"
  [ -z "$CUR_DOMAIN" ] && CUR_DOMAIN="$(cat "$BASE/fed/domain.lock" 2>/dev/null || true)"
  CUR_PORT="$(cfg_get MAIL_PORT "8100")"
  CUR_SEED="$(cfg_get FED_SEED_NODES "")"
  CUR_ANN="$(cfg_get FED_ANNOUNCE "0")"
  echo "    邮件后缀: ${CUR_DOMAIN:-未知}"
  echo "    本机 Web 端口: $CUR_PORT"
  if [ "$SET_DOMAIN" = "1" ] && [ -n "$DOMAIN" ] && [ "$DOMAIN" != "$CUR_DOMAIN" ]; then
    echo "    警告: 邮件后缀已锁定为 ${CUR_DOMAIN}，忽略 --domain $DOMAIN"
  fi
  if [ ! -f "$BASE/start.sh" ]; then
    echo "错误: 缺少 start.sh，无法启动服务" >&2
    exit 1
  fi
  bash "$BASE/start.sh" >/dev/null 2>&1 || true
  if wait_health "$CUR_PORT" 30; then
    echo "    服务已启动: http://127.0.0.1:$CUR_PORT/_health"
  else
    echo "    警告: 服务未就绪，请查看 $BASE/mail.log 与 tor.log"
  fi
  if [ -s "$BASE/hs/hostname" ]; then
    echo "    洋葱地址: $(tr -d ' \r\n' < "$BASE/hs/hostname")"
  fi
  if [ "$CUR_ANN" = "1" ] && [ -n "$CUR_SEED" ]; then
    echo "==> 正在向种子目录续报..."
    if do_announce "$CUR_SEED" 60; then
      echo "    上报成功"
    else
      echo "    上报暂未成功，后台 worker 会继续自动重试"
    fi
  fi
  if [ "$PUSH_GITHUB" = "1" ]; then
    push_github_mirror
  fi
  exit 0
fi

# ---------- 依赖 ----------
if [ "$TERMUX" = "1" ] && [ "$SKIP_DEPS" != "1" ]; then
  echo "==> 安装依赖（python / tor / curl / age / libsodium / termux-tools / snowflake-client）..."
  pkg update -y >/dev/null 2>&1 || true
  if ! pkg install -y python tor curl age libsodium termux-tools snowflake-client; then
    echo "依赖安装失败，请检查网络后重试。" >&2
    exit 1
  fi
fi
missing_deps=""
for cmd in python3 tor curl; do
  command -v "$cmd" >/dev/null 2>&1 || missing_deps="$missing_deps $cmd"
done
if [ -n "$missing_deps" ]; then
  echo "==> 缺少依赖:${missing_deps}"
  if command -v apt-get >/dev/null 2>&1; then
    if [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ]; then
      if sudo -n true 2>/dev/null; then
        sudo -n apt-get install -y $missing_deps || true
      fi
    else
      INSTALL_DEPS="y"
      ask_yn INSTALL_DEPS "是否用 sudo apt-get install 安装缺少的依赖（${missing_deps# }）？" "y"
      if [ "$INSTALL_DEPS" = "y" ]; then
        sudo apt-get install -y $missing_deps || true
      fi
    fi
  elif [ "$TERMUX" != "1" ]; then
    echo "错误: 缺少依赖:${missing_deps}。请先安装 python3、tor、curl。" >&2
    echo "      Debian/Ubuntu: sudo apt install python3 tor curl" >&2
    echo "      macOS: brew install python tor" >&2
    exit 1
  fi
fi
for cmd in python3 tor curl; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "错误: 找不到 $cmd，请先安装后再运行（需要 python3、tor、curl）。" >&2
    exit 1
  fi
done

install_snowflake_local() {
  command -v apt-get >/dev/null 2>&1 || return 1
  command -v dpkg-deb >/dev/null 2>&1 || return 1
  local tmp deb bin
  tmp="$(mktemp -d)"
  if (cd "$tmp" && apt-get download snowflake-client >/dev/null 2>&1); then
    deb="$(ls "$tmp"/snowflake-client_*.deb 2>/dev/null | head -n 1)"
    if [ -n "$deb" ] && dpkg-deb -x "$deb" "$tmp/root" >/dev/null 2>&1; then
      bin="$(find "$tmp/root" -type f -name snowflake-client 2>/dev/null | head -n 1)"
      if [ -n "$bin" ] && [ -x "$bin" ]; then
        mkdir -p "$HOME/.local/bin"
        cp -f "$bin" "$HOME/.local/bin/snowflake-client"
        chmod +x "$HOME/.local/bin/snowflake-client"
        rm -rf "$tmp"
        export PATH="$HOME/.local/bin:$PATH"
        hash -r 2>/dev/null || true
        return 0
      fi
    fi
  fi
  rm -rf "$tmp"
  return 1
}

ensure_snowflake_client() {
  if command -v snowflake-client >/dev/null 2>&1; then
    return 0
  fi
  echo "==> 未找到 snowflake-client，自动尝试安装（Snowflake 直连模式需要它）..."
  if [ "$TERMUX" = "1" ] && [ "$SKIP_DEPS" != "1" ]; then
    echo "    尝试通过 pkg 安装 snowflake-client..."
    pkg install -y snowflake-client >/dev/null 2>&1 || true
  elif command -v apt-get >/dev/null 2>&1; then
    if ! apt-get -s install snowflake-client >/dev/null 2>&1; then
      echo "    检测到系统 apt 依赖异常（例如其他损坏的软件包阻塞），跳过 apt，改用免 root 下载解包..."
    elif [ "$(id -u)" = "0" ]; then
      echo "    尝试通过 apt-get install -y snowflake-client 安装..."
      apt-get install -y snowflake-client >/dev/null 2>&1 || true
    elif [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ]; then
      if command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
        echo "    尝试通过 sudo apt-get install -y snowflake-client 安装..."
        sudo -n apt-get install -y snowflake-client >/dev/null 2>&1 || true
      fi
    elif command -v sudo >/dev/null 2>&1; then
      echo "    尝试通过 sudo apt-get install -y snowflake-client 安装（如提示请输入 sudo 密码）..."
      sudo apt-get install -y snowflake-client || true
    fi
  fi
  if ! command -v snowflake-client >/dev/null 2>&1 && [ "$TERMUX" != "1" ]; then
    echo "    正在免 root 下载并解包 snowflake-client 到 ~/.local/bin（可能需要几十秒）..."
    if install_snowflake_local; then
      echo "    已自动安装 snowflake-client 到 ~/.local/bin（无需 root）"
    fi
  fi
  if command -v snowflake-client >/dev/null 2>&1; then
    echo "    snowflake-client 已就绪: $(command -v snowflake-client)"
    return 0
  fi
  echo "    自动安装 snowflake-client 失败。可手动安装：" >&2
  echo "      Debian/Ubuntu: sudo apt install snowflake-client" >&2
  echo "      Termux: pkg install snowflake-client" >&2
  echo "      macOS/其他: 用系统包管理器安装 snowflake-client，或改用 --tor bridge" >&2
  return 1
}

# ---------- 备份恢复（可选，在交互提问之前） ----------
RESTORED=0
if [ -n "$RESTORE_PATH" ]; then
  if [ ! -f "$RESTORE_PATH" ]; then
    echo "错误: 找不到备份文件 $RESTORE_PATH" >&2
    exit 1
  fi
  echo "==> 从备份恢复: $RESTORE_PATH"
  bash "$BASE/restore.sh" "$RESTORE_PATH" --force || { echo "恢复失败" >&2; exit 1; }
  for pf in mail.pid tor.pid watchdog.pid; do
    if [ -f "$BASE/$pf" ]; then
      kill "$(cat "$BASE/$pf")" 2>/dev/null || true
      rm -f "$BASE/$pf"
    fi
  done
  sleep 1
  RESTORED=1
  DOMAIN="$(cfg_get MAIL_DOMAIN "")"
  MAIL_NAME="$(cfg_get MAIL_NAME "")"
  WEB_PORT="$(cfg_get MAIL_PORT "8100")"
  SMTP_PORT="$(cfg_get MAIL_SMTP_PORT "2525")"
  POP3_PORT="$(cfg_get MAIL_POP3_PORT "1110")"
  IMAP_PORT="$(cfg_get MAIL_IMAP_PORT "1143")"
  EXT_SMTP="$(cfg_get FED_SMTP_PORT "25")"
  TOR_SOCKS="$(cfg_get TOR_SOCKS_PORT "9050")"
  SEED="$(cfg_get FED_SEED_NODES "")"
  ANNOUNCE="$(cfg_get FED_ANNOUNCE "0")"
  AUTO_PEERS="$(cfg_get FED_AUTO_PEERS "0")"
  CUR_TOR="$(cfg_get TOR_MODE "")"
  if [ -n "$CUR_TOR" ]; then TOR_MODE="$CUR_TOR"; fi
  BRIDGE_PORT="$(cfg_get BRIDGE_PORT "9001")"
  if [ -f "$BASE/fed/policy.json" ]; then
    POLICY="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("policy","open"))' "$BASE/fed/policy.json" 2>/dev/null || echo open)"
  fi
  if [ ! -f "$BASE/start.sh" ]; then
    echo "错误: 缺少 start.sh" >&2
    exit 1
  fi
  echo "    已恢复邮件后缀: ${DOMAIN:-未知}"
fi

# ---------- 交互提问 ----------
if [ "$RESTORED" != "1" ]; then
  if [ "$SET_DOMAIN" != "1" ]; then
    while true; do
      DEFAULT_DOMAIN="onionpost$(printf '%04x%04x' $RANDOM $RANDOM)"
      ask_var DOMAIN "邮局短域名后缀（用户地址为 用户名@后缀；每个节点需唯一，装好后不可修改）" "$DEFAULT_DOMAIN"
      DOMAIN="$(printf '%s' "$DOMAIN" | tr 'A-Z' 'a-z' | tr -d ' ')"
      if valid_domain "$DOMAIN"; then break; fi
      echo "后缀格式不对：只能用小写字母/数字/点/连字符，2-40 位，不能以 .onion 结尾。"
      [ "$ASSUME_YES" = "1" ] && exit 1
    done
  else
    DOMAIN="$(printf '%s' "$DOMAIN" | tr 'A-Z' 'a-z' | tr -d ' ')"
    if ! valid_domain "$DOMAIN"; then
      echo "错误: 邮件后缀无效: $DOMAIN" >&2
      exit 2
    fi
  fi

  if [ "$SET_NAME" != "1" ]; then
    ask_var MAIL_NAME "邮局显示名称（留空使用默认：洋葱驿站 / Onion Post）" ""
  fi

  if [ "$SET_ADMIN" != "1" ]; then
    while true; do
      ask_var ADMIN_USER "管理员用户名" "admin"
      ADMIN_USER="$(printf '%s' "$ADMIN_USER" | tr 'A-Z' 'a-z' | tr -d ' ')"
      if valid_user "$ADMIN_USER"; then break; fi
      echo "用户名格式不对：3-20 位小写字母/数字/点/下划线/连字符，以字母或数字开头。"
      [ "$ASSUME_YES" = "1" ] && exit 1
    done
  else
    ADMIN_USER="$(printf '%s' "$ADMIN_USER" | tr 'A-Z' 'a-z' | tr -d ' ')"
    if ! valid_user "$ADMIN_USER"; then
      echo "错误: 管理员用户名无效: $ADMIN_USER" >&2
      exit 2
    fi
  fi
  if [ -z "$ADMIN_PASS" ]; then
    if [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ]; then
      ADMIN_PASS="$(python3 -c 'import secrets; print(secrets.token_urlsafe(9))')"
    else
      ask_pass ADMIN_PASS "设置管理员 $ADMIN_USER 的登录密码"
    fi
  fi

  if [ "$SET_PORTS" != "1" ]; then
    CUSTOM_PORTS="n"
    ask_yn CUSTOM_PORTS "是否自定义端口（Web / SMTP / POP3 / IMAP / Tor SOCKS / 对外端口）" "n"
    if [ "$CUSTOM_PORTS" = "y" ]; then
      ask_free_port WEB_PORT "本机 Web 端口" "8100" || exit 1
      ask_free_port SMTP_PORT "本机 SMTP 端口" "2525" || exit 1
      ask_free_port POP3_PORT "本机 POP3 端口" "1110" || exit 1
      ask_free_port IMAP_PORT "本机 IMAP 端口" "1143" || exit 1
      ask_free_port TOR_SOCKS "本机 Tor SOCKS 端口（系统已有 Tor 占用 9050 时请改，如 9060）" "9050" || exit 1
      while true; do ask_var EXT_WEB "隐藏服务对外 Web 端口" "80"; valid_ext_port "$EXT_WEB" && break; echo "端口需为 1-65535"; done
      while true; do ask_var EXT_SMTP "隐藏服务对外 SMTP 端口" "25"; valid_ext_port "$EXT_SMTP" && break; echo "端口需为 1-65535"; done
    fi
  fi
  for pv in "$EXT_WEB" "$EXT_SMTP"; do
    if ! valid_ext_port "$pv"; then echo "错误: 对外端口无效: $pv" >&2; exit 2; fi
  done
  ensure_port_free WEB_PORT "本机 Web"
  ensure_port_free SMTP_PORT "本机 SMTP"
  ensure_port_free POP3_PORT "本机 POP3"
  ensure_port_free IMAP_PORT "本机 IMAP"
  ensure_port_free TOR_SOCKS "Tor SOCKS"

  if [ "$SET_TOR" != "1" ]; then
    TOR_CHOICE="1"
    ask_var TOR_CHOICE "Tor 接入方式：[1] Snowflake 直连（默认，无需电脑） [2] 局域网网桥" "1"
    case "$TOR_CHOICE" in
      2|bridge) TOR_MODE="bridge" ;;
      *) TOR_MODE="snowflake" ;;
    esac
  fi
  case "$TOR_MODE" in
    snowflake|bridge) ;;
    *) echo "错误: Tor 模式只能是 snowflake 或 bridge" >&2; exit 2 ;;
  esac
  if [ "$TOR_MODE" = "snowflake" ]; then
    if ! ensure_snowflake_client; then
      if [ "$ASSUME_YES" = "1" ] || [ ! -t 0 ]; then
        echo "错误: 自动安装 snowflake-client 失败；请手动安装后重试，或改用 --tor bridge。" >&2
        exit 1
      fi
      SWITCH_BRIDGE="n"
      ask_yn SWITCH_BRIDGE "自动安装 snowflake-client 失败，是否改用局域网网桥模式？" "y"
      if [ "$SWITCH_BRIDGE" = "y" ]; then
        TOR_MODE="bridge"
      else
        exit 1
      fi
    fi
  fi
  if [ "$TOR_MODE" = "bridge" ]; then
    if [ "$SET_BRIDGE_PORT" != "1" ] && [ "$ASSUME_YES" != "1" ] && [ -t 0 ]; then
      while true; do ask_var BRIDGE_PORT "局域网网桥端口（PC 上 tor-bridge 监听端口，需 adb reverse）" "9001"; valid_port "$BRIDGE_PORT" && break; echo "端口需为 1024-65535"; done
    fi
    if [ "$SET_BRIDGE_FP" != "1" ] && [ "$ASSUME_YES" != "1" ] && [ -t 0 ]; then
      ask_var BRIDGE_FP "网桥指纹（可选，直接回车跳过）" ""
    fi
  fi

  if [ "$SET_POLICY" != "1" ]; then
    ask_var POLICY "联邦策略 [open] 开放（默认，任何验签通过的节点都能投递） / [allowlist] 白名单" "open"
  fi
  case "$POLICY" in
    open|allowlist) ;;
    *) echo "错误: 联邦策略只能是 open 或 allowlist" >&2; exit 2 ;;
  esac

  if [ "$SET_ANNOUNCE" != "1" ] && [ "$SET_SEED" != "1" ]; then
    JOIN="y"
    ask_yn JOIN "安装完成后自动上报并加入公共节点目录？" "y"
    if [ "$JOIN" = "y" ]; then
      ANNOUNCE=1
      ask_var SEED "种子目录节点洋葱地址" "$SEED_DEFAULT"
      if [ "$SET_AUTO_PEERS" != "1" ]; then
        AUTO_ANS="y"
        ask_yn AUTO_ANS "自动同步目录中的其他节点到本节点（自动联邦发现）？" "y"
        if [ "$AUTO_ANS" = "y" ]; then AUTO_PEERS=1; else AUTO_PEERS=0; fi
      fi
    else
      ANNOUNCE=0
      SEED=""
      AUTO_PEERS=0
    fi
  else
    if [ "$ANNOUNCE" = "1" ] && [ -z "$SEED" ]; then
      SEED="$SEED_DEFAULT"
    fi
  fi
  if [ -n "$SEED" ] && ! valid_onion_list "$SEED"; then
    echo "错误: 种子节点洋葱地址格式不对: $SEED" >&2
    exit 2
  fi
fi

DO_BOOT=0
if [ "$TERMUX" = "1" ] && [ "$NO_BOOT" != "1" ]; then
  DO_BOOT="y"
  if [ "$RESTORED" != "1" ]; then
    ask_yn DO_BOOT "配置 Termux:Boot 开机自启？（需已安装 Termux:Boot 并打开过一次）" "y"
  fi
  [ "$DO_BOOT" = "y" ] || DO_BOOT="n"
fi

# ---------- 写入配置与密钥目录 ----------
echo "==> 写入配置..."
mkdir -p "$BASE/hs" "$BASE/fed" "$BASE/tor-data" "$BASE/attachments" "$BASE/oneshots"
chmod 700 "$BASE/hs" "$BASE/fed" 2>/dev/null || true
chmod 600 "$BASE/session.key" 2>/dev/null || true

{
  echo "# Onion Post 配置文件（由 install-termux.sh 生成；邮件后缀与密钥安装后不可更改）"
  echo "MAIL_DOMAIN=$DOMAIN"
  if [ -n "$MAIL_NAME" ]; then echo "MAIL_NAME=$MAIL_NAME"; fi
  echo "MAIL_PORT=$WEB_PORT"
  echo "MAIL_SMTP_PORT=$SMTP_PORT"
  echo "MAIL_POP3_PORT=$POP3_PORT"
  echo "MAIL_IMAP_PORT=$IMAP_PORT"
  echo "FED_SMTP_PORT=$EXT_SMTP"
  echo "FED_DIRECTORY=0"
  echo "FED_SEED_NODES=$SEED"
  echo "FED_ANNOUNCE=$ANNOUNCE"
  echo "FED_AUTO_PEERS=$AUTO_PEERS"
  echo "TOR_SOCKS_PORT=$TOR_SOCKS"
  echo "TOR_MODE=$TOR_MODE"
  if [ "$TOR_MODE" = "bridge" ]; then echo "BRIDGE_PORT=$BRIDGE_PORT"; fi
} > "$BASE/config.env"
chmod 600 "$BASE/config.env"

mkdir -p "$BASE/fed"
printf '{"policy": "%s"}\n' "$POLICY" > "$BASE/fed/policy.json"
chmod 600 "$BASE/fed/policy.json"

write_torrc() {
  local file="$1" mode="$2" sf
  {
    echo "DataDirectory $BASE/tor-data"
    echo "SocksPort 127.0.0.1:$TOR_SOCKS"
    echo "HiddenServiceDir $BASE/hs"
    echo "HiddenServicePort $EXT_WEB 127.0.0.1:$WEB_PORT"
    echo "HiddenServicePort $EXT_SMTP 127.0.0.1:$SMTP_PORT"
    echo "HiddenServicePort 110 127.0.0.1:$POP3_PORT"
    echo "HiddenServicePort 143 127.0.0.1:$IMAP_PORT"
    echo "Log notice file $BASE/tor.log"
    if [ "$mode" = "bridge" ]; then
      echo "UseBridges 1"
      if [ -n "$BRIDGE_FP" ]; then
        echo "Bridge 127.0.0.1:$BRIDGE_PORT $BRIDGE_FP"
      else
        echo "Bridge 127.0.0.1:$BRIDGE_PORT"
      fi
    else
      sf="$(command -v snowflake-client 2>/dev/null || true)"
      if [ -z "$sf" ]; then
        echo "错误: 找不到 snowflake-client，无法生成 Snowflake 配置。" >&2
        exit 1
      fi
      echo "UseBridges 1"
      echo "ClientTransportPlugin snowflake exec $sf -url https://snowflake-broker.torproject.net/ -ice stun:stun.l.google.com:19302,stun:stun.antisip.com:3478,stun:stun.bluesip.net:3478,stun:stun.dus.net:3478,stun:stun.epygi.com:3478,stun:stun.sonetel.com:3478,stun:stun.uls.co.za:3478,stun:stun.voipgate.com:3478,stun:stun.voys.nl:3478 -log $BASE/snowflake-client.log"
      echo "Bridge snowflake 192.0.2.3:80 2B280B23E1107BB62ABFC40DDCC8824814F80A72"
    fi
  } > "$file"
  chmod 600 "$file"
}

if [ "$TOR_MODE" = "bridge" ]; then
  write_torrc "$BASE/torrc" bridge
  cp -f "$BASE/torrc" "$BASE/torrc.lanbridge.bak"
  if command -v snowflake-client >/dev/null 2>&1; then
    write_torrc "$BASE/torrc.snowflake.bak" snowflake
  else
    rm -f "$BASE/torrc.snowflake.bak"
  fi
else
  write_torrc "$BASE/torrc" snowflake
  cp -f "$BASE/torrc" "$BASE/torrc.snowflake.bak"
  rm -f "$BASE/torrc.lanbridge.bak"
fi

# ---------- 管理员账号 ----------
echo "==> 配置管理员..."
if [ ! -f "$BASE/admin.txt" ]; then
  printf '# 管理员名单：一行一个用户名\n%s\n' "$ADMIN_USER" > "$BASE/admin.txt"
else
  grep -qxF "$ADMIN_USER" "$BASE/admin.txt" 2>/dev/null || printf '%s\n' "$ADMIN_USER" >> "$BASE/admin.txt"
fi
chmod 600 "$BASE/admin.txt"

ADMIN_OUT="$(python3 - "$ADMIN_USER" "$ADMIN_PASS" <<'PY'
import sys, time, sqlite3, mail
user, pw = sys.argv[1].strip().lower(), sys.argv[2]
mail.init_db()
c = sqlite3.connect(mail.DB)
if c.execute("SELECT 1 FROM users WHERE name=?", (user,)).fetchone():
    print("ADMIN_EXISTS")
else:
    salt, h = mail.hash_pw(pw)
    c.execute("INSERT INTO users(name,salt,hash,created) VALUES(?,?,?,?)",
              (user, salt, h, time.time()))
    c.commit()
    codes = mail.gen_recovery_codes()
    mail.save_recovery_codes(user, codes)
    print("RECOVERY_CODES:" + ",".join(codes))
c.close()
PY
)"
RECOVERY_CODES=""
case "$ADMIN_OUT" in
  RECOVERY_CODES:*) RECOVERY_CODES="${ADMIN_OUT#RECOVERY_CODES:}" ;;
esac

# ---------- 开机自启 ----------
if [ "$DO_BOOT" = "y" ]; then
  echo "==> 配置 Termux:Boot 自启..."
  mkdir -p "$HOME/.termux/boot"
  cat > "$HOME/.termux/boot/onionpost.sh" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock 2>/dev/null || true
bash "$BASE/start.sh" >> "$BASE/boot.log" 2>&1
EOF
  chmod +x "$HOME/.termux/boot/onionpost.sh"
fi

# ---------- 启动服务 ----------
echo "==> 启动 Tor 与邮件服务..."
if [ ! -f "$BASE/start.sh" ]; then
  echo "错误: 缺少 start.sh" >&2
  exit 1
fi
bash "$BASE/start.sh" >/dev/null 2>&1 || true

ONION=""
for i in $(seq 1 60); do
  if [ -s "$BASE/hs/hostname" ]; then
    ONION="$(tr -d ' \r\n' < "$BASE/hs/hostname")"
  fi
  if [ -n "$ONION" ] && curl -sf -m 2 "http://127.0.0.1:$WEB_PORT/_health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

if [ -z "$ONION" ] || ! curl -sf -m 2 "http://127.0.0.1:$WEB_PORT/_health" >/dev/null 2>&1; then
  echo "警告: 服务未能正常启动，请检查日志：" >&2
  echo "  tail -n 30 $BASE/tor.log" >&2
  echo "  tail -n 30 $BASE/mail.log" >&2
  exit 1
fi

# ---------- 自动上报 ----------
ANN_STATUS="未开启"
if [ "$ANNOUNCE" = "1" ] && [ -n "$SEED" ]; then
  echo "==> 正在向种子目录节点上报（等待 Tor 连通，最长 ${ANN_WAIT} 秒）..."
  if do_announce "$SEED" "$ANN_WAIT"; then
    ANN_STATUS="已上报到种子节点"
  else
    ANN_STATUS="暂未上报成功，后台 worker 会每 10 分钟自动重试"
  fi
fi

if [ "$PUSH_GITHUB" = "1" ]; then
  push_github_mirror
fi

# ---------- 完成提示 ----------
echo
echo "========================================"
echo " Onion Post 安装完成"
echo "----------------------------------------"
echo " 邮件后缀: @$DOMAIN（已锁定，不可修改）"
echo " 洋葱地址: $ONION（由隐藏服务密钥决定，不可修改）"
echo " 管理员:   $ADMIN_USER"
echo " 本机端口: Web $WEB_PORT / SMTP $SMTP_PORT / POP3 $POP3_PORT / IMAP $IMAP_PORT / Tor SOCKS $TOR_SOCKS"
echo " 对外端口: Web $EXT_WEB / SMTP $EXT_SMTP"
echo " 联邦策略: $POLICY"
echo " 公共目录: $ANN_STATUS"
if [ -n "$SEED" ]; then echo " 种子节点: $SEED"; fi
if [ "$AUTO_PEERS" = "1" ]; then echo " 自动同步: 已启用"; fi
if [ "$DO_BOOT" = "y" ]; then echo " 开机自启: 已写入 ~/.termux/boot/onionpost.sh"; fi
echo "----------------------------------------"
echo " 邮箱地址: 用户名@$DOMAIN  或  用户名@$ONION"
echo " 网页访问: 用 Tor Browser 打开 http://$ONION/"
if [ -n "$RECOVERY_CODES" ]; then
  echo "----------------------------------------"
  echo " 管理员恢复码（请立即离线保存，只显示这一次）："
  printf '%s' "$RECOVERY_CODES" | tr ',' '\n' | sed 's/^/   /'
  echo
  echo " 管理员初始密码: $ADMIN_PASS"
fi
echo "----------------------------------------"
echo " 常用命令:"
echo "   cd $BASE && bash start.sh"
echo "   tail -f $BASE/mail.log $BASE/tor.log"
echo "   bash $BASE/backup.sh ~/onion-backups"
echo "   bash $BASE/uninstall.sh            # 一键卸载（先备份，再停止服务并清理运行时）"
echo " 注意: 请备份 hs/（洋葱地址）与 fed/key.json（联邦身份），丢失后无法恢复。"
if command -v termux-wake-lock >/dev/null 2>&1 || [ -d /data/data/com.termux ]; then
  echo "----------------------------------------"
  echo " 手机后台设置（防止锁屏后 Termux 被系统杀掉）："
  echo "   1. 系统设置 → 应用 → Termux → 电池 → 允许后台活动 / 不受限制"
  echo "   2. 允许 Termux 自启动、关联启动、后台运行（不同品牌名称不同）"
  echo "   3. 最近任务里锁定 Termux，避免一键清理"
  echo "   4. 关闭省电模式/超级省电/深度睡眠；长期做节点建议保持充电"
  echo "   5. 允许 Wi-Fi/移动网络后台联网，避免锁屏后 Tor 断线"
  echo "   6. 需要重启后自动恢复：安装并打开一次 Termux:Boot"
  echo "   start.sh 已自动执行 termux-wake-lock。"
fi
echo "========================================"
