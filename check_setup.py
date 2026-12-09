"""Checks what Minos actually sees through the backend, without calling the model."""

import os

os.environ.setdefault("OPENAI_API_KEY", "not-needed-for-this-check")

import agent  # noqa: E402  (builds the agent, no model call)

backend = agent.backend

for label, path in [("alerts", "/alerts/alerts.json"),
                    ("memory", "/memories/AGENTS.md"),
                    ("skill", "/skills/l1-triage/SKILL.md")]:
    r = backend.read(path)
    content = (r.file_data or {}).get("content", "") if r.error is None else ""
    if r.error:
        print(f"[FAIL] {label}: {r.error}")
    elif "empty contents" in content:
        print(f"[FAIL] {label}: file exists but is EMPTY")
    else:
        print(f"[OK]   {label}: {len(content)} chars")

print("\n/skills/ contains:", [e["path"] for e in (backend.ls("/skills/").entries or [])])

src = open(agent.__file__, encoding="utf-8").read()
print("memory= passed to create_deep_agent:", "memory=" in src)
print("skills= passed to create_deep_agent:", "skills=" in src)