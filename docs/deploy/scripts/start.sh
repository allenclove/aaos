#!/bin/bash
# AAOS启动脚本

set -e

cd /opt/aaos/aaos

# 激活虚拟环境
source venv/bin/activate

# 检查环境变量
if [ ! -f /opt/aaos/config/aaos.env ]; then
    echo "错误: 配置文件不存在 /opt/aaos/config/aaos.env"
    exit 1
fi

# 检查API Key
if grep -q "your-api-key-here" /opt/aaos/config/aaos.env; then
    echo "警告: 请先在 /opt/aaos/config/aaos.env 中配置 ANTHROPIC_API_KEY"
fi

# 检查Redis
if ! redis-cli ping > /dev/null 2>&1; then
    echo "启动Redis..."
    sudo systemctl start redis-server
fi

# 创建必要目录
mkdir -p /opt/aaos/data/db
mkdir -p /opt/aaos/data/logs
mkdir -p /opt/aaos/data/cache

# 启动服务
echo "启动AAOS..."
exec uvicorn aaos.main:app --host 127.0.0.1 --port 8000