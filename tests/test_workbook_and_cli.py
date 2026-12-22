import json

from openpyxl import load_workbook

from issue_test_agent.cli import main
from conftest import ROOT


def _run(tmp_path, monkeypatch, *args):
    monkeypatch.setenv("TEST_AGENT_SPECS_DIR", str(tmp_path / "specs"))
    monkeypatch.setenv("TEST_AGENT_WORKBOOK", str(tmp_path / "catalog.xlsx"))
    return main(["--generator", "replay", "--replay-dir", str(ROOT / "seed" / "generated"), *args])


def test_run_end_to_end_builds_catalog(tmp_path, monkeypatch, capsys):
    code = _run(tmp_path, monkeypatch, "run", "--issues-file", str(ROOT / "seed" / "issues.json"))
    assert code == 0
    summary = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert summary["generated"] == list(range(1, 13))

    wb = load_workbook(tmp_path / "catalog.xlsx")
    assert wb.sheetnames == [
        "Read Me", "Dashboard", "Issues", "Acceptance Criteria", "Test Cases", "Traceability", "Run Log"
    ]
    expected_tcs = sum(
        len(json.loads(p.read_text())["test_cases"]) for p in (ROOT / "seed" / "generated").glob("issue-*.json")
    )
    tc = wb["Test Cases"]
    assert tc.max_row - 1 == expected_tcs
    assert tc["A2"].value == "SF-1-TC01"
    assert tc["F2"].value.endswith(";")  # delimiter the AC coverage COUNTIF relies on
    assert tc["R2"].value == "Not Run" and tc["S2"].value == "Pending Review"
    validated = {str(r) for dv in tc.data_validations.dataValidation for r in dv.sqref.ranges}
    assert any(r.startswith("R2:") for r in validated) and any(r.startswith("S2:") for r in validated)
    assert wb["Acceptance Criteria"]["I2"].value.startswith("=COUNTIF('Test Cases'!$F:$F")
    assert all(c.font.name == "Arial" for c in tc[1])


def test_second_run_skips_unchanged_issues(tmp_path, monkeypatch, capsys):
    issues = str(ROOT / "seed" / "issues.json")
    _run(tmp_path, monkeypatch, "--no-workbook", "run", "--issues-file", issues)
    capsys.readouterr()
    _run(tmp_path, monkeypatch, "--no-workbook", "run", "--issues-file", issues)
    summary = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert summary["generated"] == [] and len(summary["skipped"]) == 12


def test_from_event_ignores_skip_label(tmp_path, monkeypatch, capsys):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({
        "action": "opened", "sender": {"type": "User"},
        "issue": {"number": 1, "title": "t", "body": "b", "labels": [{"name": "skip-test-gen"}]},
    }))
    assert _run(tmp_path, monkeypatch, "--no-workbook", "from-event", "--event-path", str(event)) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["generated"] == []


def test_failed_generation_returns_nonzero(tmp_path, monkeypatch):
    issues = tmp_path / "issues.json"
    issues.write_text(json.dumps([{"number": 999, "title": "No replay spec exists"}]))
    assert _run(tmp_path, monkeypatch, "--no-workbook", "run", "--issues-file", str(issues)) == 1


def test_validate_passes_on_repo_specs(monkeypatch, capsys):
    monkeypatch.setenv("TEST_AGENT_SPECS_DIR", str(ROOT / "test-specs"))
    assert main(["validate"]) == 0
    assert "0 problem(s)" in capsys.readouterr().out


def test_validate_fails_on_broken_hand_edit(tmp_path, monkeypatch, capsys):
    _run(tmp_path, monkeypatch, "--no-workbook", "run", "--issues-file", str(ROOT / "seed" / "issues.json"))
    path = tmp_path / "specs" / "issue-0003.json"
    data = json.loads(path.read_text())
    data["spec"]["test_cases"][0]["acceptance_criteria"] = ["AC99"]
    path.write_text(json.dumps(data))
    assert main(["validate"]) == 1
    assert "issue #3" in capsys.readouterr().out
