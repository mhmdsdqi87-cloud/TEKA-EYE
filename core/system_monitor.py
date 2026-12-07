"""psutil-based system metrics collector for the TEKA EYE host.

Produces plain-dict snapshots matching the /api/system/metrics contract.
Missing or unsupported sensors (battery, GPU, CPU frequency) yield
``None`` fields instead of raising; monitoring must never crash the host.
"""
from __future__ import annotations

import platform
import subprocess
import threading
import time
from datetime import datetime, timezone

import psutil

_net_lock = threading.Lock()
_last_net_sample: dict[str, dict[str, int]] | None = None
_last_net_time: float | None = None


def _prime_counters() -> None:
    """Prime psutil cumulative counters so the first snapshot is sane."""
    try:
        psutil.cpu_percent(interval=None, percpu=True)
    except Exception:
        pass


_prime_counters()


def _cpu_section() -> dict:
    """Collect CPU load, core count, model name, and current frequency."""
    per_core = psutil.cpu_percent(interval=None, percpu=True)
    percent = (
        sum(per_core) / len(per_core) if per_core else psutil.cpu_percent(interval=None)
    )
    freq_mhz = None
    try:
        freq = psutil.cpu_freq()
        freq_mhz = float(freq.current) if freq else None
    except Exception:
        freq_mhz = None
    return {
        "percent": round(float(percent), 1),
        "per_core": [round(float(value), 1) for value in per_core],
        "cores": psutil.cpu_count(logical=True),
        "model": platform.processor() or None,
        "freq_mhz": freq_mhz,
    }


def _memory_section() -> dict:
    """Collect RAM and swap usage totals."""
    virtual = psutil.virtual_memory()
    swap = psutil.swap_memory()
    return {
        "total": virtual.total,
        "used": virtual.used,
        "available": virtual.available,
        "percent": virtual.percent,
        "swap_total": swap.total,
        "swap_used": swap.used,
    }


def _disks_section() -> list[dict]:
    """Collect mounted filesystem usage, skipping inaccessible mounts."""
    disks: list[dict] = []
    for partition in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(partition.mountpoint)
        except (OSError, PermissionError):
            continue
        disks.append(
            {
                "mountpoint": partition.mountpoint,
                "fstype": partition.fstype or None,
                "total": usage.total,
                "used": usage.used,
                "free": usage.free,
                "percent": usage.percent,
            }
        )
    return disks


def _network_section() -> dict:
    """Collect per-interface counters plus receive/send rates (bytes/s)."""
    global _last_net_sample, _last_net_time
    with _net_lock:
        now = time.monotonic()
        counters = psutil.net_io_counters(pernic=True)
        interfaces: dict[str, dict] = {}
        for name, counter in counters.items():
            entry: dict = {
                "bytes_sent": counter.bytes_sent,
                "bytes_recv": counter.bytes_recv,
                "sent_rate_bps": None,
                "recv_rate_bps": None,
            }
            if _last_net_sample and _last_net_time is not None and name in _last_net_sample:
                delta = now - _last_net_time
                if delta > 0:
                    previous = _last_net_sample[name]
                    entry["sent_rate_bps"] = max(
                        0.0, (counter.bytes_sent - previous["sent"]) / delta
                    )
                    entry["recv_rate_bps"] = max(
                        0.0, (counter.bytes_recv - previous["recv"]) / delta
                    )
            interfaces[name] = entry
        _last_net_sample = {n: {"sent": c.bytes_sent, "recv": c.bytes_recv} for n, c in counters.items()}
        _last_net_time = now
    return {"interfaces": interfaces}


def _uptime_seconds() -> float:
    """Return host uptime in seconds (0.0 if boot time is unavailable)."""
    try:
        return max(0.0, time.time() - psutil.boot_time())
    except Exception:
        return 0.0


def _battery_section() -> dict | None:
    """Return battery state or None when no battery exists."""
    sensors_battery = getattr(psutil, "sensors_battery", None)
    if sensors_battery is None:
        return None
    try:
        battery = sensors_battery()
    except Exception:
        return None
    if battery is None:
        return None
    return {
        "percent": battery.percent,
        "plugged": battery.power_plugged,
        "secs_left": battery.secs_left,
    }


def _gpu_section() -> dict | None:
    """Probe nvidia-smi for GPU state; returns None when unavailable."""
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    lines = completed.stdout.strip().splitlines()
    if completed.returncode != 0 or not lines:
        return None
    parts = [part.strip() for part in lines[0].split(",")]
    if len(parts) != 4:
        return None
    name, utilization, used, total = parts
    try:
        return {
            "model": name,
            "utilization_percent": float(utilization),
            "memory_used_mb": float(used),
            "memory_total_mb": float(total),
        }
    except ValueError:
        return {"model": name, "utilization_percent": None, "memory_used_mb": None, "memory_total_mb": None}


def _os_section() -> dict:
    """Collect static platform information."""
    return {
        "system": platform.system() or None,
        "release": platform.release() or None,
        "version": platform.version() or None,
        "machine": platform.machine() or None,
        "node": platform.node() or None,
        "python": platform.python_version(),
    }


def get_metrics() -> dict:
    """Return a full metrics snapshot; missing sensors yield None fields."""
    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "cpu": _cpu_section(),
        "memory": _memory_section(),
        "disks": _disks_section(),
        "network": _network_section(),
        "uptime_seconds": _uptime_seconds(),
        "battery": _battery_section(),
        "gpu": _gpu_section(),
        "os": _os_section(),
    }
