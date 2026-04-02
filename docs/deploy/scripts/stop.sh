#!/bin/bash
# AAOS停止脚本

echo "停止AAOS..."

# 通过systemd停止
sudo systemctl stop aaos 2>/dev/null || true

# 或直接kill进程
pkill -f "uvicorn aaos.main:app" 2>/dev/null || true

echo "AAOS已停止"