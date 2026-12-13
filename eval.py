"""Dynamic test: runs Minos end to end against the lab alerts and checks the outcome.

Compares the case files the agent wrote with Data/expected.json and fails if
any case is grouped differently, any real incident was closed (false negative)
or any benign case was escalated (false positive). Needs OPENAI_API_KEY.
"""

import json
import shutil
import sys
from pathlib import Path

LAB_DIR = Path(__file__).parent
OUTPUT = LAB_DIR / "output"


def actual_cases() -> dict[str, str]:
    from correlation import case_summary

    rows = case_summary().split("\n\n", 1)[1].splitlines()
    cases = {}
    for row in rows:
        _, alerts, decision = (part.strip() for part in row.split("|"))
        cases[",".join(sorted(a.strip() for a in alerts.split(",")))] = decision
    return cases


def main() -> int:
    shutil.rmtree(OUTPUT, ignore_errors=True)

    from agent import agent

    agent.invoke({"messages": [{"role": "user", "content": "Triage today's alerts."}]})

    expected = json.loads((LAB_DIR / "Data" / "expected.json").read_text(encoding="utf-8"))["cases"]
    actual = actual_cases()

    failures = []
    for case, want in expected.items():
        got = actual.get(case)
        if got is None:
            failures.append(f"MISSING  {case}: expected {want}, case not found")
        elif want == "escalate" and got == "close":
            failures.append(f"FALSE NEGATIVE  {case}: real incident was closed")
        elif want == "close" and got == "escalate":
            failures.append(f"FALSE POSITIVE  {case}: escalated without need")
    for case in actual.keys() - expected.keys():
        failures.append(f"UNEXPECTED  {case}: grouping differs from expected")

    report = OUTPUT / "report.md"
    print(f"cases expected: {len(expected)}  cases found: {len(actual)}  report written: {report.exists()}")
    for line in failures:
        print(line)
    print("PASS" if not failures else f"FAIL ({len(failures)} issues)")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
