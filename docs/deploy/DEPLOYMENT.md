# AAOS 部署配置指南

**目标环境**: Raspberry Pi 4
**部署模式**: 本地部署 + frp外网穿透
**访问方式**: 内网IP直接访问 / 外网通过frp

---

## 1. 系统要求

### 1.1 硬件要求

| 项目 | 最低要求 | 推荐配置 |
|------|----------|----------|
| 型号 | Raspberry Pi 4 | Raspberry Pi 4 8GB |
| 内存 | 4GB | 8GB |
| 存储 | 32GB SD卡 | 64GB+ SD卡 或 SSD |
| 散热 | 被动散热 | 主动散热（风扇） |

### 1.2 软件要求

- Raspberry Pi OS (64-bit) 或 Ubuntu 22.04
- Python 3.11+
- 已配置frp客户端

---

## 2. 安装步骤

### 2.1 安装系统依赖

```bash
# 更新系统
sudo apt update && sudo apt upgrade -y

# 安装Python 3.11
sudo apt install -y python3.11 python3.11-venv python3-pip

# 安装Redis
sudo apt install -y redis-server

# 安装Nginx
sudo apt install -y nginx

# 安装其他依赖
sudo apt install -y git curl
```

### 2.2 创建目录结构

```bash
# 创建应用目录
sudo mkdir -p /opt/aaos/{data/db,data/logs,data/cache,web,config,scripts}

# 设置权限
sudo chown -R $USER:$USER /opt/aaos
```

### 2.3 克隆代码

```bash
cd /opt/aaos
git clone <repository-url> aaos
cd aaos
```

### 2.4 创建虚拟环境

```bash
python3.11 -m venv venv
source venv/bin/activate
pip install -e .
```

### 2.5 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入 ANTHROPIC_API_KEY
```

### 2.6 初始化数据库

```bash
python -c "from aaos.services.database import Database; import asyncio; asyncio.run(Database().create_tables())"
```

---

## 3. 服务配置

### 3.1 Redis配置

编辑 `/etc/redis/redis.conf`:

```conf
# 内存限制
maxmemory 128mb
maxmemory-policy allkeys-lru

# 减少持久化频率（SD卡保护）
save 900 1
save 300 10
save 60 10000

# 禁用AOF（减少写入）
appendonly no
```

重启Redis:
```bash
sudo systemctl restart redis-server
sudo systemctl enable redis-server
```

### 3.2 Nginx配置

复制配置文件:
```bash
sudo cp /opt/aaos/config/nginx.conf /etc/nginx/sites-available/aaos
sudo ln -s /etc/nginx/sites-available/aaos /etc/nginx/sites-enabled/
sudo rm /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

### 3.3 Systemd服务

复制服务文件:
```bash
sudo cp /opt/aaos/config/aaos.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable aaos
sudo systemctl start aaos
```

---

## 4. 验证部署

### 4.1 检查服务状态

```bash
# 检查AAOS服务
sudo systemctl status aaos

# 检查Redis
redis-cli ping

# 检查Nginx
curl http://localhost/health
```

### 4.2 访问Web界面

- 内网访问: `http://<树莓派IP>/`
- 查看健康状态: `http://<树莓派IP>/health`

---

## 5. frp配置（参考）

你的frpc.ini示例:

```ini
[common]
server_addr = <你的frp服务器IP>
server_port = 7000

[aaos-web]
type = http
local_ip = 127.0.0.1
local_port = 80
custom_domains = <你的域名或使用tcp模式>
```

---

## 6. 日常维护

### 6.1 查看日志

```bash
# 查看AAOS日志
journalctl -u aaos -f

# 查看Nginx日志
tail -f /var/log/nginx/access.log
```

### 6.2 重启服务

```bash
sudo systemctl restart aaos
```

### 6.3 更新代码

```bash
cd /opt/aaos/aaos
git pull
source venv/bin/activate
pip install -e .
sudo systemctl restart aaos
```

---

**文档版本**: v1.0
**更新日期**: 2026-04-02