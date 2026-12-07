"""Regression tests for remote process termination.

Covers the zombie-reaping bug found during the live E2E run: a process
terminated over the API may remain a zombie until its real parent reaps
it, which used to surface as psutil.TimeoutExpired -> HTTP 500 even
though the process was dead.
"""
from __future__ import annotations

import subprocess
import unittest

import psutil

from core.process_manager import kill_process


class ProcessTerminationTests(unittest.TestCase):
    """kill_process must report honest, confirmed outcomes."""

    def test_kill_unparented_child_reports_terminated(self) -> None:
        # The test process keeps the child unreaped on purpose: after the
        # SIGTERM it becomes a zombie (parent has not called wait()), the
        # exact state that previously crashed the kill endpoint.
        victim = subprocess.Popen(["sleep", "300"])
        try:
            self.assertTrue(kill_process(victim.pid))
            status = None
            try:
                status = psutil.Process(victim.pid).status()
            except psutil.NoSuchProcess:
                pass
            self.assertIn(status, (None, psutil.STATUS_ZOMBIE))
        finally:
            # Reap the child so nothing leaks from the test run.
            victim.wait(timeout=5)

    def test_kill_unknown_pid_raises(self) -> None:
        with self.assertRaises(psutil.NoSuchProcess):
            kill_process(2**22)  # far beyond the sandbox pid_max

    def test_kill_pid_one_is_refused(self) -> None:
        # PID 1 is always protected; termination must never be attempted.
        with self.assertRaises(PermissionError):
            kill_process(1)


if __name__ == "__main__":
    unittest.main()
