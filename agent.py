from pathlib import Path
from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend
from dotenv import load_dotenv

load_dotenv()
LAB_DIR = Path(__file__).parent

backend = CompositeBackend(
    default=StateBackend(),
    routes={
        "/alerts/": FilesystemBackend(root_dir=LAB_DIR / "Data", virtual_mode=True),
        "/memories/": FilesystemBackend(root_dir=LAB_DIR / "memories", virtual_mode=True)
        },
)

agent = create_deep_agent(
    model="openai:gpt-4o-mini",
    system_prompt=(
        "You are an L1 SOC analyst. Read /alerts/alerts.json. "
        "For each alert say: true positive, benign positive or false positive, "
        "and whether it needs escalation to L2. One line per alert."
    ),
    memory=["/memories/AGENTS.md"],
    backend=backend,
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