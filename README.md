# AAOS - Autonomous AI Operations System

> 让AI成为服务器的引擎，人类成为方向盘。

AAOS是一个完全由AI驱动运行的自治系统，运行在Raspberry Pi 4上。人类只需提供方向性建议，AI负责实现、部署和运维整个软件系统。

## ✨ 核心特性

### 🔺 三角验证架构
- **Builder** - 执行Agent，负责任务构建
- **Auditor** - 验证Agent，负责挑刺审查（信息隔离）
- **Judge** - 仲裁Agent，负责质量评分和最终裁决

防止AI自我欺骗，确保交付质量。

### 🧠 决策大脑
- 目标分解与调度
- 人类干预信号处理（stop/redirect/feedback）
- 决策历史记录

### 🛡️ Guardian守护进程
- 资源监控（内存/磁盘/CPU温度）
- 自动保护和告警
- 为Raspberry Pi优化的资源阈值

### 🚀 远程部署
- SSH连接池管理
- 一键部署与回滚
- 安全的路径验证

### 🌐 Web Dashboard
- 实时状态监控
- 目标提交界面
- WebSocket实时通信

## 📦 安装

```bash
# 克隆仓库
git clone https://github.com/YOUR_USERNAME/aaos.git
cd aaos

# 安装依赖
pip install -e ".[dev]"

# 配置环境变量
cp .env.example .env
# 编辑.env，填入ANTHROPIC_API_KEY
```

## 🚀 快速启动

```bash
# 启动服务
uvicorn aaos.main:app --host 0.0.0.0 --port 8000

# 访问Dashboard
open http://localhost:8000
```

## 📁 项目结构

```
src/aaos/
├── agents/           # Agent模块
│   ├── base.py       # Agent基类
│   ├── concrete.py   # Builder/Auditor/Judge实现
│   └── prompts.py    # 提示词定义
├── brain/            # 决策大脑
│   └── decision_brain.py
├── core/             # 核心模块
│   ├── message_types.py
│   ├── message_queue.py
│   └── triangle_verification.py
├── deployment/       # 部署模块
│   ├── ssh_manager.py
│   └── deployer.py
├── guardian/         # 守护进程
│   ├── core.py
│   └── actions.py
├── services/         # 服务模块
│   ├── database.py
│   ├── resource_monitor.py
│   └── agent_pool.py
├── config.py         # 配置
└── main.py           # FastAPI入口
```

## 🔧 配置

在`.env`文件中配置：

```env
# 必需
ANTHROPIC_API_KEY=your_api_key_here

# 可选
CLAUDE_MODEL_MAIN=claude-sonnet-4-6-20250514
REDIS_URL=redis://localhost:6379/0
DATABASE_PATH=data/db/aaos.db

# 资源阈值（Raspberry Pi优化）
MEMORY_WARNING_PERCENT=70.0
MEMORY_CRITICAL_PERCENT=85.0
```

## 🧪 测试

```bash
# 运行所有测试
pytest tests/

# 运行单元测试
pytest tests/unit/

# 查看覆盖率
pytest --cov=src --cov-report=term-missing
```

## 🏗️ 架构图

```
                    ┌─────────────────┐
                    │   Human Input   │
                    │  (方向盘/建议)   │
                    └────────┬────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │  Decision Brain │
                    │   (决策大脑)     │
                    └────────┬────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
        ┌──────────┐  ┌──────────┐  ┌──────────┐
        │ Builder  │──│ Auditor  │──│  Judge   │
        │ (构建者) │  │ (验证者) │  │ (仲裁者) │
        └──────────┘  └──────────┘  └──────────┘
              │              │              │
              └──────────────┼──────────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │    Guardian     │
                    │   (守护进程)     │
                    └────────┬────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │  Raspberry Pi   │
                    │    (引擎/硬件)   │
                    └─────────────────┘
```

## 📝 API端点

| 端点 | 方法 | 描述 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/brain/status` | GET | 大脑状态 |
| `/brain/goal` | POST | 提交目标 |
| `/brain/signal` | POST | 发送干预信号 |
| `/ws` | WebSocket | 实时通信 |
| `/` | GET | Web Dashboard |

## 🤝 贡献

欢迎贡献！请查看 [CONTRIBUTING.md](CONTRIBUTING.md) 了解详情。

## 📄 许可证

MIT License - 详见 [LICENSE](LICENSE)

## 🙏 致谢

- [Anthropic](https://www.anthropic.com/) - Claude API
- [FastAPI](https://fastapi.tiangolo.com/) - Web框架
- [asyncssh](https://github.com/ronf/asyncssh) - SSH异步库