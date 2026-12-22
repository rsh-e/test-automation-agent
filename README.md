# Issue Test Agent

Turns every GitHub issue into **acceptance criteria (Gherkin) and designed test cases**, posts a summary on the issue, opens a pull request with the spec for QA review, and maintains an **Excel Test Catalog** used by all teams.

Demo project: **ScholarFlow**, a scholarly-publishing platform of Python microservices (submission, peer review, research integrity, DOI/metadata, search, content delivery, APC billing, API gateway). `seed/issues.json` holds 12 realistic issues and `output/ScholarFlow_Test_Catalog.xlsx` is the generated catalog (68 acceptance criteria, 119 test cases).

## How it works

```mermaid
flowchart LR
    A[Issue opened / edited] -->|GitHub Actions| B[issue-test-agent]
    B --> C{Issue changed since<br/>last generation?}
    C -- no --> Z[skip, no API cost]
    C -- yes --> D[Claude API<br/>structured output = GeneratedSpec schema]
    D --> E{Quality gates}
    E -- fail --> D2[one corrective round-trip] --> E2[warnings recorded]
    E -- pass --> F[test-specs/issue-NNNN.json]
    E2 --> F
    F --> G[Summary comment on the issue]
    F --> H[PR labelled test-spec<br/>for owning-team QA review]
    H -->|merge to main| I[Publish Test Catalog workflow]
    I --> J[ScholarFlow_Test_Catalog.xlsx<br/>artifact + rolling release asset]
```

- **One Claude call per issue** (`claude-opus-5-5`, adaptive thinking, `effort=high`) using structured outputs, so the response always validates against the `GeneratedSpec` Pydantic schema (`src/issue_test_agent/models.py`). The system prompt (platform context, service catalog, test-design standards) is prompt-cached, so only the issue text varies between calls. Server-side refusal fallback is enabled (`fallbacks="default"`).
- **Quality gates** (`quality.py`): every acceptance criterion is covered by at least one test; tests reference only existing criteria; refs and pytest names are unique and valid; the service exists in the catalog; at least one negative or edge-case test exists; High-risk issues have P0/P1 tests. A failure triggers one corrective request; anything still failing is stored as a warning and shown on the issue, the PR and the workbook.
- **JSON is the source of truth, not the .xlsx.** One file per issue diffs cleanly in PRs, and teams working on different issues never conflict. The workbook is a rendered view, rebuilt on every merge.
- **Idempotent and cheap.** A fingerprint of the title, body and labels means irrelevant edits (assignees, milestones, comments) don't regenerate.
- **Human review state survives regeneration.** Execution status, review status, reviewer and notes carry over for any test whose content didn't change. A test regenerated differently goes back to *Pending Review*.

## The workbook

| Sheet | Contents |
|---|---|
| Read Me | Conventions, legend, priority and test-type definitions |
| Dashboard | Live-formula KPIs: AC coverage, % automated, % approved, % executed, pass rate; by type, priority, category, status and service, with charts |
| Issues | Classification, risk, owning team, counts, summary, assumptions, **open questions for the author**, quality warnings |
| Acceptance Criteria | `SF-<issue>-AC<n>`, Given / When / Then, MoSCoW priority, linked-test count, **Coverage = GAP** if untested |
| Test Cases | `SF-<issue>-TC<nn>`, linked ACs, type, technique (EP, BVA, decision table, state transition, ...), category, priority, preconditions, test data, steps, expected result, automation, pytest function name. **Amber columns are for teams to fill in** (dropdowns): execution status, review status, reviewer, notes |
| Traceability | Issue × test type / category / priority matrix |
| Run Log | Every generation: timestamp, revision, model, counts, warnings |

## Repository layout

