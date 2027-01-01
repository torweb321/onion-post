#!/usr/bin/env bash
# Onion Post 看门狗：健康检查 + 自动重启 + 日志轮转
set -u
BASE="$(cd "$(dirname "$0")" && pwd)"
cd "$BASE"
LOG="$BASE/watchdog.log"
PORT="$(grep -E '^MAIL_PORT=' "$BASE/config.env" 2>/dev/null | tail -n 1 | cut -d= -f2- | tr -dc '0-9')"
PORT="${PORT:-8100}"
while true; do
  if ! curl -sf -m 5 "http://127.0.0.1:$PORT/_health" 2>/dev/null | grep -q ok; then
    echo "$(date '+%F %T') health check failed, restarting" >> "$LOG"
    bash "$BASE/start.sh" >> "$LOG" 2>&1 || true
  fi
  # 网络模式智能切换（网桥可用则用网桥，否则 Snowflake）
  if [ -f "$BASE/netmode.sh" ]; then
    bash "$BASE/netmode.sh" >> "$BASE/netmode.log" 2>&1 &
  fi
  # 每天一次：彻底删除垃圾箱中超过 7 天的邮件
  today=$(( $(date +%s) / 86400 ))
  if [ "$today" != "$(cat "$BASE/.purgeday" 2>/dev/null || echo 0)" ]; then
    python3 "$BASE/admin_cli.py" autopurge 7 >> "$BASE/autopurge.log" 2>&1 \
      && echo "$today" > "$BASE/.purgeday"
  fi
  for f in mail.log tor.log snowflake-client.log watchdog.log netmode.log autopurge.log admin_audit.log sync-directory.log; do
    if [ -f "$f" ]; then
      sz=$(wc -c < "$f" 2>/dev/null || echo 0)
      if [ "$sz" -gt 5242880 ]; then
        mv -f "$f" "$f.1"
        : > "$f"
        echo "$(date '+%F %T') rotated $f" >> "$LOG"
      fi
    fi
  done
  sleep 60
done
