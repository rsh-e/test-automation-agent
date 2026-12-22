"""Spec generators.

`ClaudeGenerator` calls the Claude API with structured outputs so the response is
validated against `GeneratedSpec`. `ReplayGenerator` reads previously produced
specs from disk (used for seeding, demos and tests, and costs nothing).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .config import ProjectContext
from .models import GeneratedSpec, IssueRef
from .prompts import build_issue_message, build_revision_message, build_system_prompt
from .quality import check_spec

log = logging.getLogger(__name__)


class GenerationError(RuntimeError):
    pass


@dataclass
class GenerationResult:
    spec: GeneratedSpec
    generator: str
    warnings: list[str]


class Generator(Protocol):
    def generate(self, issue: IssueRef, ctx: ProjectContext) -> GenerationResult: ...


class ClaudeGenerator:
    """One structured-output call per issue, plus one corrective call if quality gates fail."""

    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "high", client=None):
        import anthropic  # imported lazily so replay/tests don't need credentials

        self.model = model
        self.effort = effort
        self.client = client or anthropic.Anthropic(max_retries=4, timeout=600)

    def _call(self, system: str, messages: list[dict]):
        response = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=16000,
            betas=[self.FALLBACK_BETA],
            fallbacks="default",  # on a safety-classifier decline, the API retries on a fallback model
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            output_format=GeneratedSpec,
        )
        if response.stop_reason == "refusal":
            raise GenerationError("Claude declined to generate a spec for this issue.")
        if response.stop_reason == "max_tokens":
            raise GenerationError("Response hit max_tokens before the spec was complete.")
        if response.parsed_output is None:
            raise GenerationError("Response did not contain a parsable spec.")
        u = response.usage
        log.info(
            "model=%s input=%s cache_read=%s output=%s",
            response.model, u.input_tokens, getattr(u, "cache_read_input_tokens", 0), u.output_tokens,
        )
        return response

    def generate(self, issue: IssueRef, ctx: ProjectContext) -> GenerationResult:
        system = build_system_prompt(ctx)
        messages: list[dict] = [{"role": "user", "content": build_issue_message(issue)}]

        response = self._call(system, messages)
        spec: GeneratedSpec = response.parsed_output
        problems = check_spec(spec, ctx)

        if problems:
            log.warning("Issue #%s failed quality gates, requesting a revision: %s", issue.number, problems)
            messages += [
                {"role": "assistant", "content": [_as_param(b) for b in response.content]},
                {"role": "user", "content": build_revision_message(problems)},
            ]
            response = self._call(system, messages)
            spec = response.parsed_output
            problems = check_spec(spec, ctx)

        return GenerationResult(spec=spec, generator=response.model, warnings=problems)


def _as_param(block) -> dict:
    """Echo a response block back as request input (thinking blocks unchanged, SDK-only fields dropped)."""
    data = block.model_dump(exclude_none=True)
    data.pop("parsed_output", None)
    return data


class ReplayGenerator:
    """Loads `<dir>/issue-<n>.json` (a GeneratedSpec) instead of calling the API."""

    def __init__(self, directory: Path, label: str = "replay"):
        self.directory = directory
        self.label = label

    def generate(self, issue: IssueRef, ctx: ProjectContext) -> GenerationResult:
        path = self.directory / f"issue-{issue.number}.json"
        if not path.exists():
            raise GenerationError(f"No replay spec at {path}")
        spec = GeneratedSpec.model_validate(json.loads(path.read_text(encoding="utf-8")))
        return GenerationResult(spec=spec, generator=self.label, warnings=check_spec(spec, ctx))
