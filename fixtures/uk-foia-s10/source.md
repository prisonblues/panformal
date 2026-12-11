# Freedom of Information Act 2000, sections 1(1) and 10(1), (3) and (6)

- Act: Freedom of Information Act 2000 (c. 36)
- Identifier: http://www.legislation.gov.uk/id/ukpga/2000/36
- Text: https://www.legislation.gov.uk/ukpga/2000/36/section/1/data.xml and https://www.legislation.gov.uk/ukpga/2000/36/section/10/data.xml
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-10-08 (dct:valid in both files); extent E+W+S+N.I.
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: a right with its correlative duty (counterparty), a deadline in working days beside a time standard ('promptly'), a 'need not comply ... until' that works as a permission with an open-ended 'until', an override stated on the overridden side ('Subject to'), a closed 'means' list, and a term defined in another Act

## Text

### section 1(1)

(1) Any person making a request for information to a public authority is entitled—

(a) to be informed in writing by the public authority whether it holds information of the description specified in the request, and

(b) if that is the case, to have that information communicated to him.

### section 10(1)

(1) Subject to subsections (2) and (3), a public authority must comply with section 1(1) promptly and in any event not later than the twentieth working day following the date of receipt.

### section 10(3)

(3) If, and to the extent that—

(a) section 1(1)(a) would not apply if the condition in section 2(1)(b) were satisfied, or

(b) section 1(1)(b) would not apply if the condition in section 2(2)(b) were satisfied,

the public authority need not comply with section 1(1)(a) or (b) until such time as is reasonable in the circumstances; but this subsection does not affect the time by which any notice under section 17(1) must be given.

### section 10(6)

(6) In this section—

“the date of receipt” means—

(a) the day on which the public authority receives the request for information, or

(b) if later, the day on which it receives the information referred to in section 1(3);

“working day” means any day other than a Saturday, a Sunday, Christmas Day, Good Friday or a day which is a bank holiday under the Banking and Financial Dealings Act 1971 in any part of the United Kingdom.

## Notes

- Section 10(1) carries two time items, and both bind: "promptly" is a standard (a judgement, no bound), and the twentieth working day is a deadline in `working_day`. Twenty working days are not 28 calendar days.
- `convention` is left out of the working-day deadline. Section 10(6) defines "working day" itself, and the reading carries that definition as the closed rule `s10-6-working-day` (`conditions_closed`: "means any day other than"). A day outside the five kinds is a working day: the rule evaluates true, never unknown.
- Section 10(3) is read as a permission (`as_drafted` "need not comply ... until"). It delays compliance; it does not remove the duty. Its `until` has no bound because "reasonable in the circumstances" is a judgement. The permission overrides nothing. The delay is carried by a replacement duty, `s10-3-deferred`: under the same conditions, the authority must comply with section 1(1) within such time as is reasonable (a `standard`), and that duty overrides section 10(1). An earlier version let the permission override section 10(1) outright, so once a qualified exemption was in play the authority had no duty to comply at all, and the `until` item did not limit it (fixture review F-46; Codex review point 6).
- The conditions of section 10(3) are counterfactual: section 1(1)(a) or (b) "would not apply if" the public interest test in section 2(1)(b) or 2(2)(b) "were satisfied". So the condition is that a qualified exemption in Part II is engaged, not that the public interest favours withholding; the extra time exists to decide that test. Each is a judgement, since whether an exemption is engaged is often a prejudice test. An earlier version had `holds` atoms whose targets were section 2(1)(b) and 2(2)(b), so the deferral applied only once the test was already decided (fixture review F-47).
- IR gaps: section 10(3) applies "If, and to the extent that", so it defers only the part of the request to which the exemption relates; the rest stays on the twenty-working-day clock. The model cannot split one request in two, so `s10-3-deferred` overrides the whole of section 10(1), and its action carries "so far as the condition relates to it" only in words (SPEC section 9: an override of part of a statement). The closing saving ("does not affect the time by which any notice under section 17(1) must be given") keeps the section 17(1) refusal notice on the original clock; section 17 is not in the reading, so there is nothing to target, and the saving stays in the permission's quote. "the date of receipt" is the later of two days (section 10(6)), a computed value the IR cannot express; it is carried only as a term. In section 1(1), point (b) applies only "if that is the case", a requirement conditional on the answer to (a); the IR's requirements tree has no conditional, so the words stay in the atom's text.
- Section 1(1) "has effect subject to" the rest of section 1 and to sections 2, 9, 12 and 14 (section 1(2), not quoted). None of those exceptions is modelled, so as it stands the right in `s1-1` is unqualified (fixture review F-48).
- Section 10(1) is also subject to section 10(2) (fees notices), which is not quoted; the reading records only the override from (3).
