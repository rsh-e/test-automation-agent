"""Runtime settings, read from environment variables with sensible defaults."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ServiceInfo:
    name: str
    team: str
    description: str


@dataclass(frozen=True)
class ProjectContext:
    name: str
    id_prefix: str
    description: str
    services: dict[str, ServiceInfo] = field(default_factory=dict)

    def team_for(self, service: str) -> str:
        info = self.services.get(service)
        return info.team if info else "Unassigned"

    @classmethod
    def load(cls, path: Path) -> "ProjectContext":
        raw = json.loads(path.read_text(encoding="utf-8"))
        services = {
            name: ServiceInfo(name=name, team=s["team"], description=s["description"])
            for name, s in raw["services"].items()
        }
        p = raw["project"]
        return cls(name=p["name"], id_prefix=p["id_prefix"], description=p["description"], services=services)


def _env(name: str, default: str) -> str:
    return os.environ.get(name) or default


@dataclass(frozen=True)
class Settings:
    """Read from the environment when instantiated (not at import), so tests and CI can override."""

    model: str = field(default_factory=lambda: _env("TEST_AGENT_MODEL", "claude-opus-5-5"))
    effort: str = field(default_factory=lambda: _env("TEST_AGENT_EFFORT", "high"))
    services_file: Path = field(
        default_factory=lambda: Path(_env("TEST_AGENT_SERVICES_FILE", str(REPO_ROOT / "config" / "services.json")))
    )
    specs_dir: Path = field(default_factory=lambda: Path(_env("TEST_AGENT_SPECS_DIR", str(REPO_ROOT / "test-specs"))))
    workbook_path: Path = field(
        default_factory=lambda: Path(
            _env("TEST_AGENT_WORKBOOK", str(REPO_ROOT / "output" / "ScholarFlow_Test_Catalog.xlsx"))
        )
    )
    skip_label: str = field(default_factory=lambda: _env("TEST_AGENT_SKIP_LABEL", "skip-test-gen"))
    github_repo: str = field(default_factory=lambda: _env("GITHUB_REPOSITORY", ""))
    github_token: str = field(default_factory=lambda: _env("GITHUB_TOKEN", ""))
    github_api: str = field(default_factory=lambda: _env("GITHUB_API_URL", "https://api.github.com"))
