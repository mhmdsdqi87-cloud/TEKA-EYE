"""TEKA EYE INIT SEQUENCE - premium cinematic startup for the host agent.

Public entry point::

    from desktop.splash import run_splash, load_config

    cfg = load_config()
    run_splash(cfg, steps, tasks, main_window, version)

``run_splash`` is fully failure-contained: if anything inside the
sequence raises, the splash closes and the function returns False so
``host.main`` falls back to the plain console path. The sequence is a
pure UI layer - it never modifies wallpaper, lock screen, boot
settings, shells, or USB devices, and it launches nothing except its
own window (plus optional audio from bundled WAV files).
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Dict, List

from desktop.splash.config import SplashConfig, load_config
from desktop.splash.timeline import InitStep

if TYPE_CHECKING:  # import-time light: no Qt required for pure-logic users
    from desktop.splash.worker import TaskCallable

log = logging.getLogger(__name__)

__all__ = [
    "SplashConfig",
    "SplashWindow",
    "InitStep",
    "load_config",
    "run_splash",
]


def run_splash(
    config: SplashConfig,
    steps: List[InitStep],
    tasks: "Dict[str, TaskCallable]",
    main_window,  # QMainWindow; typed loosely to avoid a hard GUI import here
    version: str = "0.1.0",
) -> bool:
    """Run the INIT SEQUENCE and hand off to ``main_window``.

    Shows the full-screen cinematic splash, executes ``tasks`` (genuine
    init callables keyed by ``InitStep.key``) on a worker thread, then
    cross-fades into ``main_window`` (which is shown by the sequence).
    Returns True when the sequence ran to completion, False when it was
    disabled or failed (callers should then show ``main_window`` the
    plain way). Never raises.
    """
    if not config.enabled:
        return False
    try:
        from desktop.splash.splash_window import SplashWindow

        splash = SplashWindow(
            config=config,
            steps=steps,
            tasks=tasks,
            main_window=main_window,
            version=version,
        )
        splash.exec_sequence()
        return True
    except Exception:
        log.exception("INIT SEQUENCE failed; falling back to plain startup")
        try:
            main_window.show()
        except Exception:
            pass
        return False
