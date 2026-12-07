"""TEKA EYE INIT SEQUENCE - the full-screen cinematic splash window.

Orchestrates the ~20 second presentation:

* a master ``QTimer`` capped at ``target_fps`` drives every layer
  (rain, eye stage, terminal feed, progress bar) - one timer, no
  per-widget animation threads;
* an ``InitWorker`` thread runs the *genuine* initialization tasks
  paced onto SCAN-phase slots, reporting real outcomes into the feed;
* ESC (or Enter) skips immediately with a fast cross-fade; ``M``
  toggles the optional sound and persists the mute preference;
* at the end the host console window is shown underneath while the
  splash fades out (a parallel opacity cross-fade), then the splash
  closes and control returns to ``host.main``.

The window is frameless, full-screen, stays-on-top during the show and
uses pure black - it changes nothing outside its own pixels.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import (
    QEventLoop,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRect,
    Qt,
    QTimer,
)
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QLabel,
    QMainWindow,
    QWidget,
)

from desktop.splash import palette as pal
from desktop.splash.config import SplashConfig
from desktop.splash.fonts import display_font, mono_font
from desktop.splash.sounds import SoundEngine
from desktop.splash.timeline import (
    InitStep,
    Phase,
    PhasePlan,
    RunState,
    build_plan,
    init_progress,
)
from desktop.splash.widgets import EyeStage, MatrixRain, SlimProgress, TerminalFeed
from desktop.splash.worker import InitWorker, TaskCallable

log = logging.getLogger(__name__)

FAST_FADE_MS = 240
HANDOFF_FADE_MS = 700
MIN_COMPLETE_HOLD_S = 1.6


def _stamp(seconds: float) -> str:
    """Format a timestamp like ``[ 00:05.21 ]``."""
    minutes = int(seconds // 60)
    rest = seconds - minutes * 60
    return f"[ {minutes:02d}:{rest:05.2f} ]"


class SplashWindow(QWidget):
    """The INIT SEQUENCE window; drive it via :meth:`exec_sequence`."""

    def __init__(
        self,
        config: SplashConfig,
        steps: List[InitStep],
        tasks: Dict[str, TaskCallable],
        main_window: QMainWindow,
        version: str = "0.1.0",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._main_window = main_window
        self._version = version
        self._phases = PhasePlan.for_duration(config.duration_seconds)
        self._plan = build_plan(steps, self._phases)
        self._state = RunState(total_steps=len(self._plan))
        self._skip_event = threading.Event()
        self._t = 0.0
        self._last_wall = time.monotonic()
        self._skipped = False
        self._handoff_started = False
        self._entered_complete = False
        self._entered_handoff = False
        self._force_complete_until = -1.0
        self._step_lines: Dict[str, object] = {}
        self._current_label = ""
        self._loop: Optional[QEventLoop] = None
        self._fade_group: Optional[QParallelAnimationGroup] = None

        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(QCursor(Qt.CursorShape.BlankCursor))
        self.setWindowTitle("TEKA EYE - INIT SEQUENCE")

        # layers ---------------------------------------------------------
        self._rain: Optional[MatrixRain] = None
        if config.matrix_enabled:
            self._rain = MatrixRain(config, self)
        self._eye = EyeStage(config, self)
        self._feed = TerminalFeed(self)
        self._progress = SlimProgress(self)
        self._progress.set_target(0.0)

        self._wordmark = QLabel("TEKA EYE  //  INIT SEQUENCE", self)
        self._wordmark.setStyleSheet(
            f"color: {pal.GOLD}; background: transparent;"
            "font-weight: 600; letter-spacing: 3px;"
        )
        self._wordmark.setFont(display_font(15, bold=True, spacing_px=3.0))
        self._meta = QLabel(f"v{version}  SECURE LOCAL CONSOLE", self)
        self._meta.setStyleSheet(f"color: {pal.TEXT_DIM}; background: transparent;")
        self._meta.setFont(mono_font(11))
        self._hint = QLabel("ESC  SKIP        M  SOUND ON", self)
        self._hint.setStyleSheet(f"color: {pal.GREEN_DIM}; background: transparent;")
        self._hint.setFont(mono_font(11))
        self._hint.setVisible(config.show_skip_hint)
        self._banner = QLabel("ALL SYSTEMS NOMINAL", self)
        self._banner.setStyleSheet(
            f"color: {pal.GOLD_BRIGHT}; background: transparent;"
            "font-weight: 600; letter-spacing: 6px;"
        )
        self._banner.setFont(display_font(21, bold=True, spacing_px=6.0))
        self._banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._banner_effect = QGraphicsOpacityEffect(self._banner)
        self._banner_effect.setOpacity(0.0)
        self._banner.setGraphicsEffect(self._banner_effect)
        self._banner.hide()

        # sound / worker / timer ------------------------------------------
        self._sound = SoundEngine(config, self)
        self._worker = InitWorker(self._plan, tasks, self._skip_event, self)
        self._worker.stepStarted.connect(self._on_step_started)
        self._worker.stepFinished.connect(self._on_step_finished)
        self._worker.finishedAll.connect(self._on_finished_all)
        self._timer = QTimer(self)
        self._timer.setInterval(max(16, round(1000 / max(1, config.target_fps))))
        self._timer.timeout.connect(self._on_tick)

        # cosmetic boot lines: (trigger t, kind, text)
        self._boot_schedule: List[Tuple[float, str, str]] = [
            (0.15, "gold", f"TEKA EYE v{version}  --  INIT SEQUENCE"),
            (0.55, "boot", "secure local console mode"),
            (1.05, "boot", "cold boot diagnostics engaged"),
        ]
        for i, extra in enumerate(config.extra_boot_lines):
            self._boot_schedule.append((1.45 + 0.25 * i, "boot", str(extra)))
        self._boot_cursor = 0

    # ------------------------------------------------------------------ show

    def exec_sequence(self) -> None:
        """Show the splash, run the worker, block until handoff ends."""
        if self._config.full_screen:
            self.showFullScreen()
        else:
            self.showMaximized()
        self.repaint()  # paint pure black before the first timer tick
        self._layout_children()
        self._sound.start_ambient()
        self._worker.origin = time.monotonic()
        self._worker.start()
        self._timer.start()
        self._loop = QEventLoop(self)
        self._loop.exec()
        self._loop = None

    # ------------------------------------------------------------- layout

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_children()

    def _layout_children(self) -> None:
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        if self._rain is not None:
            self._rain.setGeometry(0, 0, w, h)
        self._eye.setGeometry(0, 0, w, h)
        feed_w = min(720.0, max(380.0, w * 0.42))
        feed_h = h * 0.34
        self._feed.setGeometry(QRect(int(w * 0.055), int(h * 0.52), int(feed_w), int(feed_h)))
        prog_w = min(640.0, max(320.0, w * 0.44))
        self._progress.setGeometry(QRect(int(w * 0.5 - prog_w / 2), int(h * 0.895), int(prog_w), 42))
        self._wordmark.setGeometry(28, 22, min(520, w - 400), 26)
        self._meta.setGeometry(w - 362, 26, 334, 18)
        self._meta.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._hint.setGeometry(w - 342, h - 40, 314, 18)
        self._hint.setAlignment(Qt.AlignmentFlag.AlignRight)
        banner_w = min(560, w - 80)
        self._banner.setGeometry(int(w / 2 - banner_w / 2), int(h * 0.80), banner_w, 34)

    # ----------------------------------------------------------- main tick

    def _on_tick(self) -> None:
        now = time.monotonic()
        dt = min(0.1, max(0.0, now - self._last_wall))
        self._last_wall = now
        self._t += dt
        self._update_phase_visuals()
        if self._rain is not None:
            self._rain.tick(dt)
        self._eye.tick(dt)
        self._feed.tick(dt)
        self._progress.tick(dt)

    def _effective_phase(self) -> Tuple[Phase, float]:
        """Resolve the phase, holding before COMPLETE until work is done."""
        t = self._t
        phase = self._phases.phase_at(t)
        progress = self._phases.phase_progress(t)
        if phase in (Phase.COMPLETE, Phase.HANDOFF) and not self._state.worker_done and not self._skipped:
            phase, progress = Phase.LOCK, 1.0
        elif self._force_complete_until > 0.0 and t < self._force_complete_until:
            phase, progress = Phase.COMPLETE, min(1.0, 1.0 - (self._force_complete_until - t) / MIN_COMPLETE_HOLD_S)
        return phase, progress

    def _update_phase_visuals(self) -> None:
        """Push phase context into every layer; run phase transitions."""
        phase, progress = self._effective_phase()
        self._eye.set_context(phase, progress, self._t)
        if phase == Phase.SCAN:
            jitter = 0.8 * (1.0 if int(self._t * 3) % 2 else -1.0)
            self._eye.set_scan_percent(min(100.0, progress * 100.0 + jitter))
            self._eye.set_matched(False)
        elif phase == Phase.LOCK:
            self._eye.set_scan_percent(100.0 if self._state.worker_done else None)
            self._eye.set_matched(True)
        else:
            self._eye.set_scan_percent(None)
        # rain level follows the narrative arc
        if self._rain is not None:
            if phase == Phase.BOOT:
                level = min(1.15, self._t / max(0.1, self._phases.boot_end) * 1.15)
                self._rain.set_level(level)
            elif phase in (Phase.REVEAL, Phase.SCAN):
                self._rain.set_level(1.0)
            elif phase == Phase.LOCK:
                self._rain.set_level(0.75)
            elif phase == Phase.COMPLETE:
                self._rain.set_level(0.75 - 0.5 * progress, fade_alpha=64)
            else:
                self._rain.set_level(0.22, fade_alpha=80)
        # scheduled cosmetic boot lines
        while self._boot_cursor < len(self._boot_schedule):
            trigger, kind, text = self._boot_schedule[self._boot_cursor]
            if self._t >= trigger:
                self._feed.append(stamp=_stamp(trigger), text=text, kind=kind)
                self._boot_cursor += 1
            else:
                break
        # phase entries
        if phase == Phase.COMPLETE and not self._entered_complete:
            self._entered_complete = True
            self._on_enter_complete()
        if phase == Phase.HANDOFF and not self._entered_handoff:
            self._entered_handoff = True
            self._begin_handoff(fast=False)

    def _on_enter_complete(self) -> None:
        """Gold banner + chime + closing feed line."""
        self._banner.show()
        anim = QPropertyAnimation(self._banner_effect, b"opacity", self)
        anim.setDuration(900)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self._feed.append(_stamp(self._t), "all systems nominal", kind="gold")
        self._sound.play_confirm()

    # -------------------------------------------------------- worker signals

    def _on_step_started(self, key: str, label: str) -> None:
        if self._handoff_started:
            return
        self._current_label = label
        line = self._feed.begin_step(_stamp(self._t), label)
        self._step_lines[key] = line
        self._progress.set_label(label)

    def _on_step_finished(self, key: str, ok: bool, detail: str) -> None:
        if self._handoff_started:
            return
        line = self._step_lines.pop(key, None)
        if line is not None:
            self._feed.finish_step(line, ok, detail)  # type: ignore[arg-type]
        self._state.completed += 1
        if not ok:
            self._state.all_ok = False
        self._progress.set_target(init_progress(self._state))
        if ok and self._config.step_blips:
            self._sound.play_step_blip()

    def _on_finished_all(self, all_ok: bool) -> None:
        self._state.worker_done = True
        self._state.all_ok = all_ok
        if self._handoff_started or self._skipped:
            return
        self._progress.set_target(1.0)
        self._progress.set_label("initialization complete")
        if not all_ok:
            self._feed.append(_stamp(self._t), "degraded: non-fatal init errors present", kind="warn", status="WARN")
        if self._t >= self._phases.complete_end:
            # work finished late: guarantee a visible COMPLETE beat
            self._force_complete_until = self._t + MIN_COMPLETE_HOLD_S

    # ------------------------------------------------------------- handoff

    def _begin_handoff(self, fast: bool) -> None:
        """Cross-fade into the console window and finish."""
        if self._handoff_started:
            return
        self._handoff_started = True
        self._timer.stop()
        try:
            self._worker.stepStarted.disconnect(self._on_step_started)
            self._worker.stepFinished.disconnect(self._on_step_finished)
            self._worker.finishedAll.disconnect(self._on_finished_all)
        except (RuntimeError, TypeError):
            pass
        self._skip_event.set()  # release any pending worker waits
        self._sound.stop_ambient(fade_ms=300 if fast else 500)
        self._feed.append(_stamp(self._t), "handing off to console", kind="boot")
        duration = FAST_FADE_MS if fast else HANDOFF_FADE_MS
        main = self._main_window
        try:
            main.setWindowOpacity(0.0)
            main.show()
            main.raise_()
            self.raise_()  # keep the splash above during the cross-fade
        except Exception:
            log.warning("main window handoff failed", exc_info=True)
        fade_out = QPropertyAnimation(self, b"windowOpacity", self)
        fade_out.setDuration(duration)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)
        fade_in = QPropertyAnimation(main, b"windowOpacity", self)
        fade_in.setDuration(duration)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        group = QParallelAnimationGroup(self)
        group.addAnimation(fade_out)
        group.addAnimation(fade_in)
        group.finished.connect(self._finalize)
        self._fade_group = group
        group.start()

    def _finalize(self) -> None:
        """Stop everything and return control to host.main."""
        try:
            main = self._main_window
            main.setWindowOpacity(1.0)
            main.activateWindow()
        except Exception:
            pass
        self._sound.shutdown()
        self._skip_event.set()
        self._worker.wait(2000)
        self.close()
        if self._loop is not None:
            self._loop.quit()

    # ------------------------------------------------------------ shortcuts

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.request_skip()
        elif key == Qt.Key.Key_M:
            muted = self._sound.toggle_mute()
            self._hint.setText("ESC  SKIP        M  SOUND OFF" if muted else "ESC  SKIP        M  SOUND ON")
            self._feed.append_boot(f"[audio] {'muted' if muted else 'unmuted'}")
        else:
            super().keyPressEvent(event)

    def request_skip(self) -> None:
        """ESC/Enter handler: fast-forward into the console handoff."""
        if self._skipped or self._handoff_started:
            return
        self._skipped = True
        self._skip_event.set()
        self._progress.set_target(1.0)
        self._begin_handoff(fast=True)

    # ------------------------------------------------------------ preview

    def _advance_to(self, t: float) -> None:
        """Preview/testing hook: force the visual state at time ``t``."""
        self._t = t
        self._last_wall = time.monotonic()
        if self._rain is not None:
            dt = 1.0 / max(1, self._config.matrix_fps)
            for _ in range(max(1, int(0.4 * self._config.matrix_fps))):
                self._rain._advance(dt)
            self._rain.update()
        if t >= self._phases.lock_end:
            # pretend the worker finished so COMPLETE/HANDOFF render
            self._state.worker_done = True
            self._state.completed = self._state.total_steps
            self._progress.set_target(1.0)
            self._progress.set_label("initialization complete")
        # reveal every scheduled line instantly up to t
        while self._boot_cursor < len(self._boot_schedule):
            trigger, kind, text = self._boot_schedule[self._boot_cursor]
            if trigger <= t:
                line = self._feed.append(stamp=_stamp(trigger), text=text, kind=kind)
                line.revealed = float(len(line.full_text()))
                line.done = True
                self._boot_cursor += 1
            else:
                break
        self._update_phase_visuals()
        # the banner fade-in is a wall-clock animation; preview shows it
        # at full opacity so the frame is verifiable
        if self._banner.isVisible():
            self._banner_effect.setOpacity(0.95)
        self._feed.reveal_all_instant()  # preview: no typewriter ticks run
        self._feed.tick(0.0)
        self._progress.tick(0.0)
        self.repaint()
