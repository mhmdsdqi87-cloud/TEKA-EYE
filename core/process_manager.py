"""Process inspection and termination for the TEKA EYE host.

Critical host processes (our own process tree and well-known system
processes) are protected: termination attempts raise PermissionError
unless the operator explicitly allows it from the host console.
"""
from __future__ import annotations

import os

import psutil

# Well-known system processes that must never be killed by remote control.
protected_names: set[str] = {
    "systemd", "init", "sshd", "sshd-session", "caddy", "sudo", "cron",
    "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
    "services.exe", "lsass.exe", "svchost.exe", "dwm.exe",
    "explorer.exe", "registry", "system", "idle",
}

_BASE_PROTECTED_PIDS = {0, 1}
_ancestor_cache: set[int] | None = None


def _protected_pids() -> set[int]:
    """Return kernel-idle pids, our own pid, and our ancestor chain."""
    global _ancestor_cache
    pids = set(_BASE_PROTECTED_PIDS)
    pids.add(os.getpid())
    if _ancestor_cache is None:
        ancestors: set[int] = set()
        try:
            proc = psutil.Process(os.getpid()).parent()
            while proc is not None:
                ancestors.add(proc.pid)
                proc = proc.parent()
        except psutil.Error:
            pass
        _ancestor_cache = ancestors
    pids |= _ancestor_cache
    return pids


def is_protected(proc: psutil.Process) -> bool:
    """Return True when the process must not be terminated remotely."""
    if proc.pid in _protected_pids():
        return True
    try:
        name = (proc.name() or "").lower()
    except psutil.Error:
        return True  # unreadable processes are treated as protected
    return name in protected_names


def list_processes() -> list[dict]:
    """List all processes sorted by CPU usage, descending.

    Inaccessible attributes are reported as None/0.0 rather than raising.
    """
    entries: list[dict] = []
    for proc in psutil.process_iter(
        ["pid", "ppid", "name", "username", "status", "cpu_percent", "memory_percent", "create_time"]
    ):
        info = proc.info
        try:
            protected = is_protected(proc)
        except psutil.Error:
            protected = True
        entries.append(
            {
                "pid": info["pid"],
                "ppid": info["ppid"],
                "name": info["name"] or "unknown",
                "username": info["username"],
                "status": info["status"] or "unknown",
                "cpu_percent": float(info["cpu_percent"] or 0.0),
                "memory_percent": float(info["memory_percent"] or 0.0),
                "create_time": info["create_time"],
                "protected": protected,
            }
        )
    entries.sort(key=lambda item: item["cpu_percent"], reverse=True)
    return entries


def _await_exit(proc: psutil.Process, timeout: float) -> bool:
    """Wait for a process to exit; treat zombies as terminated.

    On Unix a process we do not parent (e.g. a remote-spawned child of
    another process) may stop dead but stay a zombie until ITS parent
    reaps it — psutil.wait() then times out forever. A zombie has
    received the termination signal and is unrecoverable, so it counts
    as terminated; anything still running does not.
    """
    try:
        proc.wait(timeout=timeout)
        return True
    except psutil.TimeoutExpired:
        try:
            if proc.status() == psutil.STATUS_ZOMBIE:
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            return True  # gone — nothing left to confirm
        return False


def kill_process(pid: int) -> bool:
    """Terminate a process, refusing protected ones unconditionally.

    The protected-process policy is server-owned: there is no override
    parameter, so a remote caller can never weaken it. Sends
    SIGTERM/WM_CLOSE equivalent first, escalates to a hard kill after a
    short grace period. Raises psutil.NoSuchProcess for unknown pids,
    PermissionError for protected targets and RuntimeError when the
    process demonstrably survives termination (reported honestly, never
    hidden).
    """
    proc = psutil.Process(pid)  # raises psutil.NoSuchProcess when missing
    if is_protected(proc):
        raise PermissionError(
            f"Process {pid} is a protected system process; "
            "termination over the API is always refused"
        )
    proc.terminate()
    if _await_exit(proc, timeout=3):
        return True
    proc.kill()
    if _await_exit(proc, timeout=3):
        return True
    raise RuntimeError(
        f"Process {pid} received SIGKILL but could not be confirmed dead"
    )


def _safe_call(proc: psutil.Process, method: str, default=None):
    """Invoke a psutil accessor, returning default on access errors."""
    try:
        return getattr(proc, method)()
    except psutil.Error:
        return default


def get_process_detail(pid: int) -> dict:
    """Return extended information for one process id."""
    proc = psutil.Process(pid)
    return {
        "pid": proc.pid,
        "ppid": _safe_call(proc, "ppid"),
        "name": _safe_call(proc, "name", "unknown"),
        "exe": _safe_call(proc, "exe"),
        "cmdline": _safe_call(proc, "cmdline", []),
        "username": _safe_call(proc, "username"),
        "status": _safe_call(proc, "status", "unknown"),
        "cpu_percent": float(_safe_call(proc, "cpu_percent", 0.0) or 0.0),
        "memory_percent": float(_safe_call(proc, "memory_percent", 0.0) or 0.0),
        "threads": _safe_call(proc, "num_threads"),
        "create_time": _safe_call(proc, "create_time"),
        "protected": is_protected(proc),
    }
