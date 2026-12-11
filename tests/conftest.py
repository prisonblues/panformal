import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"


def pytest_addoption(parser):
    parser.addoption(
        "--update-fixtures",
        action="store_true",
        help="rewrite expected outputs and generated tables; review the diff",
    )


@pytest.fixture
def update(request) -> bool:
    return request.config.getoption("--update-fixtures")


def fixture_names() -> list[str]:
    return sorted(p.parent.name for p in FIXTURES.glob("*/reading.lrml"))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """With PANFORMAL_NO_SKIP=1 (as in CI), a skipped test fails: a missing checker
    must not pass quietly."""
    outcome = yield
    report = outcome.get_result()
    if report.skipped and os.environ.get("PANFORMAL_NO_SKIP") == "1":
        report.outcome = "failed"
        report.longrepr = f"skipped under PANFORMAL_NO_SKIP=1: {report.longrepr}"
