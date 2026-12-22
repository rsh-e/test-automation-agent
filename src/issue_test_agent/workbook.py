"""Render the Test Catalog workbook from the stored spec records.

Sheets: Read Me, Dashboard, Issues, Acceptance Criteria, Test Cases, Traceability, Run Log.
All counts and percentages are live Excel formulas over the detail sheets, so they stay
correct when teams update execution/review columns by hand.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from .config import ProjectContext
from .models import (
    CATEGORIES,
    EXECUTION_STATUSES,
    PRIORITIES,
    REVIEW_STATUSES,
    TEST_TYPES,
    TestSpecRecord,
)

FONT = "Arial"
NAVY = "1F3864"
AMBER = "BF8F00"
EDITABLE_FILL = PatternFill("solid", fgColor="FFF2CC")
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
EDIT_HEADER_FILL = PatternFill("solid", fgColor=AMBER)
SECTION_FILL = PatternFill("solid", fgColor="D9E1F2")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP_TOP = Alignment(wrap_text=True, vertical="top")
RED_FILL = PatternFill("solid", fgColor="F8CBAD")
ORANGE_FILL = PatternFill("solid", fgColor="FCE4D6")
GREEN_FILL = PatternFill("solid", fgColor="C6EFCE")
GREY_FILL = PatternFill("solid", fgColor="EDEDED")

TC = "'Test Cases'"
AC = "'Acceptance Criteria'"

# (header, width, human-editable)
TEST_CASE_COLUMNS = [
    ("TC ID", 15, False), ("Issue #", 8, False), ("Issue Title", 32, False), ("Service", 22, False),
    ("Owning Team", 24, False), ("Linked ACs", 16, False), ("Test Title", 45, False),
    ("Test Type", 13, False), ("Technique", 20, False), ("Category", 11, False), ("Priority", 9, False),
    ("Preconditions", 38, False), ("Test Data", 40, False), ("Test Steps", 55, False),
    ("Expected Result", 50, False), ("Automation", 20, False), ("Pytest Function", 42, False),
    ("Execution Status", 15, True), ("Review Status", 17, True), ("Reviewer", 16, True),
    ("Notes", 30, True), ("Spec Revision", 10, False), ("Generated At (UTC)", 20, False),
]
AC_COLUMNS = [
    ("AC ID", 14, False), ("Issue #", 8, False), ("Service", 22, False), ("Title", 34, False),
    ("Given", 45, False), ("When", 40, False), ("Then", 55, False), ("Priority (MoSCoW)", 12, False),
    ("Linked Test Cases", 11, False), ("Coverage", 11, False),
]
ISSUE_COLUMNS = [
    ("Issue #", 8), ("Title", 45), ("Service", 22), ("Owning Team", 26), ("Kind", 16), ("Risk", 9),
    ("Labels", 22), ("State", 8), ("GitHub Link", 14), ("Spec Revision", 9), ("Generated At (UTC)", 20),
    ("Generator", 18), ("# ACs", 7), ("# Test Cases", 9), ("# P0 Tests", 8), ("% Approved", 10),
    ("Uncovered ACs", 10), ("Summary", 60), ("Assumptions", 50), ("Open Questions", 50),
    ("Out of Scope", 40), ("Quality Warnings", 30),
]


def _font(**kw) -> Font:
    return Font(name=FONT, **kw)


def _header(ws: Worksheet, headers: list[tuple], row: int = 1) -> None:
    for col, spec in enumerate(headers, start=1):
        name, width = spec[0], spec[1]
        editable = len(spec) > 2 and spec[2]
        cell = ws.cell(row=row, column=col, value=name)
        cell.font = _font(bold=True, color="FFFFFF")
        cell.fill = EDIT_HEADER_FILL if editable else HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        cell.border = BORDER
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[row].height = 32


def _body(ws: Worksheet, start_row: int, ncols: int) -> None:
    for row in ws.iter_rows(min_row=start_row, max_row=ws.max_row, max_col=ncols):
        for cell in row:
            if cell.font.name != FONT:
                cell.font = _font(color=cell.font.color, bold=cell.font.bold, underline=cell.font.underline)
            cell.alignment = WRAP_TOP
            cell.border = BORDER


def _list_validation(ws: Worksheet, values: tuple[str, ...], ref: str) -> None:
    dv = DataValidation(type="list", formula1='"' + ",".join(values) + '"', allow_blank=True)
    dv.error = "Choose a value from the list."
    dv.errorTitle = "Invalid value"
    ws.add_data_validation(dv)
    dv.add(ref)


def _numbered(items: list[str]) -> str:
    return "\n".join(f"{i}. {s}" for i, s in enumerate(items, start=1))


def _bullets(items: list[str]) -> str:
    return "\n".join(f"• {s}" for s in items)


# --- Sheets ----------------------------------------------------------------------------------


def _test_cases_sheet(wb: Workbook, records: list[TestSpecRecord], ctx: ProjectContext) -> int:
    ws = wb.create_sheet("Test Cases")
    _header(ws, TEST_CASE_COLUMNS)
    p = ctx.id_prefix
    r = 2
    for rec in records:
        n = rec.issue.number
        team = ctx.team_for(rec.spec.service)
        for tc in rec.spec.test_cases:
            review = rec.review.get(tc.ref)
            linked = "".join(f"{p}-{n}-{a}; " for a in tc.acceptance_criteria).strip()
            values = [
                f"{p}-{n}-{tc.ref}", n, rec.issue.title, rec.spec.service, team, linked, tc.title,
                tc.test_type, tc.technique, tc.category, tc.priority, tc.preconditions, tc.test_data,
                _numbered(tc.steps), tc.expected_result, tc.automation, tc.pytest_name,
                review.execution_status if review else "Not Run",
                review.review_status if review else "Pending Review",
                review.reviewer if review else "", review.notes if review else "",
                rec.revision, rec.generated_at.replace("T", " ").replace("+00:00", ""),
            ]
            for c, v in enumerate(values, start=1):
                ws.cell(row=r, column=c, value=v)
            r += 1
    last = max(r - 1, 2)
    _body(ws, 2, len(TEST_CASE_COLUMNS))
    for row in range(2, last + 1):
        for col in range(18, 22):
            ws.cell(row=row, column=col).fill = EDITABLE_FILL
    _list_validation(ws, EXECUTION_STATUSES, f"R2:R{last + 500}")
    _list_validation(ws, REVIEW_STATUSES, f"S2:S{last + 500}")

    rng = f"K2:K{last}"
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"P0"'], fill=RED_FILL))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"P1"'], fill=ORANGE_FILL))
    rng = f"R2:R{last}"
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Pass"'], fill=GREEN_FILL))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Fail"'], fill=RED_FILL))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Blocked"'], fill=ORANGE_FILL))
    rng = f"S2:S{last}"
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Approved"'], fill=GREEN_FILL))
    ws.conditional_formatting.add(
        rng, CellIsRule(operator="equal", formula=['"Changes Requested"'], fill=RED_FILL)
    )

    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(TEST_CASE_COLUMNS))}{last}"
    return last


def _acceptance_sheet(wb: Workbook, records: list[TestSpecRecord], ctx: ProjectContext) -> int:
    ws = wb.create_sheet("Acceptance Criteria")
    _header(ws, AC_COLUMNS)
    p = ctx.id_prefix
    r = 2
    for rec in records:
        n = rec.issue.number
        for ac in rec.spec.acceptance_criteria:
            values = [f"{p}-{n}-{ac.ref}", n, rec.spec.service, ac.title, ac.given, ac.when, ac.then, ac.priority]
            for c, v in enumerate(values, start=1):
                ws.cell(row=r, column=c, value=v)
            # Linked ACs on Test Cases are stored as "SF-1-AC1; SF-1-AC2;" so the trailing ";"
            # stops SF-1-AC1 from also matching SF-1-AC10.
            ws.cell(row=r, column=9, value=f'=COUNTIF({TC}!$F:$F,"*"&A{r}&";*")')
            ws.cell(row=r, column=10, value=f'=IF(I{r}>0,"Covered","GAP")')
            r += 1
    last = max(r - 1, 2)
    _body(ws, 2, len(AC_COLUMNS))
    for row in range(2, last + 1):
        ws.cell(row=row, column=9).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=row, column=10).alignment = Alignment(horizontal="center", vertical="top")
    ws.conditional_formatting.add(
        f"J2:J{last}", CellIsRule(operator="equal", formula=['"GAP"'], fill=RED_FILL)
    )
    ws.conditional_formatting.add(
        f"J2:J{last}", CellIsRule(operator="equal", formula=['"Covered"'], fill=GREEN_FILL)
    )
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:J{last}"
    return last


def _issues_sheet(wb: Workbook, records: list[TestSpecRecord], ctx: ProjectContext) -> int:
    ws = wb.create_sheet("Issues")
    _header(ws, ISSUE_COLUMNS)
    r = 2
    for rec in records:
        s = rec.spec
        values = [
            rec.issue.number, rec.issue.title, s.service, ctx.team_for(s.service), s.issue_kind, s.risk,
            ", ".join(rec.issue.labels), rec.issue.state, None, rec.revision,
            rec.generated_at.replace("T", " ").replace("+00:00", ""), rec.generator,
            f"=COUNTIF({AC}!$B:$B,A{r})",
            f"=COUNTIF({TC}!$B:$B,A{r})",
            f'=COUNTIFS({TC}!$B:$B,A{r},{TC}!$K:$K,"P0")',
            f'=IF(N{r}=0,0,COUNTIFS({TC}!$B:$B,A{r},{TC}!$S:$S,"Approved")/N{r})',
            f'=COUNTIFS({AC}!$B:$B,A{r},{AC}!$J:$J,"GAP")',
            s.summary, _bullets(s.assumptions), _bullets(s.open_questions), _bullets(s.out_of_scope),
            _bullets(rec.quality_warnings) or "None",
        ]
        for c, v in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=v)
        if rec.issue.url:
            link = ws.cell(row=r, column=9, value=f"#{rec.issue.number}")
            link.hyperlink = rec.issue.url
            link.font = _font(color="0563C1", underline="single")
        ws.cell(row=r, column=16).number_format = "0%"
        r += 1
    last = max(r - 1, 2)
    _body(ws, 2, len(ISSUE_COLUMNS))
    ws.conditional_formatting.add(
        f"F2:F{last}", CellIsRule(operator="equal", formula=['"High"'], fill=RED_FILL)
    )
    ws.conditional_formatting.add(
        f"Q2:Q{last}", CellIsRule(operator="greaterThan", formula=["0"], fill=RED_FILL)
    )
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(ISSUE_COLUMNS))}{last}"
    return last


def _traceability_sheet(wb: Workbook, records: list[TestSpecRecord]) -> None:
    ws = wb.create_sheet("Traceability")
    headers = [("Issue #", 8), ("Title", 45)] + [(t, 12) for t in TEST_TYPES] + [("Total", 9)] + [
        (c, 11) for c in CATEGORIES
    ] + [(p_, 7) for p_ in PRIORITIES]
    _header(ws, headers)
    type_cols = range(3, 3 + len(TEST_TYPES))
    total_col = 3 + len(TEST_TYPES)
    for i, rec in enumerate(records):
        r = i + 2
        ws.cell(row=r, column=1, value=rec.issue.number)
        ws.cell(row=r, column=2, value=rec.issue.title)
        for c in type_cols:
            L = get_column_letter(c)
            ws.cell(row=r, column=c, value=f"=COUNTIFS({TC}!$B:$B,$A{r},{TC}!$H:$H,{L}$1)")
        first, lastL = get_column_letter(type_cols.start), get_column_letter(type_cols.stop - 1)
        ws.cell(row=r, column=total_col, value=f"=SUM({first}{r}:{lastL}{r})")
        for j, _ in enumerate(CATEGORIES):
            c = total_col + 1 + j
            L = get_column_letter(c)
            ws.cell(row=r, column=c, value=f"=COUNTIFS({TC}!$B:$B,$A{r},{TC}!$J:$J,{L}$1)")
        for j, _ in enumerate(PRIORITIES):
            c = total_col + 1 + len(CATEGORIES) + j
            L = get_column_letter(c)
            ws.cell(row=r, column=c, value=f"=COUNTIFS({TC}!$B:$B,$A{r},{TC}!$K:$K,{L}$1)")
    last = len(records) + 1
    tr = last + 1
    ws.cell(row=tr, column=2, value="Total")
    for c in range(3, len(headers) + 1):
        L = get_column_letter(c)
        ws.cell(row=tr, column=c, value=f"=SUM({L}2:{L}{last})")
    _body(ws, 2, len(headers))
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=tr, column=c)
        cell.font = _font(bold=True)
        cell.fill = SECTION_FILL
        if c >= 3:
            for row in range(2, tr + 1):
                ws.cell(row=row, column=c).alignment = Alignment(horizontal="center", vertical="top")
    zero = FormulaRule(formula=["C2=0"], fill=GREY_FILL)
    ws.conditional_formatting.add(f"C2:{get_column_letter(len(headers))}{last}", zero)
    ws.freeze_panes = "C2"


def _run_log_sheet(wb: Workbook, runlog: list[dict]) -> None:
    ws = wb.create_sheet("Run Log")
    headers = [("Timestamp (UTC)", 22), ("Issue #", 8), ("Spec Revision", 10), ("Generator", 22),
               ("# ACs", 8), ("# Test Cases", 10), ("Quality Warnings", 10)]
    _header(ws, headers)
    for i, e in enumerate(sorted(runlog, key=lambda e: e["timestamp"], reverse=True), start=2):
        vals = [e["timestamp"].replace("T", " ").replace("+00:00", ""), e["issue"], e["revision"],
                e["generator"], e["acceptance_criteria"], e["test_cases"], e["warnings"]]
        for c, v in enumerate(vals, start=1):
            ws.cell(row=i, column=c, value=v)
    _body(ws, 2, len(headers))
    ws.freeze_panes = "A2"


def _dashboard_sheet(wb: Workbook, ctx: ProjectContext, built_at: str) -> None:
    ws = wb.create_sheet("Dashboard", 1)
    ws.column_dimensions["A"].width = 34
    for col in "BCDE":
        ws.column_dimensions[col].width = 16
    ws["A1"] = f"{ctx.name} — Test Catalog Dashboard"
    ws["A1"].font = _font(bold=True, size=16, color=NAVY)
    ws["A2"] = f"Workbook built {built_at} UTC · all figures are live formulas over the detail sheets"
    ws["A2"].font = _font(italic=True, size=9, color="595959")

    def section(row: int, title: str, cols: list[str]) -> None:
        for c, t in enumerate([title] + cols, start=1):
            cell = ws.cell(row=row, column=c, value=t)
            cell.font = _font(bold=True, color="FFFFFF")
            cell.fill = HEADER_FILL
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="left" if c == 1 else "center")

    def line(row: int, values: list, fmt: list[str | None] | None = None) -> None:
        for c, v in enumerate(values, start=1):
            cell = ws.cell(row=row, column=c, value=v)
            cell.font = _font()
            cell.border = BORDER
            if c > 1:
                cell.alignment = Alignment(horizontal="center")
            if fmt and c > 1 and fmt[c - 2]:
                cell.number_format = fmt[c - 2]

    # KPIs. B5..B12 are referenced below, so keep the order stable.
    section(4, "Key metrics", ["Value"])
    kpis = [
        ("Issues with a test spec", "=COUNTA(Issues!$A:$A)-1", "0"),
        ("Acceptance criteria", f"=COUNTA({AC}!$A:$A)-1", "0"),
        ("Test cases", f"=COUNTA({TC}!$A:$A)-1", "0"),
        ("Acceptance criteria covered by ≥1 test", f'=IF(B6=0,0,COUNTIF({AC}!$J:$J,"Covered")/B6)', "0.0%"),
        ("Test cases marked for automation", f'=IF(B7=0,0,1-COUNTIF({TC}!$P:$P,"Manual")/B7)', "0.0%"),
        ("Test cases approved in review", f'=IF(B7=0,0,COUNTIF({TC}!$S:$S,"Approved")/B7)', "0.0%"),
        ("Test cases executed", f'=IF(B7=0,0,1-COUNTIF({TC}!$R:$R,"Not Run")/B7)', "0.0%"),
        ("Pass rate (of executed)",
         f'=IF(B7-COUNTIF({TC}!$R:$R,"Not Run")=0,0,COUNTIF({TC}!$R:$R,"Pass")/(B7-COUNTIF({TC}!$R:$R,"Not Run")))',
         "0.0%"),
    ]
    for i, (label, formula, fmt) in enumerate(kpis):
        line(5 + i, [label, formula], [fmt])

    row = 5 + len(kpis) + 1
    section(row, "Test cases by type", ["Count", "Share"])
    type_start = row + 1
    for t in TEST_TYPES:
        row += 1
        line(row, [t, f'=COUNTIF({TC}!$H:$H,A{row})', f"=IF($B$7=0,0,B{row}/$B$7)"], ["0", "0.0%"])
    type_end = row

    row += 2
    section(row, "Test cases by priority", ["Count", "Share"])
    for p_ in PRIORITIES:
        row += 1
        line(row, [p_, f'=COUNTIF({TC}!$K:$K,A{row})', f"=IF($B$7=0,0,B{row}/$B$7)"], ["0", "0.0%"])

    row += 2
    section(row, "Test cases by category", ["Count", "Share"])
    for c in CATEGORIES:
        row += 1
        line(row, [c, f'=COUNTIF({TC}!$J:$J,A{row})', f"=IF($B$7=0,0,B{row}/$B$7)"], ["0", "0.0%"])

    row += 2
    section(row, "Review status", ["Count", "Share"])
    for s in REVIEW_STATUSES:
        row += 1
        line(row, [s, f'=COUNTIF({TC}!$S:$S,A{row})', f"=IF($B$7=0,0,B{row}/$B$7)"], ["0", "0.0%"])

    row += 2
    section(row, "Execution status", ["Count", "Share"])
    for s in EXECUTION_STATUSES:
        row += 1
        line(row, [s, f'=COUNTIF({TC}!$R:$R,A{row})', f"=IF($B$7=0,0,B{row}/$B$7)"], ["0", "0.0%"])

    row += 2
    section(row, "By service", ["Owning team", "Issues", "Acceptance criteria", "Test cases"])
    ws.column_dimensions["B"].width = 30
    svc_start = row + 1
    for name, info in ctx.services.items():
        row += 1
        line(row, [name, info.team, f"=COUNTIF(Issues!$C:$C,A{row})", f"=COUNTIF({AC}!$C:$C,A{row})",
                   f"=COUNTIF({TC}!$D:$D,A{row})"], [None, "0", "0", "0"])
    svc_end = row

    chart = BarChart()
    chart.type = "bar"
    chart.title = "Test cases by type"
    chart.y_axis.title = "Test cases"
    chart.add_data(Reference(ws, min_col=2, min_row=type_start, max_row=type_end), titles_from_data=False)
    chart.set_categories(Reference(ws, min_col=1, min_row=type_start, max_row=type_end))
    chart.legend = None
    _chart_defaults(chart)
    ws.add_chart(chart, "G4")

    chart2 = BarChart()
    chart2.type = "bar"
    chart2.title = "Test cases by service"
    chart2.y_axis.title = "Test cases"
    chart2.add_data(Reference(ws, min_col=5, min_row=svc_start, max_row=svc_end), titles_from_data=False)
    chart2.set_categories(Reference(ws, min_col=1, min_row=svc_start, max_row=svc_end))
    chart2.legend = None
    _chart_defaults(chart2)
    ws.add_chart(chart2, "G22")


def _chart_defaults(chart: BarChart) -> None:
    chart.height, chart.width = 8, 16
    chart.roundedCorners = False
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.title.overlay = False
    chart.y_axis.title.overlay = False
    chart.y_axis.majorGridlines = None
    chart.series[0].graphicalProperties.solidFill = "2F5597"
    chart.series[0].graphicalProperties.line.solidFill = "2F5597"


def _readme_sheet(wb: Workbook, ctx: ProjectContext, built_at: str) -> None:
    ws = wb.active
    ws.title = "Read Me"
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 110
    rows: list[tuple[str, str, str]] = [
        ("title", f"{ctx.name} — Test Catalog", ""),
        ("note", f"Built {built_at} UTC by issue-test-agent from test-specs/*.json", ""),
        ("section", "What this is", ""),
        ("kv", "Purpose",
         "Acceptance criteria and test cases for every GitHub issue, written by the issue-test-agent when an issue "
         "is opened or edited, then reviewed and executed by the owning team."),
        ("kv", "Source of truth",
         "test-specs/issue-NNNN.json in the repository. This workbook is rebuilt from those files on every merge to "
         "main. Edits to grey/white columns here are overwritten on the next build: change the JSON through a pull "
         "request (or edit the GitHub issue, which regenerates the spec)."),
        ("kv", "Human-owned columns",
         "Columns with an amber header and yellow cells (Execution Status, Review Status, Reviewer, Notes) are yours "
         "to fill in. They are kept across regenerations as long as the test itself is unchanged; a test that is "
         "regenerated differently returns to 'Pending Review' / 'Not Run'."),
        ("section", "Sheets", ""),
        ("kv", "Dashboard", "Coverage, automation, review and execution metrics, by type, priority and service."),
        ("kv", "Issues", "One row per GitHub issue: classification, risk, counts, open questions for the author."),
        ("kv", "Acceptance Criteria",
         "Gherkin criteria (Given/When/Then) with MoSCoW priority. 'Coverage' shows GAP if no test links to it."),
        ("kv", "Test Cases", "The executable test catalog. Filter by Service, Owning Team, Priority or Test Type."),
        ("kv", "Traceability", "Issue × test type / category / priority matrix."),
        ("kv", "Run Log", "Every generation run: when, which revision, which model, gate warnings."),
        ("section", "ID conventions", ""),
        ("kv", "Acceptance criterion", f"{ctx.id_prefix}-<issue>-AC<n>   e.g. {ctx.id_prefix}-4-AC2"),
        ("kv", "Test case", f"{ctx.id_prefix}-<issue>-TC<nn>  e.g. {ctx.id_prefix}-4-TC07"),
        ("section", "Priority definitions", ""),
        ("kv", "P0", "Blocks release. Core path or a High-risk rule (security, money, legal, data loss)."),
        ("kv", "P1", "Important path or error handling; must pass before the feature is enabled for customers."),
        ("kv", "P2", "Secondary behaviour; fix before the next release."),
        ("kv", "P3", "Nice to have / cosmetic."),
        ("kv", "MoSCoW (criteria)", "Must / Should / Could, from the requirement's point of view."),
        ("section", "Test types", ""),
        ("kv", "Unit", "Pure logic in one module, no I/O. pytest."),
        ("kv", "Integration", "One service with real dependencies (PostgreSQL, Redis, Kafka) via testcontainers."),
        ("kv", "Contract", "API or event shape agreed between services (Pact / Schema Registry compatibility)."),
        ("kv", "API", "HTTP behaviour of one service's endpoint (status codes, payloads, headers)."),
        ("kv", "End-to-End", "Cross-service user journey in the staging environment."),
        ("kv", "Performance", "Latency/throughput targets under load (Locust)."),
        ("kv", "Security", "Authz, abuse, injection, data-protection checks."),
        ("section", "Execution status values", ""),
        ("kv", "Values", ", ".join(EXECUTION_STATUSES)),
        ("section", "Review status values", ""),
        ("kv", "Values", ", ".join(REVIEW_STATUSES)),
    ]
    for i, (kind, a, b) in enumerate(rows, start=1):
        ca, cb = ws.cell(row=i, column=1, value=a), ws.cell(row=i, column=2, value=b or None)
        if kind == "title":
            ca.font = _font(bold=True, size=16, color=NAVY)
        elif kind == "note":
            ca.font = _font(italic=True, size=9, color="595959")
        elif kind == "section":
            ca.font = _font(bold=True, color="FFFFFF")
            ca.fill = HEADER_FILL
            cb.fill = HEADER_FILL
        else:
            ca.font = _font(bold=True)
            cb.font = _font()
            ca.alignment = WRAP_TOP
            cb.alignment = WRAP_TOP
            if a == "Human-owned columns":
                ca.fill = EDITABLE_FILL
                cb.fill = EDITABLE_FILL


def build_workbook(
    records: list[TestSpecRecord],
    ctx: ProjectContext,
    path: Path,
    runlog: list[dict] | None = None,
    built_at: datetime | None = None,
) -> Path:
    stamp = (built_at or datetime.now(timezone.utc)).strftime("%Y-%m-%d %H:%M")
    wb = Workbook()
    _readme_sheet(wb, ctx, stamp)
    _issues_sheet(wb, records, ctx)
    _acceptance_sheet(wb, records, ctx)
    _test_cases_sheet(wb, records, ctx)
    _traceability_sheet(wb, records)
    _run_log_sheet(wb, runlog or [])
    _dashboard_sheet(wb, ctx, stamp)
    for ws in wb.worksheets:
        ws.sheet_view.zoomScale = 90
        if ws.title not in ("Read Me", "Dashboard"):
            ws.page_setup.orientation = "landscape"
            ws.page_setup.fitToWidth = 1
            ws.print_title_rows = "1:1"
    wb.calculation.fullCalcOnLoad = True  # no cached values from openpyxl; make Excel compute on open
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
