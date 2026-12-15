"""Rebrand guard: the product is called Tabelion and the old name must not reach users."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from app import config, database, main
from app.config import API_NAME, REPORT_TITLE, env_setting
from app.services import build_html_report, build_text_report
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
OLD_NAME = re.compile("auto" + r"[\s_-]?desk", re.IGNORECASE)

# Everything a user of the app or a reader of the repository sees.
USER_FACING = [
    "README.md",
    "docs/DEMO.md",
    "docs/screenshots/README.md",
    "frontend/index.html",
    "frontend/src",
    "frontend/package.json",
    "backend/app",
    "docker-compose.yml",
]

# Lines allowed to mention the old name: the note explaining the former name and the
# repository URL (the GitHub repository keeps its address), plus the legacy env aliases.
ALLOWED = re.compile(r"github\.com/Pawel123j/|Former name|dawniej|LEGACY|legacy", re.IGNORECASE)


def _files() -> list[Path]:
    found: list[Path] = []
    for entry in USER_FACING:
        path = ROOT / entry
        found.extend(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else found.append(path)
    return [p for p in found if p.suffix not in {".png", ".pyc"}]


def test_old_name_absent_from_user_facing_files():
    offenders = [
        f"{path.relative_to(ROOT)}:{number}: {line.strip()}"
        for path in _files()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if OLD_NAME.search(line) and not ALLOWED.search(line)
    ]
    assert offenders == []


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "data/toolkit.db")
    monkeypatch.setattr(main, "GENERATED_DIR", tmp_path / "generated")
    with TestClient(main.app) as test_client:
        yield test_client


def test_api_and_reports_use_new_name(client):
    assert client.get("/").json()["message"].startswith(API_NAME)
    assert client.get("/openapi.json").json()["info"]["title"] == "Tabelion API"
    stats = {"row_count": 1, "column_count": 1, "columns": ["a"], "missing_values": {"a": 0}, "numeric_averages": {}}
    assert build_text_report("x.csv", stats).splitlines()[0] == REPORT_TITLE == "Tabelion Report"
    assert "<h1>Tabelion Report</h1>" in build_html_report("x.csv", stats)


def test_frontend_shows_new_name():
    assert "<title>Tabelion</title>" in (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    assert ">Tabelion</h1>" in (ROOT / "frontend/src/App.tsx").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("new", "legacy", "expected"),
    [("/new", None, "/new"), (None, "/old", "/old"), ("/new", "/old", "/new"), (None, None, "/default")],
)
def test_env_setting_prefers_new_prefix_and_keeps_legacy_alias(monkeypatch, new, legacy, expected):
    for prefix, value in ((config.ENV_PREFIX, new), (config.LEGACY_ENV_PREFIX, legacy)):
        if value is None:
            monkeypatch.delenv(prefix + "DATA_DIR", raising=False)
        else:
            monkeypatch.setenv(prefix + "DATA_DIR", value)
    assert env_setting("DATA_DIR", "/default") == expected
