# LegalRuleML schemas (vendored, unmodified)

These files let `panformal check` (conformance rule C1) validate LegalRuleML without a
network. They ship inside the package for that reason.
They are copied byte for byte from the OASIS Standard package, retrieved on
11 December 2026:

<https://docs.oasis-open.org/legalruleml/legalruleml-core-spec/v1.0/os/legalruleml-core-spec-v1.0-os.zip>
(SHA-256 `db457b68489f7a56dc679d863a9406e7d72b1a9805fe308365b4acc0011bc15b`)

| Here | In the package |
|---|---|
| `normal/lrml-normal.xsd`, `normal/ruleml.xsd` | `xsd-schema/normal/` |
| `compact/lrml-compact.xsd`, `compact/ruleml.xsd` | `xsd-schema/compact/` |
| `datatypes/SimpleWithAttributes.xsd` | `xsd-schema/datatypes/` |

The OASIS examples are in `tests/schemas/legalruleml/examples/`.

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
