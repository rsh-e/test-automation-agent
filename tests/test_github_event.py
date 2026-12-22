import json

import pytest

from issue_test_agent.github_client import parse_event, render_summary_comment
from issue_test_agent.store import SpecStore


def _event(tmp_path, action="opened", issue_extra=None, sender_type="User"):
    issue = {
        "number": 42, "title": "Add ORCID validation", "body": "Body", "state": "open",
        "html_url": "https://github.com/o/r/issues/42", "labels": [{"name": "metadata-service"}],
        "user": {"login": "alice"}, "updated_at": "2026-12-21T10:00:00Z",
    }
    issue.update(issue_extra or {})
    path = tmp_path / "event.json"
    path.write_text(json.dumps({"action": action, "issue": issue, "sender": {"type": sender_type}}))
    return path


def test_opened_issue_is_parsed(tmp_path):
    issue, reason = parse_event(_event(tmp_path), "skip-test-gen")
    assert reason == "ok"
    assert issue.number == 42 and issue.labels == ["metadata-service"] and issue.author == "alice"


@pytest.mark.parametrize(
    "kwargs, reason_part",
    [
        ({"action": "closed"}, "not handled"),
        ({"issue_extra": {"pull_request": {"url": "x"}}}, "pull request"),
        ({"sender_type": "Bot"}, "bot"),
        ({"issue_extra": {"labels": [{"name": "skip-test-gen"}]}}, "skip-test-gen"),
    ],
)
def test_ignored_events(tmp_path, kwargs, reason_part):
    issue, reason = parse_event(_event(tmp_path, **kwargs), "skip-test-gen")
    assert issue is None
    assert reason_part in reason


def test_null_body_becomes_empty_string(tmp_path):
    issue, _ = parse_event(_event(tmp_path, issue_extra={"body": None}), "skip-test-gen")
    assert issue.body == ""


def test_summary_comment_lists_criteria_and_questions(tmp_path, seed_issues, spec, ctx):
    record = SpecStore(tmp_path).save(seed_issues[1], spec, "claude-opus-5-5", ["one warning"])
    body = render_summary_comment(record, "SF", ctx.team_for(spec.service))
    assert "SF-2-AC1" in body and spec.acceptance_criteria[0].title in body
    assert spec.open_questions[0] in body
    assert "one warning" in body
    assert "Team Codex" in body
