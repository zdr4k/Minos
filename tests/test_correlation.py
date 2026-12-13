import json

import correlation


def test_group_alerts_finds_seven_cases():
    lines = correlation.group_alerts().splitlines()
    assert len(lines) == 7


def test_mfa_fatigue_and_forwarding_rule_are_one_case():
    case = next(line for line in correlation.group_alerts().splitlines() if "ALR-1002" in line)
    assert "ALR-1003" in case
    assert "user:luca.bianchi@contoso.com" in case
    assert "ip:45.155.205.233" in case


def test_unrelated_endpoint_alerts_stay_apart():
    lines = correlation.group_alerts().splitlines()
    assert not any("ALR-1004" in line and "ALR-1008" in line for line in lines)


def test_get_case_alerts_returns_only_requested_ids():
    result = correlation.get_case_alerts("ALR-1002, alr-1003")
    alerts = json.loads(result)
    assert {a["id"] for a in alerts} == {"ALR-1002", "ALR-1003"}


def test_get_case_alerts_reports_missing_ids():
    assert "Not found: ALR-9999" in correlation.get_case_alerts("ALR-1001, ALR-9999")


def test_case_summary_counts_cases(tmp_path, monkeypatch):
    monkeypatch.setattr(correlation, "CASES_DIR", tmp_path)
    (tmp_path / "case-01.md").write_text("# case-01\nAlerts: ALR-1001\n\nALR-1001 | BP | close\n")
    (tmp_path / "case-02.md").write_text(
        "# case-02\nAlerts: ALR-1002, ALR-1003\n\n**ALR-1002 | TP | escalate**\nALR-1003 | TP | Escalate\n"
    )
    summary = correlation.case_summary()
    assert "alerts: 3" in summary
    assert "escalated cases: 1" in summary
    assert "closed cases: 1" in summary


def test_case_summary_ignores_template_text(tmp_path, monkeypatch):
    """A line like 'ID | verdict | escalate or close' must not count as an escalation."""
    monkeypatch.setattr(correlation, "CASES_DIR", tmp_path)
    (tmp_path / "case-01.md").write_text(
        "# case-01\nAlerts: ALR-1001\n\nFormat: ID | verdict | escalate or close\n\nALR-1001 | BP | close\n"
    )
    assert "case-01 | ALR-1001 | close" in correlation.case_summary()
