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
from langchain_core.messages import HumanMessage

from correlation import case_summary, get_case_alerts, group_alerts

load_dotenv()
LAB_DIR = Path(__file__).parent

COORDINATOR_MODEL = "openai:gpt-4o-mini"  # mechanical work: plan and delegate
INVESTIGATOR_MODEL = "openai:gpt-4.1"  # judgment: the verdicts
REPORTER_MODEL = "openai:gpt-4o-mini"  # summarizing files that already exist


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
        task = messages[0].text
        match = re.search(r"case-\d+", task)
        case_id = match.group(0) if match else "case-unknown"
        alert_ids = sorted(set(re.findall(r"ALR-\d+", task)))
        header = f"# {case_id}\nAlerts: {', '.join(alert_ids)}\n\n"
        backend.write(f"/workspace/cases/{case_id}.md", header + messages[-1].text)


class InjectCaseFiles(AgentMiddleware):
    """Puts every case file into the reporter's conversation before its first model call."""

    def before_agent(self, state, runtime):
        cases = sorted((LAB_DIR / "output" / "cases").glob("case-*.md"))
        text = "\n\n---\n\n".join(p.read_text(encoding="utf-8") for p in cases)
        return {"messages": [HumanMessage(content=f"These are today's case files:\n\n{text}")]}


class AddReportSummary(AgentMiddleware):
    """Puts the counts from case_summary at the top of report.md, so the model never writes them."""

    def after_agent(self, state, runtime):
        counts = case_summary().split("\n\n")[0]
        summary = "\n".join(f"- {line[0].upper()}{line[1:]}" for line in counts.splitlines())
        result = backend.read("/workspace/report.md")
        body = (result.file_data or {}).get("content", "") if result.error is None else ""
        backend.write("/workspace/report.md", f"# L1 Shift Report\n\n## Summary\n{summary}\n\n{body}")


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
    "description": (
        "Writes the shift report for L2 from the case files. Call it once, after every case is investigated."
    ),
    "system_prompt": (
        "You write the L1 shift report for the L2 team.\n"
        "The case files are in the conversation. Use only what they say. "
        "Do not invent teams, customers, errors or actions.\n"
        "Write /workspace/report.md with two sections and nothing else (no title, no summary, no counts):\n"
        "## Escalated cases: for each case, its case id, all its alert IDs, what happened, "
        "why it is escalated and the next step, taken from the case file.\n"
        "## Closed cases: one line per case with its case id, alert IDs and the reason from the case file.\n"
        "Every case file must appear in the report. Reply with the report path."
    ),
    "model": model(REPORTER_MODEL),
    "tools": [],
    "middleware": [InjectCaseFiles(), AddReportSummary()],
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
        stream_mode="updates",
        subgraphs=True,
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
