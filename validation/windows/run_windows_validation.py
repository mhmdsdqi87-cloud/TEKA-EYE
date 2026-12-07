"""TEKA EYE — REAL ENVIRONMENT VALIDATION driver for a real Windows machine.

This runs the SAME reliability scenarios that run in CI, but against a
real Windows host process on real hardware:

  V1  restart recovery   (SIGKILL-equivalent TerminateProcess + reboot)
  V2  audit integrity    (crash mid-write, power-loss truncation, tamper)
  V3  TLS                (real HTTPS server + real client verification)
  V5  resource limits    (latency, concurrency, flood, memory, uploads)

V4 (emergency stop under error conditions) additionally needs the
Control Center console running on :3000 — pass it with --console and it
is validated too; without it the console-plane checks are skipped and
recorded honestly.

Usage (from the project root):

    py -3 validation\windows\run_windows_validation.py
    py -3 validation\windows\run_windows_validation.py --console http://127.0.0.1:3000 --pin 739114

The report is written to validation\windows\report.json / report.md.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from validation.lib.harness import DEFAULT_CONSOLE_URL, DEFAULT_OPERATOR_PIN, platform_name  # noqa: E402
from validation.scenarios import v1_restart_recovery, v2_crash_audit, v3_tls, v5_resource_limits  # noqa: E402
from validation.scenarios import v4_stop_under_error  # noqa: E402

SANDBOX = Path(tempfile.gettempdir()) / "teka-validation"
REPORT_JSON = PROJECT_ROOT / "validation" / "windows" / "report.json"
REPORT_MD = PROJECT_ROOT / "validation" / "windows" / "report.md"

SCENARIOS = {
    "V1": ("Restart recovery", v1_restart_recovery.run),
    "V2": ("Audit integrity after sudden termination", v2_crash_audit.run),
    "V3": ("TLS transport and certificate validation", v3_tls.run),
    "V4": ("Emergency stop under error conditions (needs console)", v4_stop_under_error.run),
    "V5": ("Resource limits and performance under load", v5_resource_limits.run),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="TEKA EYE Windows validation driver")
    parser.add_argument("--console", default=DEFAULT_CONSOLE_URL, help="Control Center URL")
    parser.add_argument("--pin", default=DEFAULT_OPERATOR_PIN, help="operator PIN for the console")
    parser.add_argument("--skip-v4", action="store_true", help="skip the console-coupled scenario")
    parser.add_argument("--keep-sandbox", action="store_true")
    args = parser.parse_args()

    # Reuse the orchestrator's Markdown writer for identical formatting.
    from validation.run_validation import write_markdown  # noqa: E402

    selected = list(SCENARIOS.keys())
    if args.skip_v4:
        selected.remove("V4")
    ctx = {"console_url": args.console, "operator_pin": args.pin}

    print("TEKA EYE — REAL ENVIRONMENT VALIDATION (Windows)")
    print(f"  platform : {platform_name()}")
    print(f"  console  : {args.console}")
    print(f"  sandbox  : {SANDBOX}")
    print(f"  scenarios: {', '.join(selected)}")

    if not args.keep_sandbox:
        shutil.rmtree(SANDBOX, ignore_errors=True)
    SANDBOX.mkdir(parents=True, exist_ok=True)

    scenario_reports = []
    for scenario_id in selected:
        title, runner = SCENARIOS[scenario_id]
        print(f"\n=== {scenario_id} — {title} ===")
        try:
            scenario_reports.append(runner(SANDBOX, ctx).finish())
        except Exception as exc:
            print(f"    [FAIL] scenario crashed: {type(exc).__name__}: {exc}")
            scenario_reports.append({
                "id": scenario_id, "title": title,
                "started_at": "", "finished_at": datetime.now(timezone.utc).isoformat(),
                "passed": 0, "failed": 1, "skipped": 0, "total": 1,
                "verdict": "FAIL",
                "notes": [f"scenario crashed: {type(exc).__name__}: {exc}"],
                "checks": [{"name": f"{scenario_id}::scenario-crashed", "status": "FAIL",
                            "detail": f"{type(exc).__name__}: {exc}", "evidence": {}}],
            })

    totals = {
        "passed": sum(s["passed"] for s in scenario_reports),
        "failed": sum(s["failed"] for s in scenario_reports),
        "skipped": sum(s["skipped"] for s in scenario_reports),
    }
    totals["total"] = sum(totals.values())
    verdict = "FAIL" if totals["failed"] else "PASS"

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "platform": platform_name(),
        "host_version": "windows-run",
        "verdict": verdict,
        "totals": totals,
        "scenarios": scenario_reports,
    }
    REPORT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    write_markdown(report, REPORT_MD)

    print("\n=== SUMMARY ===")
    for scenario in scenario_reports:
        mark = "FAIL" if scenario["failed"] else ("PASS" if scenario["skipped"] == 0 else "PASS*")
        star = f" ({scenario['skipped']} skipped)" if scenario["skipped"] else ""
        print(f"  {scenario['id']}: {mark}{star} — {scenario['passed']}/{scenario['total']} checks")
    print(f"\n  VERDICT: {verdict} — {totals['passed']}/{totals['total']} checks passed")
    print(f"  reports: {REPORT_MD}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
