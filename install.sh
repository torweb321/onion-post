#!/usr/bin/env bash
# Onion Post 通用一键安装入口（Termux / Linux / macOS 等命令行环境）
exec bash "$(cd "$(dirname "$0")" && pwd)/install-termux.sh" "$@"
