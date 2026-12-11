# Equality Act 2010, section 39(1), (5) and (6)

- Act: Equality Act 2010 (c. 15)
- Identifier: http://www.legislation.gov.uk/id/ukpga/2010/15
- Text: https://www.legislation.gov.uk/ukpga/2010/15/section/39/data.xml
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-10-30 (dct:valid); extent of section 39 E+W+S
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: alternative ways of breaching a prohibition, a party owed the duty (counterparty), a duty stated only by reference, a carve-out from one point of a prohibition with its own two exceptions, and an override stated in the text

## Text

### section 39(1)

(1) An employer (A) must not discriminate against a person (B)—

(a) in the arrangements A makes for deciding to whom to offer employment;

(b) as to the terms on which A offers B employment;

(c) by not offering B employment.

### section 39(5)

(5) A duty to make reasonable adjustments applies to an employer.

### section 39(6)

(6) Subsection (1)(b), so far as relating to sex or pregnancy and maternity, does not apply to a term that relates to pay—

(a) unless, were B to accept the offer, an equality clause or rule would have effect in relation to the term, or

(b) if paragraph (a) does not apply, except in so far as making an offer on terms including that term amounts to a contravention of subsection (1)(b) by virtue of section 13, 14 or 18.

## Notes

- Section 39(1) is split into three prohibitions, one for each of points (a) to (c). They are alternatives: any one of them is a breach. The split lets section 39(6) override point (b) alone, which is what its words say ("Subsection (1)(b)"). A single statement would force the override onto the whole of subsection (1).
- Whether A discriminates is decided by Part 2, Chapter 2 (direct and indirect discrimination and the rest), which needs judgements of its own, such as a "proportionate means of achieving a legitimate aim". So each point's requirements are a reference to that Chapter ("A discriminates against B within Part 2, Chapter 2") and the point's own words as a fact (fixture review F-44). An earlier version had the point's words alone, as a fact.
- Section 39(5) has no auxiliary party. The duty to make reasonable adjustments is owed to a disabled person, but section 39(5) names nobody, and B of section 39(1) is not that person in every case; the person comes from Schedule 8, which is not quoted (review note F-45, not applied).
- The drafting variables "(A)" and "(B)" become the parties `employer` and `person_b`. The IR has no slot for a variable name, so the letters stay in the labels and texts.
- Section 39(5) states a duty only by reference. The reading does not invent its content: the action names the duty, a reference atom points at section 20, and "reasonable" is a judgement.
- Section 39(6) is read as a permission (`as_drafted` "does not apply to"): it lifts the prohibition in (1)(b) for pay terms, so far as the discrimination relates to sex or pregnancy and maternity. Its own exceptions, "unless" in (a) and "except in so far as" in (b), are written as a negated `or`. Those words say when the carve-out does not apply, but `conditions_closed` would also close the open trigger (a pay term), so it is not set (SPEC section 9). Point (b) begins "if paragraph (a) does not apply", so the second branch repeats the (a) condition, negated.
- IR gaps: "so far as relating to" and "except in so far as" limit the reach of a rule by extent, not all or nothing. The IR treats each condition as true or false for the whole statement (SPEC section 9: an override of part of a statement).
- The term `discriminate` points at Part 2, Chapter 2 ("Prohibited conduct"), and "equality clause" and "equality rule" at section 212(1), where the Act defines them. Those provisions were checked on legislation.gov.uk but are not quoted.
