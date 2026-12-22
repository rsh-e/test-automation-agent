"""Command-line entry point.

  issue-test-agent from-event --event-path $GITHUB_EVENT_PATH [--comment]   # GitHub Actions trigger
  issue-test-agent issue 42 [--force] [--comment]                           # one issue from the GitHub API
  issue-test-agent backfill [--state open] [--labels ...]                   # every issue in the repo
  issue-test-agent run --issues-file seed/issues.json [--generator replay]  # offline / local file
  issue-test-agent build-workbook                                           # rebuild the .xlsx only
  issue-test-agent validate                                                 # quality-gate every stored spec (CI)
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from .config import ProjectContext, Settings
from .generator import ClaudeGenerator, GenerationError, Generator, ReplayGenerator
from .github_client import GitHubClient, parse_event, render_summary_comment
from .models import IssueRef
from .quality import check_spec
from .store import SpecStore
from .workbook import build_workbook

log = logging.getLogger("issue_test_agent")


def _make_generator(args, settings: Settings) -> Generator:
    if args.generator == "replay":
        return ReplayGenerator(Path(args.replay_dir), label=args.replay_label)
    return ClaudeGenerator(model=settings.model, effort=settings.effort)


def process_issues(
    issues: list[IssueRef],
    generator: Generator,
    store: SpecStore,
    ctx: ProjectContext,
    force: bool = False,
    github: GitHubClient | None = None,
) -> tuple[list[int], list[int], list[int]]:
    generated, skipped, failed = [], [], []
    for issue in issues:
        if not force and not store.needs_generation(issue):
            log.info("#%s unchanged since last generation, skipping", issue.number)
            skipped.append(issue.number)
            continue
        log.info("#%s generating test spec: %s", issue.number, issue.title)
        try:
            result = generator.generate(issue, ctx)
        except GenerationError as exc:
            log.error("#%s generation failed: %s", issue.number, exc)
            failed.append(issue.number)
            continue
        record = store.save(issue, result.spec, result.generator, result.warnings)
        log.info(
            "#%s saved revision %s: %s ACs, %s tests, %s warnings",
            issue.number, record.revision, len(result.spec.acceptance_criteria),
            len(result.spec.test_cases), len(result.warnings),
        )
        generated.append(issue.number)
        if github:
            body = render_summary_comment(record, ctx.id_prefix, ctx.team_for(record.spec.service))
            github.upsert_summary_comment(issue.number, body)
    return generated, skipped, failed


def _write_outputs(generated: list[int], skipped: list[int], failed: list[int]) -> None:
    """Expose results to later workflow steps."""
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"generated={','.join(map(str, generated))}\n")
            fh.write(f"changed={'true' if generated else 'false'}\n")
            fh.write(f"failed={','.join(map(str, failed))}\n")
    print(json.dumps({"generated": generated, "skipped": skipped, "failed": failed}))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="issue-test-agent", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--generator", choices=["claude", "replay"], default="claude")
    parser.add_argument("--replay-dir", default="seed/generated")
    parser.add_argument("--replay-label", default="replay")
    parser.add_argument("--no-workbook", action="store_true", help="skip rebuilding the .xlsx")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("from-event")
    p.add_argument("--event-path", default=os.environ.get("GITHUB_EVENT_PATH"))
    p.add_argument("--comment", action="store_true", help="post/update a summary comment on the issue")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("issue")
    p.add_argument("number", type=int)
    p.add_argument("--comment", action="store_true")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("backfill")
    p.add_argument("--state", default="open", choices=["open", "closed", "all"])
    p.add_argument("--labels", default=None)
    p.add_argument("--comment", action="store_true")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("run")
    p.add_argument("--issues-file", required=True, help="JSON list of issues (GitHub REST shape or IssueRef)")
    p.add_argument("--force", action="store_true")

    sub.add_parser("build-workbook")
    sub.add_parser("validate", help="run the quality gates over every stored spec; non-zero exit on problems")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    ctx = ProjectContext.load(settings.services_file)
    store = SpecStore(settings.specs_dir)
    generated: list[int] = []
    skipped: list[int] = []
    failed: list[int] = []

    if args.command == "validate":
        failures = 0
        for record in store.all():  # parsing also enforces the schema
            for problem in check_spec(record.spec, ctx):
                failures += 1
                print(f"issue #{record.issue.number}: {problem}")
        print(f"{len(store.all())} specs checked, {failures} problem(s)")
        return 1 if failures else 0

    if args.command != "build-workbook":
        generator = _make_generator(args, settings)
        github = None
        if args.command in ("from-event", "issue", "backfill"):
            if args.command != "from-event" or args.comment:
                github = GitHubClient(settings.github_repo, settings.github_token, settings.github_api)

        if args.command == "from-event":
            if not args.event_path:
                parser.error("--event-path or GITHUB_EVENT_PATH is required")
            issue, reason = parse_event(Path(args.event_path), settings.skip_label)
            if issue is None:
                log.info("Ignoring event: %s", reason)
                _write_outputs([], [], [])
                return 0
            issues = [issue]
        elif args.command == "issue":
            issues = [github.get_issue(args.number)]
        elif args.command == "backfill":
            issues = [i for i in github.list_issues(args.state, args.labels) if settings.skip_label not in i.labels]
        else:
            raw = json.loads(Path(args.issues_file).read_text(encoding="utf-8"))
            issues = [IssueRef.model_validate(i) for i in raw]

        commenter = github if getattr(args, "comment", False) else None
        generated, skipped, failed = process_issues(issues, generator, store, ctx, args.force, commenter)

    if not args.no_workbook:
        path = build_workbook(store.all(), ctx, settings.workbook_path, store.read_runlog())
        log.info("Workbook written to %s", path)

    _write_outputs(generated, skipped, failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
