#!/usr/bin/env bash
# Onion Post 看门狗：健康检查 + 自动重启 + 日志轮转
set -u
BASE="$(cd "$(dirname "$0")" && pwd)"
cd "$BASE"
LOG="$BASE/watchdog.log"
PORT="$(grep -E '^MAIL_PORT=' "$BASE/config.env" 2>/dev/null | tail -n 1 | cut -d= -f2- | tr -dc '0-9')"
PORT="${PORT:-8100}"
while true; do
  healthy=0
  for _ in 1 2 3; do
    if curl -sf -m 5 "http://127.0.0.1:$PORT/_health" 2>/dev/null | grep -q ok; then
      healthy=1
      break
    fi
    sleep 2
  done
  if [ "$healthy" != "1" ]; then
    echo "$(date '+%F %T') health check failed, restarting" >> "$LOG"
    if [ -f "$BASE/notify.py" ]; then
      python3 "$BASE/notify.py" --cooldown 1800 "服务异常" "健康检查失败，正在重启（端口 $PORT）" >/dev/null 2>&1 || true
    fi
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
  # 每天一次：自动备份（本地保留 10 份；有公钥时生成 age 加密副本）
  if [ "$today" != "$(cat "$BASE/.backupday" 2>/dev/null || echo 0)" ]; then
    if bash "$BASE/backup.sh" "$HOME/onion-backups" >> "$BASE/backup.log" 2>&1; then
      echo "$today" > "$BASE/.backupday"
    else
      echo "$(date '+%F %T') backup failed" >> "$BASE/backup.log"
      if [ -f "$BASE/notify.py" ]; then
        python3 "$BASE/notify.py" --cooldown 1800 "备份失败" "每日自动备份失败，请检查 backup.log" >/dev/null 2>&1 || true
      fi
    fi
  fi
  # 电脑端：定期把手机加密备份同步到私有仓库
  if [ -x "$BASE/tools/backup-sync.sh" ]; then
    now=$(date +%s)
    last_sync=$(cat "$BASE/.backupsynctime" 2>/dev/null || echo 0)
    if [ $((now - last_sync)) -ge 900 ]; then
      echo "$now" > "$BASE/.backupsynctime"
      bash "$BASE/tools/backup-sync.sh" >> "$BASE/backup-sync.log" 2>&1 || true
    fi
  fi
  for f in mail.log tor.log snowflake-client.log watchdog.log netmode.log autopurge.log admin_audit.log sync-directory.log backup.log backup-sync.log; do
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
