# 日志配置

本系统针对树莓派SD卡保护进行了优化，减少磁盘写入。

## 策略

1. **内存缓冲**: 日志先写入内存缓冲区
2. **定时刷新**: 每60秒批量写入磁盘
3. **日志轮转**: 自动清理旧日志
4. **压缩归档**: 7天前的日志自动压缩

## 配置

在 `.env` 或 `aaos.env` 中配置:

```bash
# 日志缓冲区大小
LOG_BUFFER_SIZE=100

# 刷新间隔（秒）
LOG_FLUSH_INTERVAL=60
```

## 日志文件位置

```
/opt/aaos/data/logs/
├── aaos.log           # 主日志
├── aaos.log.1         # 轮转日志
└── archive/           # 归档日志
```

## 日志级别

- 生产环境: INFO
- 调试模式: DEBUG

## 查看日志

```bash
# 查看实时日志
journalctl -u aaos -f

# 查看最近100行
journalctl -u aaos -n 100

# 查看今天的日志
journalctl -u aaos --since today
```

## 日志轮转配置

创建 `/etc/logrotate.d/aaos`:

```
/opt/aaos/data/logs/*.log {
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
}
```