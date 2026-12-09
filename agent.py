"""Minos: L1 SOC triage with Deep Agents.

Coordinator groups alerts into cases (in code), investigators judge each case,
a reporter writes the shift report for L2.
"""

import re
from pathlib import Path

from deepagents import FilesystemPermission, MemoryMiddleware, create_deep_agent
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from dotenv import load_dotenv
from langchain.agents.middleware import AgentMiddleware, TodoListMiddleware
from langchain.chat_models import init_chat_model

from correlation import get_case_alerts, group_alerts

load_dotenv()
LAB_DIR = Path(__file__).parent

COORDINATOR_MODEL = "openai:gpt-4o-mini"   # mechanical work: plan and delegate
INVESTIGATOR_MODEL = "openai:gpt-4.1"      # judgment: the verdicts
REPORTER_MODEL = "openai:gpt-4o-mini"      # summarizing files that already exist


def model(name: str):
    return init_chat_model(name, temperature=0)


def folder(name: str) -> FilesystemBackend:
    return FilesystemBackend(root_dir=LAB_DIR / name, virtual_mode=True)


backend = CompositeBackend(
    default=StateBackend(),
    routes={
        "/memories/": folder("memories"),
        "/skills/": folder("skills"),
        "/workspace/": folder("output"),
    },
)


# ---------- Middleware: take the decisions away from the model ----------

class PinSkill(AgentMiddleware):
    """Loads a skill into the conversation before the first model call."""

    def __init__(self, skill_name: str):
        super().__init__()
        self.skill_name = skill_name

    def before_agent(self, state, runtime):
        return {"pinned_skills": [self.skill_name]}


class SaveCaseFile(AgentMiddleware):
    """Writes the investigator's final answer to /workspace/cases/<case id>.md."""

    def after_agent(self, state, runtime):
        messages = state["messages"]
        match = re.search(r"case-\d+", messages[0].text)
        case_id = match.group(0) if match else "case-unknown"
        backend.write(f"/workspace/cases/{case_id}.md", messages[-1].text)
        return None


# ---------- Subagents ----------

INVESTIGATOR = {
    "name": "investigator",
    "description": "Investigates one case (one or more related alerts). Give it a case id and the alert IDs only.",
    "system_prompt": (
        "You are an L1 investigator.\n"
        "1. Call get_case_alerts with the alert IDs from your task. Do not look at other alerts.\n"
        "2. Follow the l1-triage skill.\n"
        "3. If the case has more than one alert, explain how they relate before giving verdicts.\n"
        "Your final answer is the case file: the relationship (if any), then one verdict block per alert."
    ),
    "model": model(INVESTIGATOR_MODEL),
    "tools": [get_case_alerts],
    "skills": ["/skills/"],
    "middleware": [
        MemoryMiddleware(backend=backend, sources=["/memories/AGENTS.md"]),
        PinSkill("l1-triage"),
        SaveCaseFile(),
    ],
    "permissions": [FilesystemPermission(operations=["write"], paths=["/**"], mode="deny")],
}

REPORTER = {
    "name": "reporter",
    "description": "Writes the shift report for L2 from the case files. Call it once, after every case is investigated.",
    "system_prompt": (
        "You write the L1 shift report for the L2 team.\n"
        "Read every file in /workspace/cases/ and write /workspace/report.md with:\n"
        "1. Summary: number of alerts, cases, escalations and closures.\n"
        "2. Escalated cases first: case id, alert IDs, what happened, why it is escalated, next step.\n"
        "3. Closed cases: one line each with the reason.\n"
        "Use only what the case files say. Reply with the report path."
    ),
    "model": model(REPORTER_MODEL),
    "tools": [],
    "permissions": [
        FilesystemPermission(operations=["write"], paths=["/workspace/report.md"], mode="allow"),
        FilesystemPermission(operations=["write"], paths=["/**"], mode="deny"),
    ],
}

# ---------- Coordinator ----------

COORDINATOR_PROMPT = (
    "You are Minos, the L1 triage coordinator.\n"
    "1. Call group_alerts to get today's cases. Do not regroup them.\n"
    "2. Create one todo per case with write_todos, plus a final todo for the report.\n"
    "3. For each case call task with subagent_type 'investigator', passing the case id and alert IDs only. "
    "Do not summarize the alerts.\n"
    "4. When every case is done, call task with subagent_type 'reporter'.\n"
    "5. Finish with one line per case (case id, alert IDs, escalate or close) and the report path."
)

agent = create_deep_agent(
    model=model(COORDINATOR_MODEL),
    tools=[group_alerts],
    middleware=[TodoListMiddleware()],
    system_prompt=COORDINATOR_PROMPT,
    subagents=[INVESTIGATOR, REPORTER],
    memory=["/memories/AGENTS.md"],
    backend=backend,
)

if __name__ == "__main__":
    for namespace, update in agent.stream(
        {"messages": [{"role": "user", "content": "Triage today's alerts."}]},
        stream_mode="updates", subgraphs=True,
    ):
        who = "subagent" if namespace else "minos"
        for node in update.values():
            if not isinstance(node, dict):
                continue
            for msg in node.get("messages", []) or []:
                for call in getattr(msg, "tool_calls", None) or []:
                    print(f"[{who}] -> {call['name']} {call['args']}")
                if msg.type == "ai" and msg.text and not namespace:
                    print(f"\n{msg.text}")