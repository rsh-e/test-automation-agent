"""Data contracts for the issue -> test-spec pipeline.

`GeneratedSpec` is the exact schema Claude must return (enforced by structured
outputs). `TestSpecRecord` is what we persist per issue under `test-specs/`;
it wraps the generated spec with provenance and the human-owned review state.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# --- Controlled vocabularies (shared by the prompt, the schema and the workbook dropdowns) ---

TestType = Literal[
    "Unit", "Integration", "Contract", "API", "End-to-End", "Performance", "Security"
]
Technique = Literal[
    "Equivalence Partitioning",
    "Boundary Value Analysis",
    "Decision Table",
    "State Transition",
    "Error Guessing",
    "Happy Path",
    "Regression",
]
Category = Literal["Positive", "Negative", "Edge Case"]
Priority = Literal["P0", "P1", "P2", "P3"]
MoSCoW = Literal["Must", "Should", "Could"]
Automation = Literal[
    "Automate - pytest",
    "Automate - contract (Pact)",
    "Automate - load (Locust)",
    "Manual",
]
IssueKind = Literal["Feature", "Bug", "Non-Functional", "Security/Compliance", "Tech Debt"]
Risk = Literal["High", "Medium", "Low"]

ExecutionStatus = Literal["Not Run", "Pass", "Fail", "Blocked", "Skipped"]
ReviewStatus = Literal["Pending Review", "Approved", "Changes Requested"]

TEST_TYPES: tuple[str, ...] = TestType.__args__  # type: ignore[attr-defined]
PRIORITIES: tuple[str, ...] = Priority.__args__  # type: ignore[attr-defined]
CATEGORIES: tuple[str, ...] = Category.__args__  # type: ignore[attr-defined]
EXECUTION_STATUSES: tuple[str, ...] = ExecutionStatus.__args__  # type: ignore[attr-defined]
REVIEW_STATUSES: tuple[str, ...] = ReviewStatus.__args__  # type: ignore[attr-defined]


# --- Model output -----------------------------------------------------------------------------


class AcceptanceCriterion(BaseModel):
    ref: str = Field(description='Local id: "AC1", "AC2", ... in order.')
    title: str = Field(description="Short name of the behaviour, max ~10 words.")
    given: str = Field(description="Gherkin Given: the precondition / context.")
    when: str = Field(description="Gherkin When: the single triggering action.")
    then: str = Field(description="Gherkin Then: the observable, measurable outcome.")
    priority: MoSCoW


class TestCase(BaseModel):
    ref: str = Field(description='Local id: "TC01", "TC02", ... in order.')
    title: str = Field(description="Imperative, specific: what is verified and under which condition.")
    acceptance_criteria: list[str] = Field(description='AC refs this test verifies, e.g. ["AC1"].')
    test_type: TestType
    technique: Technique
    category: Category
    priority: Priority
    preconditions: str
    test_data: str = Field(description="Concrete inputs/fixtures, including boundary values.")
    steps: list[str] = Field(description="Ordered, atomic steps; no numbering prefixes.")
    expected_result: str = Field(description="Deterministic, assertable outcome(s).")
    automation: Automation
    pytest_name: str = Field(description="snake_case test function name starting with test_.")


class GeneratedSpec(BaseModel):
    summary: str = Field(description="One-paragraph restatement of the requirement under test.")
    service: str = Field(description="Primary owning microservice; must be one from the service catalog.")
    issue_kind: IssueKind
    risk: Risk
    risk_rationale: str
    assumptions: list[str]
    open_questions: list[str] = Field(description="Ambiguities the issue author should resolve.")
    out_of_scope: list[str]
    acceptance_criteria: list[AcceptanceCriterion]
    test_cases: list[TestCase]


# --- Persistence -------------------------------------------------------------------------------


class IssueRef(BaseModel):
    number: int
    title: str
    body: str = ""
    url: str = ""
    labels: list[str] = []
    state: str = "open"
    author: str = ""
    updated_at: str = ""


class ReviewState(BaseModel):
    """Fields owned by humans. Preserved across regenerations when a test is unchanged."""

    execution_status: ExecutionStatus = "Not Run"
    review_status: ReviewStatus = "Pending Review"
    reviewer: str = ""
    notes: str = ""


class TestSpecRecord(BaseModel):
    schema_version: str = "1.0"
    issue: IssueRef
    spec: GeneratedSpec
    revision: int = 1
    generated_at: str
    generator: str
    issue_fingerprint: str
    quality_warnings: list[str] = []
    review: dict[str, ReviewState] = {}
