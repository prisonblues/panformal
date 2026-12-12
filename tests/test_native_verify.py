"""Native successes and reference diagnostics for the same output bytes."""

from unittest.mock import patch

import pytest
from conftest import fixture_names
from helpers import load_reading

import panformal as pf
from panformal import _native
from panformal.verify import check_written


@pytest.mark.parametrize("target", ["json", "lean"])
@pytest.mark.parametrize("name", fixture_names())
def test_generated_readback_and_diagnostics(name, target):
    doc = load_reading(name)
    result = pf.convert(doc, target, verify=False)
    report = result.report
    losses = [(e.construct, e.where) for e in report.lost + report.approximated]
    fmt = pf.FORMATS[target]
    text = result.text
    if _native.fingerprint():
        assert _native.verified(doc, target, text, losses)

    def verify(output):
        return check_written(doc, output, fmt, losses)

    # Damage a carried field without breaking syntax. Then check a syntax error.
    marker = 'action := "' if target == "lean" else '"same_as": "'
    altered = text.replace(marker, marker + "changed", 1)
    assert altered != text
    for output in (text, altered, text + "\ninvalid"):
        actual = verify(output)
        with patch.object(_native, "_library", return_value=None):
            reference = verify(output)
        assert actual == reference
        assert bool(actual[1]) == (output != text)
