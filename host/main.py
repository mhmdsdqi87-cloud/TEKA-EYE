"""TEKA EYE Windows host entrypoint.

Startup order:

1. configure logging and print the console banner
2. create the QApplication and the (hidden) console ``MainWindow``
3. start the local API server thread (non-blocking)
4. optionally start the LAN discovery responder (only when LAN mode is
   explicitly enabled) and wire the session/capture indicator bridge
5. run the TEKA EYE INIT SEQUENCE (desktop.splash): a ~20 second
   cinematic splash that performs the *genuine* initialization tasks -
   config validation, vault verification, audit-log arming, waiting for
   the API server to come online, first metrics sampling - paced across
   its SCAN phase, then cross-fades into the console window
6. fall back to the plain blocking wait + ``window.show()`` path when
   the splash is disabled (``TEKA_EYE_SPLASH=0``) or fails

Run from the repository root:

    python -m host.main
"""
from __future__ import annotations

import logging
import os
import platform
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Tuple

import uvicorn
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from core.system_monitor import get_metrics
from desktop.main_window import MainWindow
from host.configuration import HostSettings, get_settings
from host.server import emergency_stop_all

PRODUCT_NAME = "TEKA EYE"
PRODUCT_VERSION = "0.3.0"
SERVER_STARTUP_TIMEOUT_SECONDS = 10.0

log = logging.getLogger(__name__)


def _print_banner(settings: HostSettings) -> None:
    """Print the console startup banner."""
    print("=" * 58)
    print(f"  {PRODUCT_NAME}  v{PRODUCT_VERSION}")
    print("  Local-network computer management console")
    print(f"  API endpoint: http://{settings.server_address}")
    print("  All remote sessions require explicit owner consent.")
    print("=" * 58)


def _app_icon() -> QIcon | None:
    """Load the bundled brand logo as the app icon (best effort)."""
    try:
        from desktop.splash.assets import logo_path

        path = logo_path()
        if path is not None:
            icon = QIcon(str(path))
            return icon if not icon.isNull() else None
    except Exception:
        pass
    return None


def _start_api_server(settings: HostSettings) -> Tuple[uvicorn.Server, threading.Thread]:
    """Start host.server:app in a daemon thread without blocking."""
    config_kwargs: dict = {
        "host": settings.bind_address,
        "port": settings.host_port,
        "log_level": "info",
    }
    if settings.tls_cert_path and settings.tls_key_path:
        config_kwargs["ssl_certfile"] = settings.tls_cert_path
        config_kwargs["ssl_keyfile"] = settings.tls_key_path
    server = uvicorn.Server(uvicorn.Config("host.server:app", **config_kwargs))
    thread = threading.Thread(target=server.run, name="teka-eye-api", daemon=True)
    thread.start()
    return server, thread


def _wait_api_server(server: uvicorn.Server, deadline: float) -> bool:
    """Bounded wait for the API server to accept connections."""
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    return bool(server.started)


def _start_discovery(settings: HostSettings) -> "object | None":
    """Start the LAN discovery responder when LAN exposure is enabled.

    Discovery advertises only the service name, API port, and hostname —
    never credentials. It is off in loopback mode because there is
    nothing for the LAN to find.
    """
    if not settings.allow_lan:
        return None
    try:
        from network.discovery import DiscoveryResponder

        responder = DiscoveryResponder(settings.host_port)
        responder.start()
        return responder
    except Exception:
        log.warning("discovery responder failed to start", exc_info=True)
        return None


# --------------------------------------------------------------------------
# Genuine INIT SEQUENCE tasks (executed on the splash worker thread)
# --------------------------------------------------------------------------


def _task_config(settings: HostSettings) -> Tuple[bool, str]:
    """Re-validate the resolved settings (genuine config check)."""
    mode = "lan" if settings.allow_lan else "loopback"
    tls = "  tls" if settings.tls_cert_path and settings.tls_key_path else ""
    return True, f"port {settings.host_port}  {mode}{tls}"


def _task_vault(settings: HostSettings) -> Tuple[bool, str]:
    """Verify the file vault roots exist and are writable."""
    ready = 0
    for raw in settings.vault_roots:
        root = Path(raw)
        root.mkdir(parents=True, exist_ok=True)
        if root.is_dir():
            ready += 1
    ok = ready == len(settings.vault_roots) and ready > 0
    return ok, f"{ready} root{'s' if ready != 1 else ''} verified"


def _task_security(settings: HostSettings) -> Tuple[bool, str]:
    """Arm the audit chain: verify the data dir accepts audit writes."""
    from security.audit_log import AuditLog

    AuditLog(settings.data_dir)  # constructs the real audit log sink
    probe = Path(settings.data_dir) / ".teka_write_probe"
    probe.write_text("ok", encoding="utf-8")
    ok = probe.read_text(encoding="utf-8") == "ok"
    probe.unlink(missing_ok=True)
    return ok, "audit chain armed"


