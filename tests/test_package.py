"""Packaging promises: the version is in one place and importing is cheap."""

import subprocess
import sys
import tomllib

from conftest import ROOT

import panformal


def test_version_matches_pyproject():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert panformal.__version__ == project["version"]


def test_import_is_cheap():
    """jsonschema loads on first validation, not when a host imports panformal."""
    code = "import sys, panformal; print('jsonschema' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True)
    assert out.stdout.strip() == "False"
