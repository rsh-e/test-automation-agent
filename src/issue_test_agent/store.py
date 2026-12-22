"""File-backed store: one JSON record per issue in `test-specs/`.

JSON (not the .xlsx) is the source of truth: it diffs cleanly in pull requests,
merges without conflicts when several teams work in parallel, and the workbook
can always be rebuilt from it.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .models import GeneratedSpec, IssueRef, ReviewState, TestCase, TestSpecRecord


def issue_fingerprint(issue: IssueRef) -> str:
    """Hash of the inputs that affect generation; edits to anything else don't trigger a rerun."""
    payload = json.dumps(
        {"title": issue.title.strip(), "body": issue.body.strip(), "labels": sorted(issue.labels)},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _test_fingerprint(tc: TestCase) -> str:
    payload = json.dumps([tc.title, tc.steps, tc.expected_result, tc.test_data])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class SpecStore:
    def __init__(self, directory: Path):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        # One run-log file per issue so parallel PRs for different issues never conflict.
        self.runlog_dir = self.directory / "runlog"

    def path_for(self, number: int) -> Path:
        return self.directory / f"issue-{number:04d}.json"

    def get(self, number: int) -> TestSpecRecord | None:
        path = self.path_for(number)
        if not path.exists():
            return None
        return TestSpecRecord.model_validate_json(path.read_text(encoding="utf-8"))

    def all(self) -> list[TestSpecRecord]:
        records = [
            TestSpecRecord.model_validate_json(p.read_text(encoding="utf-8"))
            for p in sorted(self.directory.glob("issue-*.json"))
        ]
        return sorted(records, key=lambda r: r.issue.number)

    def needs_generation(self, issue: IssueRef) -> bool:
        existing = self.get(issue.number)
        return existing is None or existing.issue_fingerprint != issue_fingerprint(issue)

    def save(
        self,
        issue: IssueRef,
        spec: GeneratedSpec,
        generator: str,
        warnings: list[str],
        now: datetime | None = None,
    ) -> TestSpecRecord:
        previous = self.get(issue.number)
        review: dict[str, ReviewState] = {tc.ref: ReviewState() for tc in spec.test_cases}

        if previous:
            # Carry human review/execution state forward only for tests whose content is unchanged;
            # anything regenerated differently has to be reviewed again.
            old_tests = {tc.ref: tc for tc in previous.spec.test_cases}
            for tc in spec.test_cases:
                old = old_tests.get(tc.ref)
                if old and _test_fingerprint(old) == _test_fingerprint(tc) and tc.ref in previous.review:
                    review[tc.ref] = previous.review[tc.ref]

        timestamp = (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()
        record = TestSpecRecord(
            issue=issue,
            spec=spec,
            revision=(previous.revision + 1) if previous else 1,
            generated_at=timestamp,
            generator=generator,
            issue_fingerprint=issue_fingerprint(issue),
            quality_warnings=warnings,
            review=review,
        )
        self.path_for(issue.number).write_text(
            record.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        self._log(record)
        return record

    def _log(self, record: TestSpecRecord) -> None:
        entry = {
            "timestamp": record.generated_at,
            "issue": record.issue.number,
            "revision": record.revision,
            "generator": record.generator,
            "acceptance_criteria": len(record.spec.acceptance_criteria),
            "test_cases": len(record.spec.test_cases),
            "warnings": len(record.quality_warnings),
        }
        self.runlog_dir.mkdir(exist_ok=True)
        with (self.runlog_dir / f"issue-{record.issue.number:04d}.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

    def read_runlog(self) -> list[dict]:
        entries: list[dict] = []
        for path in sorted(self.runlog_dir.glob("issue-*.jsonl")):
            entries += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
        return entries
