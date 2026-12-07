"""INIT SEQUENCE cinematic timeline (pure Python, unit-testable).

The presentation is divided into phases that pace the ~20 second run:

======  ==========================================
0..10%  BOOT        rain fades in, boot lines type on
10..25% REVEAL      logo glitch-in, eyelid opens, reticle draws
25..75% SCAN        iris scan sweeps, genuine init steps tick by
75..87% LOCK        reticle contracts, IRIS MATCH flash
87..95% COMPLETE    gold "ALL SYSTEMS NOMINAL" banner
95..100% HANDOFF    cross-fade into the host console window
======  ==========================================

``build_plan`` distributes the genuine initialization steps evenly
across the SCAN phase. Real work may run faster than the slot (the
worker pads the remainder) or slower (later slots shift right, the
scan simply holds until the worker catches up).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import List, Sequence


class Phase(Enum):
    """Cinematic phases of the init sequence."""

    IDLE = "idle"
    BOOT = "boot"
    REVEAL = "reveal"
    SCAN = "scan"
    LOCK = "lock"
    COMPLETE = "complete"
    HANDOFF = "handoff"


@dataclass(frozen=True)
class PhasePlan:
    """Phase boundaries in seconds for one run."""

    boot_end: float
    reveal_end: float
    scan_end: float
    lock_end: float
    complete_end: float
    total: float

    @staticmethod
    def for_duration(total: float) -> "PhasePlan":
        """Derive phase boundaries from the configured duration."""
        total = max(1.0, float(total))
        return PhasePlan(
            boot_end=0.10 * total,
            reveal_end=0.25 * total,
            scan_end=0.75 * total,
            lock_end=0.875 * total,
            complete_end=0.95 * total,
            total=total,
        )

    def phase_at(self, t: float) -> Phase:
        """Return the active phase at time ``t`` seconds."""
        if t < self.boot_end:
            return Phase.BOOT
        if t < self.reveal_end:
            return Phase.REVEAL
        if t < self.scan_end:
            return Phase.SCAN
        if t < self.lock_end:
            return Phase.LOCK
        if t < self.complete_end:
            return Phase.COMPLETE
        return Phase.HANDOFF

    def phase_progress(self, t: float) -> float:
        """Return local 0..1 progress within the phase active at ``t``."""
        bounds = (
            (0.0, self.boot_end),
            (self.boot_end, self.reveal_end),
            (self.reveal_end, self.scan_end),
            (self.scan_end, self.lock_end),
            (self.lock_end, self.complete_end),
            (self.complete_end, self.total),
        )
        phase = self.phase_at(t)
        start, end = bounds[list(Phase).index(phase) - 1]
        if end <= start:
            return 1.0
        return min(1.0, max(0.0, (t - start) / (end - start)))


@dataclass(frozen=True)
class InitStep:
    """A genuine initialization unit executed by the worker thread."""

    key: str
    label: str


@dataclass(frozen=True)
class PlannedStep:
    """An InitStep mapped onto a SCAN-phase time slot."""

    key: str
    label: str
    start: float
    end: float

    @property
    def min_display(self) -> float:
        """Seconds the step message must stay visible (its slot length)."""
        return max(0.0, self.end - self.start)


@dataclass
class RunState:
    """Mutable shared state between the splash window and the worker."""

    completed: int = 0
    total_steps: int = 0
    all_ok: bool = True
    worker_done: bool = False


def build_plan(
    steps: Sequence[InitStep],
    phases: PhasePlan,
) -> List[PlannedStep]:
    """Distribute ``steps`` evenly across the SCAN phase window.

    The first step starts right at the reveal end so the terminal feed
    begins reporting as soon as the logo is visible.
    """
    scan_start = phases.reveal_end
    scan_end = phases.scan_end
    count = len(steps)
    if count == 0:
        return []
    slot = (scan_end - scan_start) / count
    plan: List[PlannedStep] = []
    for i, step in enumerate(steps):
        start = scan_start + i * slot
        end = scan_start + (i + 1) * slot
        plan.append(PlannedStep(step.key, step.label, start, end))
    return plan


def init_progress(state: RunState) -> float:
    """Genuine init progress 0..1 based on completed step count."""
    if state.total_steps <= 0:
        return 1.0
    return min(1.0, state.completed / float(state.total_steps))
