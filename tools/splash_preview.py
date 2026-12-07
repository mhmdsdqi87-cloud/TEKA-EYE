"""Render INIT SEQUENCE frames offscreen for visual verification.

Creates a temporary offscreen QApplication, drives the SplashWindow
through its cinematic timeline via the ``_advance_to`` preview hook,
injecting simulated (instant) worker outcomes at their scheduled slots,
and saves one PNG per requested timestamp.

Usage (repository root):

    python tools/splash_preview.py [--out DIR] [--width 1600] [--height 900]

Requires PySide6; runs headless via QT_QPA_PLATFORM=offscreen.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from desktop.main_window import MainWindow
from desktop.splash import load_config
from desktop.splash.splash_window import SplashWindow, _stamp
from desktop.splash.timeline import PhasePlan

FRAME_TIMES = [0.8, 2.6, 7.0, 12.0, 16.2, 18.3, 19.6]


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Render splash preview frames")
    parser.add_argument("--out", default=str(ROOT / "preview" / "splash"), help="output dir")
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument(
        "--times",
        default=",".join(str(t) for t in FRAME_TIMES),
        help="comma-separated timestamps in seconds",
    )
    return parser


def main() -> int:
    args = build_arg_parser().parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv[:1])
    config = load_config(ROOT / "preview" / "splash_config.json")
    config.enabled = True
    config.full_screen = False  # preview renders as a normal window

    main_window = MainWindow()  # the handoff target (stays hidden)

    steps, tasks = _fake_steps()
    splash = SplashWindow(
        config=config,
        steps=steps,
        tasks=tasks,
        main_window=main_window,
        version="0.1.0",
    )
    splash.resize(args.width, args.height)
    splash.show()
    app.processEvents()
    # prefill the matrix rain history so trails exist in preview frames
    if splash._rain is not None:
        splash._rain.set_level(1.0)
        dt = 1.0 / max(1, config.matrix_fps)
        for _ in range(int(2.5 * config.matrix_fps)):
            splash._rain._advance(dt)

    phases = PhasePlan.for_duration(config.duration_seconds)
    injected_started: set[str] = set()
    injected_finished: set[str] = set()
    details = {
        "config": "port 8787  loopback",
        "vault": "1 root verified",
        "security": "audit chain armed",
        "api": "127.0.0.1:8787  online",
        "metrics": "8 cores  mem 39%",
        "console": "Linux 6.8",
    }

    times = [float(x) for x in args.times.split(",") if x.strip()]
    preview_lines: dict[str, object] = {}
    for t in sorted(times):
        # inject simulated worker events at their scheduled slots
        for slot in splash._plan:
            if slot.start <= t and slot.key not in injected_started:
                line = splash._feed.begin_step(_stamp(slot.start), slot.label)
                splash._progress.set_label(slot.label)
                splash._step_lines[slot.key] = line
                splash._feed.finish_instant(line)  # preview: skip typing
                preview_lines[slot.key] = line
                injected_started.add(slot.key)
            if slot.start + 0.45 <= t and slot.key not in injected_finished:
                splash._on_step_finished(slot.key, True, details.get(slot.key, ""))
                line = preview_lines.get(slot.key)
                if line is not None:
                    splash._feed.finish_instant(line)  # preview: instant detail
                injected_finished.add(slot.key)
        splash._advance_to(t)
        # ease the progress display toward its target (real runs use ticks)
        for _ in range(24):
            splash._progress.tick(0.05)
        app.processEvents()
        phase = phases.phase_at(t).value
        path = out_dir / f"frame_{int(t * 10):04d}_t{t:05.2f}_{phase}.png"
        splash.grab().save(str(path))
        print(f"rendered t={t:5.2f}s phase={phase:9s} -> {path.name}")

    splash.close()
    return 0


def _fake_steps():
    from desktop.splash.timeline import InitStep

    steps = [
        InitStep(key="config", label="loading configuration"),
        InitStep(key="vault", label="verifying file vault"),
        InitStep(key="security", label="arming audit chain"),
        InitStep(key="api", label="starting local api server"),
        InitStep(key="metrics", label="calibrating sensor array"),
        InitStep(key="console", label="preparing console"),
    ]
    return steps, {step.key: (lambda: (True, "")) for step in steps}


if __name__ == "__main__":
    sys.exit(main())
