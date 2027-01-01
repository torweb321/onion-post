#!/data/data/com.termux/files/usr/bin/bash
# 智能切换：PC 网桥(adb reverse 9001) 可用优先用网桥，不可用自动退回 Snowflake
# 由 watchdog.sh 每分钟调用一次；带连续确认 + 冷却，避免来回抖动
set -u
BASE="$(cd "$(dirname "$0")" && pwd)"
cd "$BASE" || exit 1
LOG="$BASE/netmode.log"
STATE="$BASE/.netmode"      # lan | snow
STREAK="$BASE/.netstreak"   # "<want>:<count>"
STAMP="$BASE/.netstamp"     # 上次切换时间
PORT="${BRIDGE_PORT:-9001}"
if [ -f "$BASE/config.env" ]; then
cfgp="$(grep -E '^BRIDGE_PORT=' "$BASE/config.env" 2>/dev/null | tail -n 1 | cut -d= -f2- | tr -dc '0-9')"
  [ -n "$cfgp" ] && PORT="$cfgp"
fi
COOLDOWN="${NETMODE_COOLDOWN:-600}"   # 两次切换最小间隔(秒)
CONFIRM="${NETMODE_CONFIRM:-2}"       # 需要连续几次探测结果一致才切
# 只有同时准备了 Snowflake 与局域网网桥两份配置时才做自动切换
[ -f "$BASE/torrc.lanbridge.bak" ] && [ -f "$BASE/torrc.snowflake.bak" ] || exit 0

probe() {
  if timeout 3 bash -c "exec 3<>/dev/tcp/127.0.0.1/$PORT" 2>/dev/null; then
    echo lan
  else
    echo snow
  fi
}

want="$(probe)"

cur="$(cat "$STATE" 2>/dev/null || true)"
if [ -z "$cur" ]; then
  if grep -q "Bridge 127.0.0.1:$PORT" torrc 2>/dev/null; then cur=lan; else cur=snow; fi
  echo "$cur" > "$STATE"
fi

# 当前状态已经对了：清掉连击计数
if [ "$want" = "$cur" ]; then
  echo "$want:0" > "$STREAK"
  exit 0
fi

# 连续确认
last="$(cat "$STREAK" 2>/dev/null || true)"
lw="${last%%:*}"; lc="${last##*:}"
case "$lc" in ''|*[!0-9]*) lc=0 ;; esac
if [ "$lw" = "$want" ]; then lc=$((lc + 1)); else lw="$want"; lc=1; fi
echo "$lw:$lc" > "$STREAK"
[ "$lc" -ge "$CONFIRM" ] || exit 0

# 冷却
now="$(date +%s)"
prev="$(cat "$STAMP" 2>/dev/null || echo 0)"
case "$prev" in ''|*[!0-9]*) prev=0 ;; esac
if [ $((now - prev)) -lt "$COOLDOWN" ]; then exit 0; fi

# 切换
if [ "$want" = lan ]; then
  [ -f torrc.lanbridge.bak ] || { echo "$(date '+%F %T') missing torrc.lanbridge.bak" >> "$LOG"; exit 1; }
  cp -f torrc.lanbridge.bak torrc
else
  [ -f torrc.snowflake.bak ] || { echo "$(date '+%F %T') missing torrc.snowflake.bak" >> "$LOG"; exit 1; }
  cp -f torrc.snowflake.bak torrc
fi
echo "$want" > "$STATE"
echo "$now" > "$STAMP"
echo "$(date '+%F %T') switch $cur -> $want" >> "$LOG"

# 只重启 tor，不动 mail.py；隐藏服务用同一个 DataDirectory，共识缓存可复用
[ -f tor.pid ] && kill "$(cat tor.pid)" 2>/dev/null
rm -f tor.pid
sleep 2
bash "$BASE/start.sh" >> "$LOG" 2>&1 || true
exit 0
