# src/aaos/main.py
"""AAOS主应用 - FastAPI入口"""
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from contextlib import asynccontextmanager
from typing import Optional
from pydantic import BaseModel, ValidationError
import asyncio
import structlog

from aaos.config import get_settings
from aaos.brain.decision_brain import DecisionBrain
from aaos.guardian.core import Guardian
from aaos.services.resource_monitor import ResourceMonitor


logger = structlog.get_logger()


# 全局实例
brain: Optional[DecisionBrain] = None
guardian: Optional[Guardian] = None
resource_monitor: Optional[ResourceMonitor] = None
_broadcast_task: Optional[asyncio.Task] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global brain, guardian, resource_monitor, _broadcast_task
    settings = get_settings()

    # Startup - 验证关键配置
    if not settings.anthropic_api_key:
        logger.error("api_key_missing")
        raise RuntimeError("ANTHROPIC_API_KEY must be set in environment or .env file")

    logger.info("aaos_starting", mode=settings.deployment_mode)

    resource_monitor = ResourceMonitor()
    await resource_monitor.start()

    brain = DecisionBrain()

    if settings.guardian_enabled:
        # 传递共享的resource_monitor实例
        guardian = Guardian(resource_monitor=resource_monitor)
        await guardian.start()

    # 启动状态广播任务
    _broadcast_task = asyncio.create_task(broadcast_status())

    logger.info("aaos_started")

    yield

    # Shutdown
    logger.info("aaos_stopping")

    if _broadcast_task:
        _broadcast_task.cancel()

    if guardian:
        await guardian.stop()
    await resource_monitor.stop()

    logger.info("aaos_stopped")


app = FastAPI(
    title="AAOS",
    description="Autonomous AI Operations System",
    version="0.1.0",
    lifespan=lifespan,
)


# ==================== API Models ====================

class GoalRequest(BaseModel):
    goal: str


class HumanSignal(BaseModel):
    type: str  # stop, redirect, feedback
    content: Optional[str] = None


class DeployRequest(BaseModel):
    host: str
    username: str = "root"
    password: Optional[str] = None
    private_key_path: Optional[str] = None
    deploy_path: str = "/opt/aaos"


# ==================== Health & Status ====================

@app.get("/health")
async def health_check():
    return {"status": "healthy"}


@app.get("/health/resources")
async def resource_status():
    """获取资源状态"""
    if not resource_monitor:
        raise HTTPException(503, "Resource monitor not initialized")
    return await resource_monitor.get_status()


@app.get("/health/guardian")
async def guardian_status():
    """获取守护进程状态"""
    if not guardian:
        return {"enabled": False}
    return await guardian.get_status()


# ==================== Brain API ====================

@app.get("/brain/status")
async def brain_status():
    """获取决策大脑状态"""
    if not brain:
        raise HTTPException(503, "Brain not initialized")
    return brain.get_status()


@app.post("/brain/goal")
async def submit_goal(request: GoalRequest):
    """提交目标给决策大脑"""
    if not brain:
        raise HTTPException(503, "Brain not initialized")

    # 异步处理目标
    asyncio.create_task(brain.process_goal(request.goal))

    return {
        "accepted": True,
        "goal": request.goal[:100],
        "state": brain.state.value,
    }


@app.post("/brain/signal")
async def send_signal(signal: HumanSignal):
    """发送人类干预信号"""
    if not brain:
        raise HTTPException(503, "Brain not initialized")

    result = await brain.handle_human_signal(signal.model_dump())
    return result


@app.get("/brain/history")
async def get_history(limit: int = 10):
    """获取决策历史"""
    if not brain:
        raise HTTPException(503, "Brain not initialized")
    return brain.get_decision_history(limit)


# ==================== Deployment API ====================

@app.get("/deployment/servers")
async def list_servers():
    """列出已配置的服务器"""
    # 简化版本：返回空列表
    return {"servers": []}


@app.post("/deployment/deploy")
async def deploy_to_server(request: DeployRequest):
    """部署到服务器"""
    from aaos.deployment.deployer import Deployer, DeployConfig

    deployer = Deployer()
    config = DeployConfig(
        server_host=request.host,
        username=request.username,
        password=request.password,
        private_key_path=request.private_key_path,
        deploy_path=request.deploy_path,
    )

    # 获取服务器状态
    status = await deployer.get_server_status(config)
    return status


# ==================== WebSocket ====================

class WebSocketMessage(BaseModel):
    """WebSocket消息模型"""
    type: str
    goal: Optional[str] = None
    content: Optional[str] = None


class ConnectionManager:
    """WebSocket连接管理器"""

    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info("websocket_connected", total=len(self.active_connections))

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        logger.info("websocket_disconnected", total=len(self.active_connections))

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.warning("broadcast_failed", error=str(e))