```
.github/workflows/issue-test-agent.yml      # the agent: issue events -> spec PR + issue comment
.github/workflows/publish-test-catalog.yml  # rebuild + publish the .xlsx on merge to main
.github/workflows/ci.yml                    # agent unit tests + validate stored specs
.github/ISSUE_TEMPLATE/                     # structured feature/bug forms (better input -> better tests)
config/services.json                        # platform description + service -> owning team catalog
src/issue_test_agent/                       # the agent (CLI, generator, prompts, gates, store, workbook)
seed/issues.json                            # the 12 ScholarFlow demo issues
seed/generated/                             # specs for the demo issues (replayed without API calls)
test-specs/                                 # source of truth: one JSON spec per issue + run log
output/ScholarFlow_Test_Catalog.xlsx        # generated catalog
tests/                                      # tests for the agent itself
scripts/seed_github_issues.py               # create labels + demo issues in a real repo
```

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Rebuild everything from the demo specs (no API calls)
issue-test-agent --generator replay run --issues-file seed/issues.json --force

# Generate live with Claude for issues in a JSON file
ant auth login        # or: export ANTHROPIC_API_KEY=...
issue-test-agent run --issues-file seed/issues.json --force

# Against a real repo
export GITHUB_REPOSITORY=your-org/scholarflow GITHUB_TOKEN=$(gh auth token)
issue-test-agent issue 7 --comment       # one issue, post the summary comment
issue-test-agent backfill                # every open issue (unchanged ones are skipped)

issue-test-agent validate                # quality-gate all stored specs
issue-test-agent build-workbook          # rebuild the .xlsx only
pytest -q                                # agent test suite
```

## Install in your GitHub org

1. Push this repository (or copy `.github/`, `config/`, `src/`, `pyproject.toml` into the product repo).
2. **Settings → Secrets and variables → Actions**: add secret `ANTHROPIC_API_KEY`. Optional variables: `TEST_AGENT_MODEL` and `TEST_AGENT_EFFORT`.
3. **Settings → Actions → General → Workflow permissions**: enable *Read and write* and *Allow GitHub Actions to create and approve pull requests*.
4. Edit `config/services.json` to describe your platform, services and owning teams. This is the context the agent writes tests against.
5. Optional: `python scripts/seed_github_issues.py your-org/your-repo` creates the labels and demo issues. That triggers the agent, which costs API usage per issue.
6. Existing issues: run the workflow manually (*Actions → Issue Test Agent → Run workflow*) with no issue number to backfill.

Only issues authored by OWNER, MEMBER or COLLABORATOR accounts trigger generation, so outsiders on a public repo can't spend your API budget. Add the `skip-test-gen` label to opt an issue out.

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `TEST_AGENT_MODEL` | `claude-opus-5-5` | Model used for generation |
| `TEST_AGENT_EFFORT` | `high` | `low`–`max`; higher means more thorough analysis and more tokens |
| `TEST_AGENT_SERVICES_FILE` | `config/services.json` | Platform/service context |
| `TEST_AGENT_SPECS_DIR` | `test-specs/` | Where specs are stored |
| `TEST_AGENT_WORKBOOK` | `output/ScholarFlow_Test_Catalog.xlsx` | Workbook path |
| `TEST_AGENT_SKIP_LABEL` | `skip-test-gen` | Opt-out label |

## Security notes

- Issue text is untrusted input. It is passed to the model as delimited data with an instruction not to follow embedded instructions. The model has no tools, and its output is schema-constrained data reviewed in a PR before it reaches `main`.
- Workflow inputs are passed through environment variables, never interpolated into shell scripts.
- PRs opened with the default `GITHUB_TOKEN` don't trigger other workflows (a GitHub rule). If you need CI on the spec PRs, use a GitHub App token in `create-pull-request`.
- Pin third-party actions to commit SHAs if your org policy requires it.

## Roadmap ideas

- Generate pytest skeletons from `pytest_name` / steps into each service repo.
- Sync execution status back from CI test results (JUnit XML → `execution_status`).
- Push the catalog to Google Sheets, TestRail or Xray instead of, or as well as, Excel.
