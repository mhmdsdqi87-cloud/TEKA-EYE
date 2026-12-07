"""Unit tests for the INIT SEQUENCE timeline (pure logic, no Qt)."""
from __future__ import annotations

import unittest

from desktop.splash.timeline import (
    InitStep,
    Phase,
    PhasePlan,
    RunState,
    build_plan,
    init_progress,
)


class PhasePlanTests(unittest.TestCase):
    """Phase boundary and lookup behavior."""

    def test_for_duration_defaults(self) -> None:
        plan = PhasePlan.for_duration(20.0)
        self.assertAlmostEqual(plan.boot_end, 2.0)
        self.assertAlmostEqual(plan.reveal_end, 5.0)
        self.assertAlmostEqual(plan.scan_end, 15.0)
        self.assertAlmostEqual(plan.lock_end, 17.5)
        self.assertAlmostEqual(plan.complete_end, 19.0)
        self.assertAlmostEqual(plan.total, 20.0)

    def test_phases_are_ordered(self) -> None:
        plan = PhasePlan.for_duration(20.0)
        self.assertLess(plan.boot_end, plan.reveal_end)
        self.assertLess(plan.reveal_end, plan.scan_end)
        self.assertLess(plan.scan_end, plan.lock_end)
        self.assertLess(plan.lock_end, plan.complete_end)
        self.assertLess(plan.complete_end, plan.total)

    def test_phase_at_all_phases(self) -> None:
        plan = PhasePlan.for_duration(20.0)
        self.assertEqual(plan.phase_at(0.0), Phase.BOOT)
        self.assertEqual(plan.phase_at(1.0), Phase.BOOT)
        self.assertEqual(plan.phase_at(3.0), Phase.REVEAL)
        self.assertEqual(plan.phase_at(8.0), Phase.SCAN)
        self.assertEqual(plan.phase_at(16.0), Phase.LOCK)
        self.assertEqual(plan.phase_at(18.0), Phase.COMPLETE)
        self.assertEqual(plan.phase_at(19.5), Phase.HANDOFF)
        self.assertEqual(plan.phase_at(25.0), Phase.HANDOFF)

    def test_phase_progress_bounds(self) -> None:
        plan = PhasePlan.for_duration(20.0)
        for t in [0.0, 1.0, 3.0, 8.0, 16.0, 18.0, 19.5]:
            p = plan.phase_progress(t)
            self.assertGreaterEqual(p, 0.0)
            self.assertLessEqual(p, 1.0)
        self.assertAlmostEqual(plan.phase_progress(2.0), 0.0)
        self.assertAlmostEqual(plan.phase_progress(5.0), 0.0)
        self.assertAlmostEqual(plan.phase_progress(15.0), 0.0)
        self.assertAlmostEqual(plan.phase_progress(1.0), 0.5)

    def test_short_duration_clamped(self) -> None:
        plan = PhasePlan.for_duration(0.5)
        # boundaries must stay strictly increasing even for tiny durations
        self.assertLess(plan.boot_end, plan.reveal_end)
        self.assertLess(plan.reveal_end, plan.scan_end)


class BuildPlanTests(unittest.TestCase):
    """SCAN-slot distribution for genuine init steps."""

    def test_even_distribution(self) -> None:
        plan = PhasePlan.for_duration(20.0)
        steps = [InitStep(f"k{i}", f"label {i}") for i in range(6)]
        slots = build_plan(steps, plan)
        self.assertEqual(len(slots), 6)
        first_start = slots[0].start
        self.assertAlmostEqual(first_start, plan.reveal_end)
        last_end = slots[-1].end
        self.assertAlmostEqual(last_end, plan.scan_end)
        for a, b in zip(slots, slots[1:]):
            self.assertAlmostEqual(a.end, b.start)
            self.assertAlmostEqual(a.min_display, b.min_display)

    def test_min_display_positive(self) -> None:
        plan = PhasePlan.for_duration(20.0)
        slots = build_plan([InitStep("a", "a"), InitStep("b", "b")], plan)
        for slot in slots:
            self.assertGreater(slot.min_display, 0.0)

    def test_empty_steps(self) -> None:
        plan = PhasePlan.for_duration(20.0)
        self.assertEqual(build_plan([], plan), [])


class InitProgressTests(unittest.TestCase):
    """Genuine progress computation."""

    def test_progress_matches_completed(self) -> None:
        state = RunState(total_steps=4)
        self.assertEqual(init_progress(state), 0.0)
        state.completed = 2
        self.assertAlmostEqual(init_progress(state), 0.5)
        state.completed = 99
        self.assertEqual(init_progress(state), 1.0)

    def test_no_steps_means_complete(self) -> None:
        self.assertEqual(init_progress(RunState(total_steps=0)), 1.0)


if __name__ == "__main__":
    unittest.main()
