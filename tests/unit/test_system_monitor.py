"""Unit tests for the psutil-based system monitor snapshot builder."""
from core.system_monitor import get_metrics

REQUIRED_KEYS = {"captured_at", "cpu", "memory", "disks", "network", "uptime_seconds", "os"}
CPU_KEYS = {"percent", "per_core", "cores", "model", "freq_mhz"}
MEMORY_KEYS = {"total", "used", "available", "percent", "swap_total", "swap_used"}


def test_metrics_structure():
    """The snapshot exposes the contracted top-level sections."""
    metrics = get_metrics()
    assert REQUIRED_KEYS <= set(metrics)
    assert CPU_KEYS <= set(metrics["cpu"])
    assert MEMORY_KEYS <= set(metrics["memory"])
    assert isinstance(metrics["disks"], list)


def test_cpu_percent_within_bounds():
    """Every per-core load value stays within the 0..100 range."""
    per_core = get_metrics()["cpu"]["per_core"]
    assert per_core
    for value in per_core:
        assert 0.0 <= value <= 100.0


def test_memory_total_positive():
    """Reported physical memory is strictly positive."""
    assert get_metrics()["memory"]["total"] > 0


def test_repeated_calls_are_stable():
    """Calling the monitor twice keeps the snapshot keys stable."""
    first = get_metrics()
    second = get_metrics()
    assert set(first) == set(second)
    assert set(first["cpu"]) == set(second["cpu"])
    assert set(first["memory"]) == set(second["memory"])
