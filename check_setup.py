"""Checks the files Minos depends on, without calling the model."""

import json
import os

os.environ.setdefault("OPENAI_API_KEY", "not-needed-for-this-check")

import agent  # noqa: E402  (builds the agent, no model call)
from correlation import ALERTS_FILE  # noqa: E402

ok = True

try:
    alerts = json.loads(ALERTS_FILE.read_text(encoding="utf-8"))
    print(f"[OK]   alerts: {len(alerts)} alerts in {ALERTS_FILE.name}")
except (OSError, json.JSONDecodeError) as exc:
    ok = False
    print(f"[FAIL] alerts: {exc}")

for label, path in [("memory", "/memories/AGENTS.md"), ("skill", "/skills/l1-triage/SKILL.md")]:
    result = agent.backend.read(path)
    content = (result.file_data or {}).get("content", "") if result.error is None else ""
    if result.error:
        ok = False
        print(f"[FAIL] {label}: {result.error}")
    elif "empty contents" in content:
        ok = False
        print(f"[FAIL] {label}: file exists but is EMPTY")
    else:
        print(f"[OK]   {label}: {len(content)} chars")

raise SystemExit(0 if ok else 1)
