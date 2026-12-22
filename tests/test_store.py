from datetime import datetime, timezone

from issue_test_agent.models import GeneratedSpec, ReviewState
from issue_test_agent.store import SpecStore, issue_fingerprint

T0 = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)


def test_first_save_creates_revision_1_and_runlog(tmp_path, seed_issues, spec):
    store = SpecStore(tmp_path)
    issue = seed_issues[1]
    record = store.save(issue, spec, "claude-opus-5-5", [], now=T0)

    assert record.revision == 1
    assert record.generated_at == "2026-12-21T09:00:00+00:00"
    assert (tmp_path / "issue-0002.json").exists()
    assert set(record.review) == {tc.ref for tc in spec.test_cases}
    assert all(r.review_status == "Pending Review" for r in record.review.values())
    assert store.read_runlog()[0]["test_cases"] == len(spec.test_cases)
    assert (tmp_path / "runlog" / "issue-0002.jsonl").exists()


def test_unchanged_issue_does_not_need_generation(tmp_path, seed_issues, spec):
    store = SpecStore(tmp_path)
    issue = seed_issues[1]
    assert store.needs_generation(issue)
    store.save(issue, spec, "g", [])
    assert not store.needs_generation(issue)


def test_edited_body_or_labels_need_regeneration_but_label_order_does_not(tmp_path, seed_issues, spec):
    store = SpecStore(tmp_path)
    issue = seed_issues[1]
    store.save(issue, spec, "g", [])
    assert store.needs_generation(issue.model_copy(update={"body": issue.body + "\nAlso accept http:// prefix."}))
    assert store.needs_generation(issue.model_copy(update={"labels": issue.labels + ["priority:high"]}))
    assert not store.needs_generation(issue.model_copy(update={"labels": list(reversed(issue.labels))}))
    assert issue_fingerprint(issue) == issue_fingerprint(issue.model_copy(update={"updated_at": "later"}))


def test_review_state_kept_for_unchanged_tests_and_reset_for_changed(tmp_path, seed_issues, raw_spec):
    store = SpecStore(tmp_path)
    issue = seed_issues[1]
    first = store.save(issue, GeneratedSpec.model_validate(raw_spec), "g", [])
    approved = ReviewState(execution_status="Pass", review_status="Approved", reviewer="qa.lead", notes="ok")
    first.review["TC01"] = approved
    first.review["TC02"] = approved
    store.path_for(issue.number).write_text(first.model_dump_json(indent=2))

    raw_spec["test_cases"][1]["expected_result"] = "Returns False and logs a warning."  # TC02 changed
    second = store.save(issue, GeneratedSpec.model_validate(raw_spec), "g", [])

    assert second.revision == 2
    assert second.review["TC01"] == approved
    assert second.review["TC02"] == ReviewState()
    assert len(store.read_runlog()) == 2
