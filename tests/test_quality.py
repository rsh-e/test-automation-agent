from issue_test_agent.models import GeneratedSpec
from issue_test_agent.quality import check_spec


def _check(raw, ctx):
    return check_spec(GeneratedSpec.model_validate(raw), ctx)


def test_seed_spec_passes_all_gates(spec, ctx):
    assert check_spec(spec, ctx) == []


def test_unknown_service_is_flagged(raw_spec, ctx):
    raw_spec["service"] = "orcid-service"
    assert any("not in the service catalog" in p for p in _check(raw_spec, ctx))


def test_uncovered_acceptance_criterion_is_flagged(raw_spec, ctx):
    raw_spec["acceptance_criteria"].append(
        {"ref": "AC9", "title": "x", "given": "g", "when": "w", "then": "t", "priority": "Could"}
    )
    assert any("without any test case: AC9" in p for p in _check(raw_spec, ctx))


def test_reference_to_unknown_acceptance_criterion_is_flagged(raw_spec, ctx):
    raw_spec["test_cases"][0]["acceptance_criteria"] = ["AC42"]
    problems = _check(raw_spec, ctx)
    assert any("unknown acceptance criteria: AC42" in p for p in problems)


def test_invalid_and_duplicate_pytest_names_are_flagged(raw_spec, ctx):
    raw_spec["test_cases"][0]["pytest_name"] = "TestOrcidChecksum"
    raw_spec["test_cases"][2]["pytest_name"] = raw_spec["test_cases"][1]["pytest_name"]
    problems = _check(raw_spec, ctx)
    assert any("is not snake_case" in p for p in problems)
    assert any("duplicate pytest names" in p for p in problems)


def test_duplicate_refs_are_flagged(raw_spec, ctx):
    raw_spec["test_cases"][1]["ref"] = raw_spec["test_cases"][0]["ref"]
    assert any("duplicate test case refs" in p for p in _check(raw_spec, ctx))


def test_spec_without_failure_path_tests_is_flagged(raw_spec, ctx):
    for tc in raw_spec["test_cases"]:
        tc["category"] = "Positive"
    assert any("no Negative or Edge Case" in p for p in _check(raw_spec, ctx))


def test_high_risk_without_p0_or_p1_is_flagged(raw_spec, ctx):
    raw_spec["risk"] = "High"
    for tc in raw_spec["test_cases"]:
        tc["priority"] = "P2"
    assert any("risk is High" in p for p in _check(raw_spec, ctx))


def test_empty_spec_is_flagged(raw_spec, ctx):
    raw_spec["acceptance_criteria"] = []
    raw_spec["test_cases"] = []
    problems = _check(raw_spec, ctx)
    assert "no acceptance criteria were produced." in problems
    assert "no test cases were produced." in problems
