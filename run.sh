#!/usr/bin/env bash
# Xiaomi-OCR-0 App 一键启停（macOS/Linux 薄壳；venv 与依赖逻辑统一在 bootstrap.py）
#   ./run.sh [server.py 参数...]                        启动（默认 :8790 并自动开浏览器）
#   ./run.sh --stop                                     手动关闭 web 服务 + llama-server
#   ./run.sh --stop --app-only                          只关 web 服务，保留 llama-server（下次复用）
#   ./run.sh --stop --model-only                        只关 llama-server
# 端口覆盖：PORT（默认 8790）APP_LLAMA_PORT（默认 8190），Windows 无本脚本（见 README 关闭说明）
set -uo pipefail
cd "$(dirname "$0")"
PYTHON=${PYTHON:-python3}

# ── 关闭模式：按端口找“监听”进程（-sTCP:LISTEN 绝不误杀浏览器等客户端），逐级升级信号 ──
find_pid() {
  local port=$1
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -ti "tcp:$port" -sTCP:LISTEN 2>/dev/null
  elif command -v ss >/dev/null 2>&1; then
    ss -ltnp "sport = :$port" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u
  elif command -v fuser >/dev/null 2>&1; then
    fuser "$port/tcp" 2>/dev/null | tr -s ' \t' ' '
  fi
}

stop_port() {
  local port=$1 label=$2 pids sig
  pids=$(find_pid "$port")
  [ -z "$pids" ] && { echo "[stop] $label (:$port) 未在运行"; return 0; }
  # SIGINT（与 Ctrl+C 相同清理路径）→ SIGTERM → SIGKILL，每级等 5 秒
  for sig in INT TERM KILL; do
    echo "[stop] $label (:$port) pid ${pids}，发送 SIG$sig …"
    kill -"$sig" $pids 2>/dev/null
    for _ in 1 2 3 4 5; do
      sleep 1
      pids=$(find_pid "$port")
      [ -z "$pids" ] && { echo "[stop] $label (:$port) 已停止"; return 0; }
    done
  done
  echo "[stop] $label (:$port) 仍未能停止，请手动检查"
  return 1
}

if [ "${1:-}" = "--stop" ]; then
  shift
  PORT=${PORT:-8790}
  LLAMA_PORT=${APP_LLAMA_PORT:-8190}
  mode=all
  case "${1:-}" in
    --app-only)   mode=app ;;
    --model-only) mode=model ;;
    "")           ;;
    *) echo "用法: ./run.sh --stop [--app-only | --model-only]"; exit 2 ;;
  esac
  rc=0
  [ "$mode" != model ] && { stop_port "$PORT" "app" || rc=1; }
  [ "$mode" != app ]   && { stop_port "$LLAMA_PORT" "llama-server" || rc=1; }
  exit $rc
fi

# ── 启动模式 ──
if [ "$#" -eq 0 ]; then
  exec "$PYTHON" bootstrap.py --port "${PORT:-8790}" --open
else
  exec "$PYTHON" bootstrap.py "$@"
fi
