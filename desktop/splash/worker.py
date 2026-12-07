"""Background worker that runs the genuine init tasks for the splash.

The worker is a ``QThread`` executing a list of :class:`InitStep`
tasks mapped onto SCAN-phase time slots by :func:`timeline.build_plan`.
Each task is a short, bounded callable returning an outcome; the worker
emits Qt signals so the splash UI can report *real* progress, not a
simulated bar.

Pacing rule: the splash sets ``origin`` (a ``time.monotonic()`` value)
right before starting the thread. The worker waits until
``origin + step.start`` before emitting ``stepStarted`` and running the
task, then waits until ``origin + step.end`` before moving on. A slow
task shifts later work right (the scan simply holds); a fast task is
padded so the presentation keeps its rhythm. Nothing is ever reported
as finished before it actually finished.

Tasks must be bounded and must not touch widgets; they run off the UI
thread. The skip event lets ESC interrupt all waits instantly.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Union

from PySide6.QtCore import QObject, QThread, Signal

from desktop.splash.timeline import PlannedStep

log = logging.getLogger(__name__)

WAIT_POLL_SECONDS = 0.05


@dataclass
class StepOutcome:
    """Result of one init task."""

    ok: bool = True
    detail: str = ""


OutcomeLike = Union[StepOutcome, tuple, None]
TaskCallable = Callable[[], OutcomeLike]


def coerce_outcome(result: OutcomeLike) -> StepOutcome:
    """Normalize task return values into a StepOutcome."""
    if result is None:
        return StepOutcome(ok=True, detail="")
    if isinstance(result, StepOutcome):
        return result
    if isinstance(result, tuple):
        ok = bool(result[0]) if len(result) > 0 else True
        detail = str(result[1]) if len(result) > 1 else ""
        return StepOutcome(ok=ok, detail=detail)
    return StepOutcome(ok=True, detail=str(result))


class InitWorker(QThread):
    """Executes init steps off the UI thread with cinematic pacing."""

    stepStarted = Signal(str, str)          # key, label
    stepFinished = Signal(str, bool, str)   # key, ok, detail
    finishedAll = Signal(bool)              # all_ok

    def __init__(
        self,
        plan: Sequence[PlannedStep],
        tasks: Dict[str, TaskCallable],
        skip_event: threading.Event,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._plan: List[PlannedStep] = list(plan)
        self._tasks = dict(tasks)
        self._skip = skip_event
        self.origin: float = 0.0  # set by the splash before start()
        self.all_ok = True

    # -- helpers ---------------------------------------------------------

    def _wait_until(self, deadline: float) -> None:
        """Sleep until a monotonic deadline; break early on skip."""
        while not self._skip.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(WAIT_POLL_SECONDS, remaining))

    def _run_task(self, step: PlannedStep) -> StepOutcome:
        """Execute one task defensively; exceptions become failures."""
        task = self._tasks.get(step.key)
        if task is None:
            return StepOutcome(ok=True, detail="")
        try:
            return coerce_outcome(task())
        except Exception as exc:  # a broken task must not kill the splash
            log.warning("init step %s raised: %s", step.key, exc)
            return StepOutcome(ok=False, detail=type(exc).__name__)

    # -- QThread ---------------------------------------------------------

    def run(self) -> None:
        origin = self.origin if self.origin > 0 else time.monotonic()
        all_ok = True
        for step in self._plan:
            if self._skip.is_set():
                break
            self._wait_until(origin + step.start)
            if self._skip.is_set():
                break
            self.stepStarted.emit(step.key, step.label)
            outcome = self._run_task(step)
            if not outcome.ok:
                all_ok = False
            self.stepFinished.emit(step.key, outcome.ok, outcome.detail)
            self._wait_until(origin + step.end)
        self.all_ok = all_ok
        self.finishedAll.emit(all_ok)
