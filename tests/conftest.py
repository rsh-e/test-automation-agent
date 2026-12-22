import copy
import json
from pathlib import Path

import pytest

from issue_test_agent.config import ProjectContext
from issue_test_agent.models import GeneratedSpec, IssueRef

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def ctx() -> ProjectContext:
    return ProjectContext.load(ROOT / "config" / "services.json")


@pytest.fixture
def seed_issues() -> list[IssueRef]:
    raw = json.loads((ROOT / "seed" / "issues.json").read_text(encoding="utf-8"))
    return [IssueRef.model_validate(i) for i in raw]


@pytest.fixture
def raw_spec() -> dict:
    """A known-good spec (issue #2) as a mutable dict."""
    return copy.deepcopy(json.loads((ROOT / "seed" / "generated" / "issue-2.json").read_text(encoding="utf-8")))


@pytest.fixture
def spec(raw_spec) -> GeneratedSpec:
    return GeneratedSpec.model_validate(raw_spec)
