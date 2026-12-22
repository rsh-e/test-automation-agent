"""Create the agent's labels and the 12 ScholarFlow seed issues in a GitHub repo.

Usage:  python scripts/seed_github_issues.py owner/repo [--dry-run]
Requires the GitHub CLI (`gh auth login`). Creating issues triggers the agent workflow
once it is installed in that repo, which calls the Claude API for each issue.
"""

import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT_LABELS = {
    "skip-test-gen": ("cccccc", "Issue Test Agent: do not generate tests for this issue"),
    "test-spec": ("0e8a16", "Pull request containing generated test specifications"),
}


def gh(*args: str, dry: bool) -> None:
    print("$ gh", " ".join(args))
    if not dry:
        subprocess.run(["gh", *args], check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("repo")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    issues = json.loads((ROOT / "seed" / "issues.json").read_text(encoding="utf-8"))
    labels = {name: ("1d76db", "") for issue in issues for name in issue["labels"]} | AGENT_LABELS
    for name, (color, desc) in labels.items():
        gh("label", "create", name, "--repo", args.repo, "--color", color, "--description", desc, "--force",
           dry=args.dry_run)
    for issue in issues:
        cmd = ["issue", "create", "--repo", args.repo, "--title", issue["title"], "--body", issue["body"]]
        for label in issue["labels"]:
            cmd += ["--label", label]
        gh(*cmd, dry=args.dry_run)


if __name__ == "__main__":
    main()