manager = ConnectionManager()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket端点 - 实时通信"""
    await manager.connect(websocket)

    try:
        while True:
            data = await websocket.receive_json()

            # 验证消息格式
            try:
                msg = WebSocketMessage.model_validate(data)
            except ValidationError as e:
                await websocket.send_json({
                    "type": "error",
                    "message": f"Invalid message format: {e.errors()}"
                })
                continue

            # 处理不同类型的消息
            if msg.type == "ping":
                await websocket.send_json({"type": "pong"})

            elif msg.type == "goal":
                if brain and msg.goal:
                    asyncio.create_task(brain.process_goal(msg.goal))
                    await websocket.send_json({"type": "goal_accepted"})

            elif msg.type == "signal":
                if brain:
                    result = await brain.handle_human_signal(msg.model_dump())
                    await websocket.send_json({"type": "signal_result", "result": result})

            else:
                await websocket.send_json({"type": "error", "message": f"Unknown type: {msg.type}"})

    except WebSocketDisconnect:
        manager.disconnect(websocket)


async def broadcast_status():
    """广播状态更新"""
    while True:
        if brain and manager.active_connections:
            status = brain.get_status()
            await manager.broadcast({"type": "status", "data": status})

        await asyncio.sleep(5)


# ==================== Static Files ====================

# 挂载静态文件（如果存在）
# app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    """返回简单的管理界面"""
    return """
<!DOCTYPE html>
<html>
<head>
    <title>AAOS Dashboard</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        * { box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 0; padding: 20px;
            background: #f5f5f5;
        }
        .container { max-width: 1200px; margin: 0 auto; }
        h1 { color: #333; }
        .card {
            background: white;
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 20px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .status { display: flex; gap: 20px; flex-wrap: wrap; }
        .status-item {
            flex: 1;
            min-width: 150px;
            padding: 15px;
            background: #f9f9f9;
            border-radius: 4px;
        }
        .status-item h3 { margin: 0 0 10px 0; color: #666; font-size: 14px; }
        .status-item .value { font-size: 24px; font-weight: bold; color: #333; }
        input, textarea {
            width: 100%;
            padding: 10px;
            border: 1px solid #ddd;
            border-radius: 4px;
            margin-bottom: 10px;
        }
        button {
            background: #007bff;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 4px;
            cursor: pointer;
        }
        button:hover { background: #0056b3; }
        button.danger { background: #dc3545; }
        button.danger:hover { background: #c82333; }
        #log {
            background: #1e1e1e;
            color: #d4d4d4;
            padding: 15px;
            border-radius: 4px;
            height: 300px;
            overflow-y: auto;
            font-family: monospace;
            font-size: 13px;
        }
        .log-entry { margin-bottom: 5px; }
        .log-info { color: #4ec9b0; }
        .log-warn { color: #dcdcaa; }
        .log-error { color: #f14c4c; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🤖 AAOS Dashboard</h1>

        <div class="card">
            <h2>系统状态</h2>
            <div class="status" id="status">
                <div class="status-item">
                    <h3>大脑状态</h3>
                    <div class="value" id="brain-state">-</div>
                </div>
                <div class="status-item">
                    <h3>内存使用</h3>
                    <div class="value" id="memory">-</div>
                </div>
                <div class="status-item">
                    <h3>磁盘使用</h3>
                    <div class="value" id="disk">-</div>
                </div>
                <div class="status-item">
                    <h3>CPU温度</h3>
                    <div class="value" id="temp">-</div>
                </div>
            </div>
        </div>

        <div class="card">
            <h2>目标输入</h2>
            <textarea id="goal-input" rows="3" placeholder="输入你的目标..."></textarea>
            <button onclick="submitGoal()">提交目标</button>
            <button class="danger" onclick="stopExecution()">停止执行</button>
        </div>

        <div class="card">
            <h2>执行日志</h2>
            <div id="log"></div>
        </div>
    </div>

    <script>
        const ws = new WebSocket(`ws://${location.host}/ws`);

        ws.onopen = () => log('WebSocket连接成功', 'info');
        ws.onclose = () => log('WebSocket连接关闭', 'warn');
        ws.onerror = (e) => log('WebSocket错误', 'error');

        ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            if (data.type === 'status') {
                updateStatus(data.data);
            } else if (data.type === 'goal_accepted') {
                log('目标已接受', 'info');
            }
        };

        function log(message, level = 'info') {
            const logDiv = document.getElementById('log');
            const entry = document.createElement('div');
            entry.className = `log-entry log-${level}`;
            entry.textContent = `[${new Date().toLocaleTimeString()}] ${message}`;
            logDiv.appendChild(entry);
            logDiv.scrollTop = logDiv.scrollHeight;
        }

        function updateStatus(data) {
            document.getElementById('brain-state').textContent = data.state || '-';
        }

        async function submitGoal() {
            const goal = document.getElementById('goal-input').value;
            if (!goal) return;

            try {
                const resp = await fetch('/brain/goal', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ goal })
                });
                const data = await resp.json();
                log(`目标已提交: ${goal.substring(0, 50)}...`, 'info');
            } catch (e) {
                log('提交失败: ' + e.message, 'error');
            }
        }

        async function stopExecution() {
            try {
                await fetch('/brain/signal', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ type: 'stop' })
                });
                log('已发送停止信号', 'warn');
            } catch (e) {
                log('发送失败: ' + e.message, 'error');
            }
        }

        // 定期刷新资源状态
        setInterval(async () => {
            try {
                const resp = await fetch('/health/resources');
                const data = await resp.json();

                document.getElementById('memory').textContent =
                    data.memory_percent ? `${data.memory_percent.toFixed(1)}%` : '-';
                document.getElementById('disk').textContent =
                    data.disk_percent ? `${data.disk_percent.toFixed(1)}%` : '-';
                document.getElementById('temp').textContent =
                    data.temperature ? `${data.temperature.toFixed(1)}°C` : '-';
            } catch (e) {}
        }, 5000);

        // 初始加载
        log('AAOS Dashboard 已加载', 'info');
    </script>
</body>
</html>
"""