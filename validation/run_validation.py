"""TEKA EYE — REAL ENVIRONMENT VALIDATION orchestrator.

Runs every validation scenario against REAL processes (the actual host
API on uvicorn, and — where the scenario needs it — the actual running
Control Center), injects genuine failures, and writes an auditable
report in two formats:

  validation/report.json   machine-readable evidence (CI-diffable)
  validation/report.md     the human verdict sheet

Exit code 0 means: no scenario FAILED. Skips are reported honestly and
never count as success for the affected check — they mean the check
could not be executed in this environment and must be re-run where it
can (see validation/windows for the real-Windows driver).

Run:  python3 validation/run_validation.py [--only V1 V2 ...]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from validation.lib.harness import (  # noqa: E402
    DEFAULT_CONSOLE_URL, DEFAULT_OPERATOR_PIN, PROJECT_ROOT as ROOT,
    platform_name, utc_now_iso,
)
from validation.scenarios import (  # noqa: E402
    v1_restart_recovery, v2_crash_audit, v3_tls, v4_stop_under_error,
    v5_resource_limits,
)

SANDBOX = Path(os.environ.get("TEKA_VALIDATION_ROOT", "/tmp/teka-validation"))
REPORT_JSON = PROJECT_ROOT / "validation" / "report.json"
REPORT_MD = PROJECT_ROOT / "validation" / "report.md"

SCENARIOS = {
    "V1": ("Restart recovery", v1_restart_recovery.run),
    "V2": ("Audit integrity after sudden termination", v2_crash_audit.run),
    "V3": ("TLS transport and certificate validation", v3_tls.run),
    "V4": ("Emergency stop and revocation under error conditions", v4_stop_under_error.run),
    "V5": ("Resource limits and performance under load", v5_resource_limits.run),
}


def write_markdown(report: dict, path: Path) -> None:
    lines: list[str] = []
    lines.append("# TEKA EYE — REAL ENVIRONMENT VALIDATION REPORT")
    lines.append("")
    lines.append(f"- Generated: {report['generated_at']}")
    lines.append(f"- Platform: {report['platform']}")
    lines.append(f"- Host version: {report['host_version']}")
    lines.append(f"- Overall verdict: **{report['verdict']}** "
                 f"({report['totals']['passed']} passed, {report['totals']['failed']} failed, "
                 f"{report['totals']['skipped']} skipped of {report['totals']['total']} checks)")
    lines.append("")
    lines.append("| Scenario | Verdict | PASS | FAIL | SKIP |")
    lines.append("|---|---|---|---|---|")
    for scenario in report["scenarios"]:
        lines.append(f"| {scenario['id']} — {scenario['title']} | **{scenario['verdict']}** "
                     f"| {scenario['passed']} | {scenario['failed']} | {scenario['skipped']} |")
    lines.append("")
    for scenario in report["scenarios"]:
        lines.append(f"## {scenario['id']} — {scenario['title']}")
        lines.append("")
        if scenario.get("notes"):
            for note in scenario["notes"]:
                lines.append(f"> NOTE: {note}")
            lines.append("")
        lines.append("| Check | Status | Detail |")
        lines.append("|---|---|---|")
        for check in scenario["checks"]:
            detail = check["detail"].replace("|", "\\|")
            lines.append(f"| `{check['name']}` | {check['status']} | {detail} |")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="TEKA EYE real environment validation")
    parser.add_argument("--only", nargs="+", choices=SCENARIOS.keys(),
                        help="run a subset of scenarios")
    parser.add_argument("--keep-sandbox", action="store_true",
                        help="keep the /tmp sandbox for post-mortem inspection")
    args = parser.parse_args()

    console_url = os.environ.get("TEKA_VALIDATION_CONSOLE_URL", DEFAULT_CONSOLE_URL)
    operator_pin = os.environ.get("TEKA_VALIDATION_OPERATOR_PIN", DEFAULT_OPERATOR_PIN)
    ctx = {"console_url": console_url, "operator_pin": operator_pin}

    selected = args.only or list(SCENARIOS.keys())
    print("TEKA EYE — REAL ENVIRONMENT VALIDATION")
    print(f"  platform   : {platform_name()}")
    print(f"  console    : {console_url}")
    print(f"  sandbox    : {SANDBOX}")
    print(f"  scenarios  : {', '.join(selected)}")

    if not args.keep_sandbox:
        shutil.rmtree(SANDBOX, ignore_errors=True)
    SANDBOX.mkdir(parents=True, exist_ok=True)

    scenario_reports: list[dict] = []
    for scenario_id in selected:
        title, runner = SCENARIOS[scenario_id]
        print(f"\n=== {scenario_id} — {title} ===")
        try:
            scenario_reports.append(runner(SANDBOX, ctx).finish())
        except Exception as exc:  # a crashing scenario is itself a FAIL
            print(f"    [FAIL] scenario crashed: {type(exc).__name__}: {exc}")
            scenario_reports.append({
                "id": scenario_id, "title": title,
                "started_at": utc_now_iso(), "finished_at": utc_now_iso(),
                "passed": 0, "failed": 1, "skipped": 0, "total": 1,
                "verdict": "FAIL", "notes": [f"scenario crashed: {type(exc).__name__}: {exc}"],
                "checks": [{"name": f"{scenario_id}::scenario-crashed", "status": "FAIL",
                            "detail": f"{type(exc).__name__}: {exc}", "evidence": {}}],
            })

    totals = {
        "passed": sum(s["passed"] for s in scenario_reports),
        "failed": sum(s["failed"] for s in scenario_reports),
        "skipped": sum(s["skipped"] for s in scenario_reports),
    }
    totals["total"] = totals["passed"] + totals["failed"] + totals["skipped"]
    verdict = "FAIL" if totals["failed"] else "PASS"

    host_version = "unknown"
    try:
        sys.path.insert(0, str(ROOT))
        from host.server import HOST_VERSION  # noqa: E402
        host_version = HOST_VERSION
    except Exception:
        pass

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "platform": platform_name(),
        "host_version": host_version,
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
    print(f"  reports: {REPORT_JSON}")
    print(f"           {REPORT_MD}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
