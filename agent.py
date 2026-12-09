from pathlib import Path
from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from langchain.chat_models import init_chat_model
from dotenv import load_dotenv

load_dotenv()
LAB_DIR = Path(__file__).parent

backend = CompositeBackend(
    default=StateBackend(),
    routes={
        "/alerts/": FilesystemBackend(root_dir=LAB_DIR / "Data", virtual_mode=True),
        "/memories/": FilesystemBackend(root_dir=LAB_DIR / "memories", virtual_mode=True),
        "/skills/": FilesystemBackend(root_dir=LAB_DIR / "skills", virtual_mode=True),
        },
)

agent = create_deep_agent(
    model=init_chat_model("openai:gpt-4o-mini",temperature=0),
    system_prompt=(
        "You are Minos, an L1 SOC analyst. "
        "Before triaging, read the l1-triage skill and follow its verdict definitions and output format. "
        "Triage every alert in /alerts/alerts.json."
    ),
    memory=["/memories/AGENTS.md"],
    backend=backend,
    skills=["/skills/"],
)

if __name__ == "__main__":
    for namespace, update in agent.stream(
        {"messages": [{"role": "user", "content": "Triage today's alerts."}]},
        stream_mode="updates", subgraphs=True,
    ):
        for node in update.values():
            if not isinstance(node, dict):
                continue
            for msg in node.get("messages", []) or []:
                for call in getattr(msg, "tool_calls", None) or []:
                    print(f"-> {call['name']} {call['args']}")
                if msg.type == "ai" and msg.text:
                    print(f"\n{msg.text}")