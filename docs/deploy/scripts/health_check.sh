#!/bin/bash
# AAOS健康检查脚本

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "=== AAOS 健康检查 ==="
echo ""

# 1. 检查AAOS服务
echo -n "AAOS服务: "
if systemctl is-active --quiet aaos; then
    echo -e "${GREEN}运行中${NC}"
else
    echo -e "${RED}未运行${NC}"
fi

# 2. 检查API健康
echo -n "API健康: "
if curl -s http://localhost:8000/health | grep -q "healthy"; then
    echo -e "${GREEN}正常${NC}"
else
    echo -e "${RED}异常${NC}"
fi

# 3. 检查Redis
echo -n "Redis: "
if redis-cli ping 2>/dev/null | grep -q "PONG"; then
    echo -e "${GREEN}正常${NC}"
else
    echo -e "${RED}异常${NC}"
fi

# 4. 检查Nginx
echo -n "Nginx: "
if systemctl is-active --quiet nginx; then
    echo -e "${GREEN}运行中${NC}"
else
    echo -e "${RED}未运行${NC}"
fi

# 5. 检查内存
echo ""
echo "=== 系统资源 ==="
MEMORY=$(free | awk '/Mem:/ {printf "%.1f", $3/$2 * 100}')
echo -n "内存使用: ${MEMORY}% "
if (( $(echo "$MEMORY > 90" | bc -l) )); then
    echo -e "${RED}(紧急)${NC}"
elif (( $(echo "$MEMORY > 80" | bc -l) )); then
    echo -e "${YELLOW}(警告)${NC}"
else
    echo -e "${GREEN}(正常)${NC}"
fi

# 6. 检查磁盘
DISK=$(df -h / | awk 'NR==2 {print $5}' | sed 's/%//')
echo -n "磁盘使用: ${DISK}% "
if [ "$DISK" -gt 90 ]; then
    echo -e "${RED}(紧急)${NC}"
elif [ "$DISK" -gt 80 ]; then
    echo -e "${YELLOW}(警告)${NC}"
else
    echo -e "${GREEN}(正常)${NC}"
fi

# 7. 检查温度（树莓派）
if command -v vcgencmd &> /dev/null; then
    TEMP=$(vcgencmd measure_temp | awk -F= '{print $2}' | sed "s/'C//")
    echo -n "CPU温度: ${TEMP}°C "
    if (( $(echo "$TEMP > 80" | bc -l) )); then
        echo -e "${RED}(紧急)${NC}"
    elif (( $(echo "$TEMP > 70" | bc -l) )); then
        echo -e "${YELLOW}(警告)${NC}"
    else
        echo -e "${GREEN}(正常)${NC}"
    fi
fi

# 8. 检查数据库
echo ""
echo -n "数据库大小: "
if [ -f /opt/aaos/data/db/aaos.db ]; then
    SIZE=$(du -h /opt/aaos/data/db/aaos.db | cut -f1)
    echo -e "${GREEN}${SIZE}${NC}"
else
    echo -e "${YELLOW}未找到${NC}"
fi

# 9. 获取详细资源状态
echo ""
echo "=== 详细资源状态 ==="
curl -s http://localhost:8000/health/resources 2>/dev/null | python3 -m json.tool 2>/dev/null || echo "无法获取"

echo ""
echo "=== 检查完成 ==="