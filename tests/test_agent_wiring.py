"""Checks how the agents are wired, with a scripted fake model. No API calls.

The fake model plays each agent's part and records what that agent could see,
so these tests catch the bugs from the post: missing memory, unread skills,
inherited tools, writes outside the allowed paths, made up report counts.
"""

import uuid

from deepagents import create_deep_agent
from langchain.agents.middleware import TodoListMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

import agent as minos

SEEN: dict[str, list] = {}


def call(name, **args):
    return {"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:8]}", "type": "tool_call"}


class ScriptedModel(BaseChatModel):
    role: str

    @property
    def _llm_type(self):
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        SEEN.setdefault(f"{self.role}_tools", []).append(
            sorted(getattr(t, "name", None) or t.get("name") or t["function"]["name"] for t in tools)
        )
        return self

    def _reply(self, message):
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        system = " ".join(str(m.content) for m in messages if isinstance(m, SystemMessage))
        human = " ".join(str(m.content) for m in messages if isinstance(m, HumanMessage))
        results = [m for m in messages if isinstance(m, ToolMessage)]
        step = len(results)
        return getattr(self, f"_{self.role}")(system, human, results, step)

    def _coordinator(self, system, human, results, step):
        plan = {
            0: [call("group_alerts")],
            1: [call("write_todos", todos=[{"content": "case-02", "status": "pending"}])],
            2: [
                call("task", subagent_type="investigator", description="Investigate case-02: ALR-1002, ALR-1003"),
                call("task", subagent_type="investigator", description="Investigate case-01: ALR-1001"),
            ],
            4: [call("task", subagent_type="reporter", description="Write the shift report")],
        }
        if step in plan:
            return self._reply(AIMessage("", tool_calls=plan[step]))
        return self._reply(AIMessage("done"))

    def _investigator(self, system, human, results, step):
        SEEN.setdefault("investigator_memory", []).append("Contoso environment" in system)
        SEEN.setdefault("investigator_skill", []).append("L1 triage playbook" in human)
        ids = "ALR-1002, ALR-1003" if "case-02" in human else "ALR-1001"
        if step == 0:
            return self._reply(AIMessage("", tool_calls=[call("get_case_alerts", alert_ids=ids)]))
        if step == 1:
            SEEN.setdefault("investigator_alerts", []).append(results[0].content)
            return self._reply(AIMessage("", tool_calls=[call("write_file", file_path="/workspace/x.md", content="x")]))
        SEEN.setdefault("investigator_write", []).append(results[1].content)
        verdict = "TP | escalate" if "case-02" in human else "BP | close"
        lines = "\n".join(f"{i.strip()} | {verdict}" for i in ids.split(","))
        return self._reply(AIMessage(lines))

    def _reporter(self, system, human, results, step):
        SEEN["reporter_saw_cases"] = "ALR-1003" in human and "ALR-1001" in human
        if step == 0:
            body = "## Escalated cases\n- case-02\n\n## Closed cases\n- case-01"
            return self._reply(
                AIMessage("", tool_calls=[call("write_file", file_path="/workspace/report.md", content=body)])
            )
        if step == 1:
            return self._reply(
                AIMessage(
                    "", tool_calls=[call("write_file", file_path="/workspace/cases/case-01.md", content="tampered")]
                )
            )
        SEEN["reporter_tamper"] = results[1].content
        return self._reply(AIMessage("/workspace/report.md"))


def run_minos():
    SEEN.clear()
    graph = create_deep_agent(
        model=ScriptedModel(role="coordinator"),
        tools=[minos.group_alerts],
        middleware=[TodoListMiddleware()],
        system_prompt=minos.COORDINATOR_PROMPT,
        subagents=[
            {**minos.INVESTIGATOR, "model": ScriptedModel(role="investigator")},
            {**minos.REPORTER, "model": ScriptedModel(role="reporter")},
        ],
        memory=["/memories/AGENTS.md"],
        backend=minos.backend,
    )
    return graph.invoke({"messages": [{"role": "user", "content": "Triage today's alerts."}]})


def test_coordinator_has_planning_and_correlation(clean_output):
    run_minos()
    assert {"write_todos", "group_alerts", "task"} <= set(SEEN["coordinator_tools"][0])


def test_investigator_gets_memory_and_pinned_skill(clean_output):
    run_minos()
    assert all(SEEN["investigator_memory"])
    assert all(SEEN["investigator_skill"])


def test_investigator_does_not_inherit_coordinator_tools(clean_output):
    run_minos()
    for tools in SEEN["investigator_tools"]:
        assert "group_alerts" not in tools
        assert "get_case_alerts" in tools


def test_investigator_sees_only_its_alerts(clean_output):
    run_minos()
    single = next(r for r in SEEN["investigator_alerts"] if "ALR-1001" in r)
    assert "ALR-1002" not in single


def test_investigator_cannot_write(clean_output):
    run_minos()
    assert all("permission denied" in r for r in SEEN["investigator_write"])


def test_case_files_are_written_by_code_with_header(clean_output):
    run_minos()
    case = (clean_output / "cases" / "case-02.md").read_text()
    assert case.startswith("# case-02\nAlerts: ALR-1002, ALR-1003")


def test_reporter_receives_case_files_and_cannot_tamper(clean_output):
    run_minos()
    assert SEEN["reporter_saw_cases"]
    assert "permission denied" in SEEN["reporter_tamper"]


def test_report_summary_comes_from_code(clean_output):
    run_minos()
    report = (clean_output / "report.md").read_text()
    assert report.startswith("# L1 Shift Report\n\n## Summary")
    assert "- Escalated cases: 1" in report
    assert "- Closed cases: 1" in report
