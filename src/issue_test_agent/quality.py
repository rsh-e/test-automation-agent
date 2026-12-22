"""Deterministic quality gates applied to every generated spec.

Blocking problems trigger one corrective round-trip to the model; anything still
failing afterwards is stored as a warning on the record and surfaced in the workbook.
"""

from __future__ import annotations

import re

from .config import ProjectContext
from .models import GeneratedSpec

_PYTEST_NAME = re.compile(r"^test_[a-z0-9_]+$")


def check_spec(spec: GeneratedSpec, ctx: ProjectContext) -> list[str]:
    problems: list[str] = []

    if spec.service not in ctx.services:
        problems.append(
            f"service '{spec.service}' is not in the service catalog ({', '.join(ctx.services)})."
        )
    if not spec.acceptance_criteria:
        problems.append("no acceptance criteria were produced.")
    if not spec.test_cases:
        problems.append("no test cases were produced.")

    ac_refs = [ac.ref for ac in spec.acceptance_criteria]
    tc_refs = [tc.ref for tc in spec.test_cases]
    for label, refs in (("acceptance criterion", ac_refs), ("test case", tc_refs)):
        dupes = sorted({r for r in refs if refs.count(r) > 1})
        if dupes:
            problems.append(f"duplicate {label} refs: {', '.join(dupes)}.")

    known_acs = set(ac_refs)
    covered: set[str] = set()
    for tc in spec.test_cases:
        if not tc.acceptance_criteria:
            problems.append(f"{tc.ref} is not linked to any acceptance criterion.")
        unknown = [a for a in tc.acceptance_criteria if a not in known_acs]
        if unknown:
            problems.append(f"{tc.ref} references unknown acceptance criteria: {', '.join(unknown)}.")
        covered.update(a for a in tc.acceptance_criteria if a in known_acs)
        if not tc.steps:
            problems.append(f"{tc.ref} has no steps.")
        if not _PYTEST_NAME.match(tc.pytest_name):
            problems.append(f"{tc.ref} pytest_name '{tc.pytest_name}' is not snake_case starting with test_.")

    uncovered = [a for a in ac_refs if a not in covered]
    if uncovered:
        problems.append(f"acceptance criteria without any test case: {', '.join(uncovered)}.")

    names = [tc.pytest_name for tc in spec.test_cases]
    dup_names = sorted({n for n in names if names.count(n) > 1})
    if dup_names:
        problems.append(f"duplicate pytest names: {', '.join(dup_names)}.")

    if spec.test_cases and not any(tc.category in ("Negative", "Edge Case") for tc in spec.test_cases):
        problems.append("no Negative or Edge Case test cases; add failure-path coverage.")

    if spec.risk == "High" and not any(tc.priority in ("P0", "P1") for tc in spec.test_cases):
        problems.append("risk is High but no test case is P0 or P1.")

    return problems
