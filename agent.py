"""Minos: L1 SOC triage with Deep Agents. Step 5: investigator subagent + correlation."""

from pathlib import Path

from deepagents import MemoryMiddleware, create_deep_agent
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

from correlation import group_alerts

load_dotenv()
LAB_DIR = Path(__file__).parent


def folder(name: str) -> FilesystemBackend:
    return FilesystemBackend(root_dir=LAB_DIR / name, virtual_mode=True)


backend = CompositeBackend(
    default=StateBackend(),
    routes={
        "/alerts/": folder("Data"),
        "/memories/": folder("memories"),
        "/skills/": folder("skills"),
        "/workspace/": folder("output"),
    },
)

INVESTIGATOR = {
    "name": "investigator",
    "description": "Investigates one case (one or more related alerts). Give it a case id and the alert IDs only.",
    "system_prompt": (
        "You are an L1 investigator.\n"
        "1. Read /alerts/alerts.json and use only the alerts whose IDs are in your task.\n"
        "2. Read the l1-triage skill and follow it.\n"
        "3. If the case has more than one alert, explain how they relate before giving verdicts.\n"
        "4. Write your full analysis to /workspace/cases/<case id>.md.\n"
        "Reply with one line per alert (ID | verdict | escalate or close) and the file path."
    ),
    "skills": ["/skills/"],
    "middleware": [MemoryMiddleware(backend=backend, sources=["/memories/AGENTS.md"])],
}

COORDINATOR_PROMPT = (
    "You are Minos, the L1 triage coordinator.\n"
    "1. Call group_alerts to get today's cases. Do not regroup them.\n"
    "2. Create one todo per case with write_todos.\n"
    "3. For each case call task with subagent_type 'investigator', passing the case id and alert IDs only. "
    "Do not summarize the alerts.\n"
    "4. Finish with one line per case: case id, alert IDs, verdict, escalate or close."
)

agent = create_deep_agent(
    model=init_chat_model("openai:gpt-4o-mini", temperature=0),
    tools=[group_alerts],
    system_prompt=COORDINATOR_PROMPT,
    subagents=[INVESTIGATOR],
    memory=["/memories/AGENTS.md"],
    skills=["/skills/"],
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