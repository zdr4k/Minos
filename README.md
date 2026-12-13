# Minos: L1 SOC triage with Deep Agents

[![CI](https://github.com/zdr4k/Minos-SOC-DeepAgent/actions/workflows/ci.yml/badge.svg)](https://github.com/zdr4k/Minos-SOC-DeepAgent/actions/workflows/ci.yml)
[![Security](https://github.com/zdr4k/Minos-SOC-DeepAgent/actions/workflows/security.yml/badge.svg)](https://github.com/zdr4k/Minos-SOC-DeepAgent/actions/workflows/security.yml)

Minos is a lab built with [LangChain Deep Agents](https://github.com/langchain-ai/deepagents). It reads a queue of security alerts, groups related alerts into cases, decides which ones need an analyst and closes the rest with evidence.

Companion code for **Underground Labs #03** on The Big Rollback.

## How it works

* **Coordinator (Minos)** reads the alert queue, groups alerts that share a user, IP or host into cases, and plans one todo per case.
* **Investigator subagent** gets a case id and alert IDs only. It reads the original alerts, the environment context and the triage playbook, then writes its analysis to a case file.
* **Memory** (`memories/AGENTS.md`) holds facts about the environment: VPN ranges, service accounts, management tools, identity policy.
* **Skill** (`skills/l1-triage/SKILL.md`) holds the triage criteria: verdict definitions, escalation rules and the output format.

The agents only see virtual paths. A `CompositeBackend` maps each one to a local folder:

```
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

Every tool call is printed with the agent that made it (`[minos]` or `[subagent]`). Case files land in `output/cases/` and the shift report in `output/report.md`.

## Layout

```
agent.py                    coordinator, investigator, reporter and backend
correlation.py              group_alerts, get_case_alerts, case_summary
eval.py                     end to end eval against Data/expected.json
check_setup.py              verifies alerts, memory and skill are readable
Data/alerts.json            alert queue
Data/expected.json          ground truth for eval.py
tests/                      unit and wiring tests (no API calls)
.github/                    CI, security and eval workflows, Dependabot
memories/AGENTS.md          environment context
skills/l1-triage/SKILL.md   L1 triage playbook
output/                     created on run (git ignored)
```

## Things to try

* Remove `memory=` and watch the escalations go up.
* Change the prompt back to "one line per alert" and check whether the agent still opens the skill.
* Swap `gpt-4o-mini` for a larger model and compare the case files.
* Add your own alerts and environment facts.

## CI and security checks

Every push and pull request runs:

* **CI**: Ruff lint and format check, `check_setup.py`, and the test suite. The tests drive the real agent graph with a scripted fake model, so they check the wiring (memory and skill reach the investigator, tools are not inherited, permissions block writes, report counts come from code) without calling any API.
* **SAST**: CodeQL with the `security-extended` queries, and Bandit.
* **Dependency audit**: pip-audit against `requirements.txt`. Dependabot opens update PRs weekly.
* **Secret scan**: Gitleaks over the full git history.

The security workflow also runs weekly, so new advisories show up even when the code does not change.

**Agent eval** is the dynamic test. Minos has no web endpoint, so classic DAST does not apply. Instead, `eval.py` runs the agent for real and compares its cases with `Data/expected.json`, failing on missed incidents (false negatives), unneeded escalations and wrong grouping. It is manual only, because it calls the OpenAI API:

```bash
python eval.py
```

On GitHub: Actions, Agent eval, Run workflow. It needs an `OPENAI_API_KEY` repository secret.

## Limitations

* The alerts are synthetic and written to teach. Real queues are messier.
* Environment context is hand written. In production it would come from a CMDB and an identity provider.
* Minos only recommends. It takes no containment action.
