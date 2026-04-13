# src/aaos/utils/system_info.py
import psutil
import platform
from typing import Dict, Optional


def get_system_info() -> Dict:
    """获取系统基本信息"""
    return {
        "platform": platform.system(),
        "platform_release": platform.release(),
        "architecture": platform.machine(),
        "hostname": platform.node(),
        "is_raspberry_pi": _is_raspberry_pi(),
    }


def _is_raspberry_pi() -> bool:
    """检测是否为树莓派"""
    try:
        with open("/proc/device-tree/model", "r") as f:
            return "Raspberry Pi" in f.read()
    except Exception:
        return False


def get_memory_info() -> Dict:
    """获取内存信息"""
    mem = psutil.virtual_memory()
    return {
        "total_gb": round(mem.total / (1024**3), 2),
        "available_gb": round(mem.available / (1024**3), 2),
        "used_gb": round(mem.used / (1024**3), 2),
        "percent": mem.percent,
    }


def get_disk_info(path: str = "/") -> Dict:
    """获取磁盘信息"""
    try:
        disk = psutil.disk_usage(path)
        return {
            "total_gb": round(disk.total / (1024**3), 2),
            "used_gb": round(disk.used / (1024**3), 2),
            "free_gb": round(disk.free / (1024**3), 2),
            "percent": disk.percent,
        }
    except Exception:
        # Windows 路径
        disk = psutil.disk_usage("C:\\")
        return {
            "total_gb": round(disk.total / (1024**3), 2),
            "used_gb": round(disk.used / (1024**3), 2),
            "free_gb": round(disk.free / (1024**3), 2),
            "percent": disk.percent,
        }


def get_cpu_info() -> Dict:
    """获取CPU信息"""
    return {
        "count": psutil.cpu_count(),
        "percent": psutil.cpu_percent(interval=1),
    }


def get_temperature() -> Optional[float]:
    """获取CPU温度（树莓派）"""
    # 优先尝试读取thermal zone文件（最快）
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
            return int(f.read()) / 1000.0
    except Exception:
        pass

    # vcgencmd回退（仅树莓派，使用同步方式避免事件循环问题）
    try:
        import subprocess
        result = subprocess.run(
            ["vcgencmd", "measure_temp"],
            capture_output=True, text=True, timeout=5
        )
        temp_str = result.stdout.strip()
        if temp_str.startswith("temp="):
            return float(temp_str[5:-2])
    except Exception:
        pass

    return None


def get_process_memory() -> int:
    """获取当前进程内存使用（字节）"""
    return psutil.Process().memory_info().rss