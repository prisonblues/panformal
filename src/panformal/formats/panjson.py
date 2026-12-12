"""The `json` format: a panformal profile document's content as JSON, for programs.

As pandoc publishes its document tree as JSON beside its text formats, panformal
publishes the profile's content as JSON beside the LegalRuleML profile document. Each
key stands for a profile element or term (docs/PROFILE.md, "The JSON form"), the
version is the profile version (`profile_version`), and src/panformal/model/schema.json
is its schema. The canonical form for storage and exchange stays the LegalRuleML
profile document (DECISIONS D14, D15). The output is the canonical model (one spelling
for each meaning), so profile -> json -> profile and json -> profile -> json are exact.
"""

from .. import _native
from ..constructs import CONSTRUCTS
from ..model import canonical, dump, load
from ..report import ImportLog
from . import Format, Support, Written

OUTPUT_VERSION = "3"


def write(doc: dict) -> Written:
    if "ruleml" not in doc and (result := _native.write(doc, "json")):
        return result
    return _write_python(doc)


def _write_python(doc: dict) -> Written:
    out = canonical(doc)
    fragments = {s["key"]: dump(s) for s in out["statements"]}
    return Written(text=dump(out), fragments=fragments)


def read(text: str, log: ImportLog) -> dict:
    """The JSON form carries the whole model: nothing is logged; an unknown key fails
    validation."""
    try:
        return load(text)
    except ValueError as exc:
        raise ValueError(f"not JSON: {exc}") from None


FORMAT = Format(
    name="json",
    description="the panformal profile's content as JSON, for programs",
    extensions=(".panformal.json",),
    reader=read,
    writer=write,
    structural=True,
    output_version=OUTPUT_VERSION,
    coverage={name: Support("full") for name in CONSTRUCTS},
)
