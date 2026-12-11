# LegalRuleML examples (vendored)

These OASIS examples test panformal's reader on LegalRuleML it did not write. The
OASIS schemas they came with ship inside the package, in
`src/panformal/formats/legalruleml/xsd/`, with their README and notices.
They are copied byte for byte from the OASIS Standard package, retrieved on
11 December 2026:

<https://docs.oasis-open.org/legalruleml/legalruleml-core-spec/v1.0/os/legalruleml-core-spec-v1.0-os.zip>
(SHA-256 `db457b68489f7a56dc679d863a9406e7d72b1a9805fe308365b4acc0011bc15b`)

| Here | In the package |
|---|---|
| `examples/*-normal.lrml` | `examples/normalized/` |
| `examples/*-compact.lrml` | `examples/compactified/` |

Example 3 (`ex3-deontic`) was added on 11 December 2026 from the same package, for its
keyref merger (DECISIONS D19).

`examples/*.model.json` and `examples/*.imports.json` are not OASIS files. They are
panformal's reading of each example in the `json` format, and what the reader reported
it could not carry, pinned by `tests/test_legalruleml.py`.
`examples/ex12-USC_17_504_context.refused.txt` is the reader's refusal of example 12.

`xml.xsd` is the W3C schema for the XML namespace, from
<https://www.w3.org/2009/01/xml.xsd>, unmodified. The OASIS schemas import it by
that URL, and the tests serve this copy in its place. It is a W3C document, used
under the W3C Document License.

## Licences

The OASIS files carry this notice (from the specification's Notices section):

> Copyright © OASIS Open 2021. All Rights Reserved.
>
> All capitalized terms in the following text have the meanings assigned to them in
> the OASIS Intellectual Property Rights Policy (the "OASIS IPR Policy"). The full
> Policy may be found at the OASIS website.
>
> This document and translations of it may be copied and furnished to others, and
> derivative works that comment on or otherwise explain it or assist in its
> implementation may be prepared, copied, published, and distributed, in whole or in
> part, without restriction of any kind, provided that the above copyright notice and
> this section are included on all such copies and derivative works. However, this
> document itself may not be modified in any way, including by removing the copyright
> notice or references to OASIS, except as needed for the purpose of developing any
> document or deliverable produced by an OASIS Technical Committee (in which case the
> rules applicable to copyrights, as set forth in the OASIS IPR Policy, must be
> followed) or as required to translate it into languages other than English.
>
> The limited permissions granted above are perpetual and will not be revoked by OASIS
> or its successors or assigns.
>
> This document and the information contained herein is provided on an "AS IS" basis
> and OASIS DISCLAIMS ALL WARRANTIES, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
> ANY WARRANTY THAT THE USE OF THE INFORMATION HEREIN WILL NOT INFRINGE ANY OWNERSHIP
> RIGHTS OR ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR FITNESS FOR A PARTICULAR
> PURPOSE.

TC IPR statement: <https://www.oasis-open.org/committees/legalruleml/ipr.php>.

`datatypes/SimpleWithAttributes.xsd` was adapted by the OASIS LegalRuleML TC from
Deliberation RuleML 1.02, and is Copyright 2015 RuleML Inc., under the RuleML
Specification License 1.0. That licence asks that an unmodified copy of it go with
every copy, so its text is in `RSL1.0-RuleML.txt`. It was taken from
<http://ruleml.org/licensing/RSL1.0-RuleML> as archived on 3 March 2022
(<http://web.archive.org/web/20220303050722/http://ruleml.org/licensing/RSL1.0-RuleML>),
because the ruleml.org site no longer serves it.

None of these files is covered by panformal's Apache-2.0 licence.

## LegalRuleML from other tools

None is vendored. Two files cut from Akoma Ntoso documents by another tool were here
for a while; they were removed because their own READMEs say an AI model generated
them and they are not valid against the OASIS XSDs, so they are not LegalRuleML written
by people other than panformal (DECISIONS D19, D20). The reader's handling of what they
showed (a document with no source, a Reparation over several statements) is tested on
small documents in `tests/test_legalruleml_reader.py`.

## Example 12 (17 U.S.C. § 504)

Added on 11 December 2026 from the same OASIS Standard package (SHA-256 above), under
the OASIS notice quoted above, and not modified. Example 12 is the only OASIS example
that encodes a real statute. Both files are valid against the OASIS XSDs.

| File | Source | What it encodes |
|---|---|---|
| `ex12-USC_17_504_context-normal.lrml` | `examples/normalized/` | 17 U.S.C. § 504 (remedies for copyright infringement): obligations with bearers and auxiliary parties, Reparations, Penalties, Overrides, temporal characteristics, Contexts |
| `ex12-USC_17_504_context-compact.lrml` | `examples/compactified/` | the same, compact |

The reader refuses both, and `tests/test_legalruleml_reader.py` pins the refusal in
`ex12-USC_17_504_context.refused.txt`: ten of its Contexts apply the strength
`lrmlv:Defeater`, which has no model form (DECISIONS D19). It would also stop at its
Override of `#rule2-tblock3`, a key no element has (the Rule is keyed
`:rule2-tblock23`). Past both, its Contexts name scopes that are not in the document
(`#rule2` for `:rule2-tblock1`, and so on) and sources by keys no LegalSource has, and
the reader reports each of those as lost. The same test checks that the normalized file
compacts to the compact one.