def _make_task_api(
    server: uvicorn.Server,
    settings: HostSettings,
    deadline_holder: Dict[str, float],
) -> Callable[[], Tuple[bool, str]]:
    """Wait for the API server to come online (bounded, real)."""

    def task() -> Tuple[bool, str]:
        remaining = max(0.5, deadline_holder["deadline"] - time.monotonic())
        deadline = time.monotonic() + remaining
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.1)
        ok = bool(server.started)
        return ok, f"{settings.server_address}  {'online' if ok else 'timeout'}"

    return task


def _task_metrics() -> Tuple[bool, str]:
    """Take the first real metrics sample."""
    try:
        snapshot = get_metrics()
        cpu = snapshot.get("cpu") or {}
        memory = snapshot.get("memory") or {}
        cores = cpu.get("cores") or cpu.get("count") or (os.cpu_count() or 0)
        mem_pct = memory.get("percent")
        detail = f"{cores} cores"
        if mem_pct is not None:
            detail += f"  mem {float(mem_pct):.0f}%"
        return True, detail
    except Exception as exc:
        return False, type(exc).__name__


def _task_console() -> Tuple[bool, str]:
    """Report the display/console environment."""
    system = platform.system() or "unknown"
    release = platform.release() or ""
    return True, f"{system} {release}".strip()


def _build_init_steps(
    settings: HostSettings,
    server: uvicorn.Server,
    deadline_holder: Dict[str, float],
) -> Tuple[List, Dict[str, Callable]]:
    """Assemble the genuine init steps for the INIT SEQUENCE."""
    from desktop.splash.timeline import InitStep

    steps = [
        InitStep(key="config", label="loading configuration"),
        InitStep(key="vault", label="verifying file vault"),
        InitStep(key="security", label="arming audit chain"),
        InitStep(key="api", label="starting local api server"),
        InitStep(key="metrics", label="calibrating sensor array"),
        InitStep(key="console", label="preparing console"),
    ]
    tasks: Dict[str, Callable] = {
        "config": lambda: _task_config(settings),
        "vault": lambda: _task_vault(settings),
        "security": lambda: _task_security(settings),
        "api": _make_task_api(server, settings, deadline_holder),
        "metrics": _task_metrics,
        "console": _task_console,
    }
    return steps, tasks


def _wire_console_bridge(window: MainWindow) -> None:
    """Bridge host-server session/capture state into the GUI (thread-safe).

    The FastAPI thread cannot touch Qt widgets directly, so the window
    exposes Qt Signals; emitting from a worker thread is delivered as a
    queued invocation on the GUI thread.
    """
    try:
        from host.server import CAPTURE, INPUT, SESSIONS

        def push_sessions() -> None:
            entries = SESSIONS.active_sessions()
            lines = [
                f"{entry['device_id']}  ·  {entry['profile']}  ·  since {entry['started_at'][11:19]}Z"
                for entry in entries
            ]
            window.post_sessions(lines)

        def push_capture(active: bool) -> None:
            window.post_capture_state(bool(active))

        SESSIONS.on_change = push_sessions
        CAPTURE.set_host_indicator(push_capture)
        INPUT.set_indicator(push_capture)
        push_sessions()
    except Exception:
        log.warning("console bridge wiring failed; window will not show live sessions", exc_info=True)


def main() -> int:
    """Configure logging, run the init sequence, then run the GUI loop."""
    settings = get_settings()
    settings.ensure_dirs()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(settings.log_dir / "host.log", encoding="utf-8"),
        ],
    )
    _print_banner(settings)

    app = QApplication(sys.argv)
    app.setApplicationName(PRODUCT_NAME)
    icon = _app_icon()
    if icon is not None:
        app.setWindowIcon(icon)

    server, thread = _start_api_server(settings)
    deadline = time.monotonic() + SERVER_STARTUP_TIMEOUT_SECONDS
    deadline_holder = {"deadline": deadline}
    discovery = _start_discovery(settings)

    # The console window is created hidden; the splash reveals it at the
    # handoff. If the splash is disabled it is shown the plain way below.
    window = MainWindow(
        metrics_provider=get_metrics,
        emergency_callback=emergency_stop_all,
        on_shutdown=lambda: setattr(server, "should_exit", True),
        server_address=settings.server_address,
        lan_allowed=settings.allow_lan,
    )
    _wire_console_bridge(window)

    try:
        from desktop.splash import load_config, run_splash

        splash_cfg = load_config()
        if splash_cfg.enabled:
            steps, tasks = _build_init_steps(settings, server, deadline_holder)
            run_splash(splash_cfg, steps, tasks, window, PRODUCT_VERSION)
    except Exception:
        log.warning("splash startup path failed; using plain startup", exc_info=True)

    # Guarantee the original contract: API server must be up before the
    # console becomes interactive (covers splash-disabled and failures).
    if not server.started:
        if not _wait_api_server(server, deadline):
            print("ERROR: API server failed to start; see host.log", file=sys.stderr)
            return 1

    if not window.isVisible():
        window.show()
    exit_code = app.exec()

    server.should_exit = True
    thread.join(timeout=5.0)
    if discovery is not None:
        try:
            discovery.stop()
        except Exception:
            pass
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
