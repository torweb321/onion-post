#!/usr/bin/env bash
# Onion Post 启动脚本：启动 Tor、邮件服务与看门狗
cd "$(dirname "$0")" || exit 1
BASE="$PWD"
termux-wake-lock 2>/dev/null || true
if [ -f tor.pid ] && kill -0 "$(cat tor.pid)" 2>/dev/null; then
  echo "tor already running"
else
  nohup tor -f "$BASE/torrc" >> "$BASE/tor.log" 2>&1 &
  echo $! > tor.pid
fi
sleep 2
if [ -f mail.pid ] && kill -0 "$(cat mail.pid)" 2>/dev/null; then
  echo "mail already running"
else
  nohup python3 mail.py >> mail.log 2>&1 &
  echo $! > mail.pid
fi
if [ -f watchdog.pid ] && kill -0 "$(cat watchdog.pid)" 2>/dev/null; then
  :
else
  nohup bash watchdog.sh >> watchdog.log 2>&1 &
  echo $! > watchdog.pid
fi
