"""Deterministic alert correlation: groups alerts that share a user, IP or host."""

import json
import re
from pathlib import Path

ALERTS_FILE = Path(__file__).parent / "Data" / "alerts.json"


def _entity_keys(alert: dict) -> set[str]:
    entities = alert.get("entities", {})
    keys = {f"{field}:{entities[field].lower()}" for field in ("user", "host", "target") if entities.get(field)}
    keys |= {f"ip:{ip}" for ip in entities.get("ips", [])}
    return keys


def group_alerts() -> str:
    """Group the alerts in the queue into cases. Two alerts are in the same case when they
    share a user, IP or host. Returns one line per case with its alert IDs and the shared entities."""
    alerts = json.loads(ALERTS_FILE.read_text(encoding="utf-8"))
    parent = {a["id"]: a["id"] for a in alerts}

    def root(alert_id: str) -> str:
        while parent[alert_id] != alert_id:
            alert_id = parent[alert_id]
        return alert_id

    first_seen = {}
    for alert in alerts:
        for key in _entity_keys(alert):
            if key in first_seen:
                parent[root(alert["id"])] = root(first_seen[key])
            else:
                first_seen[key] = alert["id"]

    cases = {}
    for alert in alerts:
        cases.setdefault(root(alert["id"]), []).append(alert)

    lines = []
    for n, members in enumerate(cases.values(), 1):
        line = f"case-{n:02d}: {', '.join(a['id'] for a in members)}"
        if len(members) > 1:
            shared = set.intersection(*(_entity_keys(a) for a in members))
            line += f" (shared: {', '.join(sorted(shared))})"
        lines.append(line)
    return "\n".join(lines)


def get_case_alerts(alert_ids: str) -> str:
    """Return the full JSON of the given alerts only. alert_ids is a comma separated list,
    e.g. 'ALR-1002, ALR-1003'."""
    wanted = {a.strip().upper() for a in alert_ids.split(",") if a.strip()}
    alerts = json.loads(ALERTS_FILE.read_text(encoding="utf-8"))
    found = [a for a in alerts if a["id"] in wanted]
    missing = wanted - {a["id"] for a in found}
    result = json.dumps(found, indent=2, ensure_ascii=False)
    return result + (f"\nNot found: {', '.join(sorted(missing))}" if missing else "")


CASES_DIR = Path(__file__).parent / "output" / "cases"


def case_summary() -> str:
    """Count cases and verdicts from the case files. Use these numbers in the report as they are."""
    rows, escalated = [], 0
    for path in sorted(CASES_DIR.glob("case-*.md")):
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        alerts = lines[1].removeprefix("Alerts: ") if len(lines) > 1 else "?"
        verdicts = re.findall(
            r"^\W*(ALR-\d+)\W*\|\W*(TP|BP|FP)\W*\|\W*(escalate|close)\b", text, re.IGNORECASE | re.MULTILINE
        )
        decision = "escalate" if any(v[2].lower() == "escalate" for v in verdicts) else "close"
        escalated += decision == "escalate"
        rows.append(f"{path.stem} | {alerts} | {decision}")
    total_alerts = sum(len(r.split(" | ")[1].split(", ")) for r in rows)
    head = (
        f"alerts: {total_alerts}\ncases: {len(rows)}\n"
        f"escalated cases: {escalated}\nclosed cases: {len(rows) - escalated}"
    )
    return head + "\n\n" + "\n".join(rows)
