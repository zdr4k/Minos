# Minos: L1 SOC triage with Deep Agents

Minos is a lab built with [LangChain Deep Agents](https://github.com/langchain-ai/deepagents). It reads a queue of security alerts, groups related alerts into cases, decides which ones need an analyst and closes the rest with evidence.

Companion code for **Underground Labs #03** on The Big Rollback.

## How it works

* **Coordinator (Minos)** reads the alert queue, groups alerts that share a user, IP or host into cases, and plans one todo per case.
* **Investigator subagent** gets a case id and alert IDs only. It reads the original alerts, the environment context and the triage playbook, then writes its analysis to a case file.
* **Memory** (`memories/AGENTS.md`) holds facts about the environment: VPN ranges, service accounts, management tools, identity policy.
* **Skill** (`skills/l1-triage/SKILL.md`) holds the triage criteria: verdict definitions, escalation rules and the output format.

The agents only see virtual paths. A `CompositeBackend` maps each one to a local folder:

```
/alerts/     -> Data/          alert queue (input)
/memories/   -> memories/      environment context
/skills/     -> skills/        playbooks
/workspace/  -> output/        case files written by the agents
anything else                  in graph state, gone after the run
```

## The scenario

`Data/alerts.json` has eight synthetic alerts in the shape of Microsoft Sentinel and Defender XDR alerts. Most are noise. One incident is spread across two of them: an MFA fatigue attack (ALR-1002) followed by a mail forwarding rule on the same account from the same IP (ALR-1003).

Expected outcome: escalate the ALR-1002 and ALR-1003 case and ALR-1007 (Global Administrator assigned outside PIM), close everything else.

## Setup

Requires Python 3.11 or later and an OpenAI API key.

```bash
git clone https://github.com/zdr4k/Minos-SOC-DeepAgent.git
cd Minos-SOC-DeepAgent
pip install -r requirements.txt
cp .env.example .env        # then add your OPENAI_API_KEY
```

Check that the agent can see its files before spending tokens:

```bash
python check_setup.py
```

## Run

```bash
python agent.py
```

Every step is printed with the agent that took it (`[minos]`, `[investigator #2]`) and saved to `output/trace.jsonl`. Case files land in `output/cases/`.

## Layout

```
agent.py                    coordinator, investigator and backend
trace_printer.py            labeled trace and JSONL log
check_setup.py              verifies alerts, memory and skill are readable
Data/alerts.json            alert queue
memories/AGENTS.md          environment context
skills/l1-triage/SKILL.md   L1 triage playbook
output/                     created on run (git ignored)
```

## Things to try

* Remove `memory=` and watch the escalations go up.
* Change the prompt back to "one line per alert" and check whether the agent still opens the skill.
* Swap `gpt-4o-mini` for a larger model and compare the case files.
* Add your own alerts and environment facts.

## Limitations

* The alerts are synthetic and written to teach. Real queues are messier.
* Environment context is hand written. In production it would come from a CMDB and an identity provider.
* Minos only recommends. It takes no containment action.