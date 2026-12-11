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
    """A missing checker must not pass quietly in CI.

    PANFORMAL_NO_SKIP=1 turns every skip into a failure. A comma list such as
    PANFORMAL_NO_SKIP=lean,l4 does so only for skips tagged `[needs:<tool>]` with one
    of those tools, so a job that installs one tool can run the whole suite and still
    let tests that need another tool skip.
    """
    outcome = yield
    report = outcome.get_result()
    setting = os.environ.get("PANFORMAL_NO_SKIP", "")
    if not report.skipped or not setting:
        return
    reason = str(report.longrepr)
    tools = {t.strip() for t in setting.split(",") if t.strip()}
    if setting == "1" or any(f"[needs:{tool}]" in reason for tool in tools):
        report.outcome = "failed"
        report.longrepr = f"skipped under PANFORMAL_NO_SKIP={setting}: {report.longrepr}"
