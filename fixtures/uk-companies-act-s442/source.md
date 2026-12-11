# Companies Act 2006, sections 441(1), 442(1), (2), (5) and (5A), 451(1) and (2) and 453(1)

- Act: Companies Act 2006 (c. 46)
- Identifier: http://www.legislation.gov.uk/id/ukpga/2006/46
- Text: https://www.legislation.gov.uk/ukpga/2006/46/section/441/data.xml, and the same for sections 442, 451 and 453
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-11-27 (dct:valid in all four files); extent E+W+S+N.I.
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: a recurring filing duty, filing deadlines in months that depend on the kind of company (a counting convention), a discretionary extension capped at twelve months with a replacement duty that carries the extended deadline, an offence and a civil penalty as two reparations for the same breach, and a defence that defeats the offence

## Text

### section 441(1)

(1) The directors of a company must deliver to the registrar for each financial year the accounts and reports required by—

section 443A (filing obligations of micro-entities),

section 444 (filing obligations of companies subject to small companies regime small companies other than micro-entities),

section 444A (filing obligations of companies entitled to small companies exemption in relation to directors' report),

section 445 (filing obligations of medium-sized companies),

section 446 (filing obligations of unquoted companies), or

section 447 (filing obligations of quoted companies).

### section 442(1)

(1) This section specifies the period allowed for the directors of a company to comply with their obligation under section 441 to deliver accounts and reports for a financial year to the registrar.

This is referred to in the Companies Acts as the “period for filing” those accounts and reports.

### section 442(2)

(2) The period is—

(a) for a private company, nine months after the end of the relevant accounting reference period, and

(b) for a public company, six months after the end of that period.

This is subject to the following provisions of this section.

### section 442(5)

(5) Subject to subsection (5A), if for any special reason the Secretary of State thinks fit he may, on an application made before the expiry of the period otherwise allowed, by notice in writing to a company extend that period by such further period as may be specified in the notice.

### section 442(5A)

(5A) Any such extension must not have the effect of extending the period for filing to more than twelve months after the end of the relevant accounting reference period.

### section 451(1)

(1) If the requirements of section 441 (duty to file accounts and reports) are not complied with in relation to a company's accounts and reports for a financial year before the end of the period for filing those accounts and reports, every person who immediately before the end of that period was a director of the company commits an offence.

### section 451(2)

(2) It is a defence for a person charged with such an offence to prove that he took all reasonable steps for securing that those requirements would be complied with before the end of that period.

### section 453(1)

(1) Where the requirements of section 441 are not complied with in relation to a company's accounts and reports for a financial year before the end of the period for filing those accounts and reports, the company is liable to a civil penalty.

This is in addition to any liability of the directors under section 451.

## Notes

- Section 441(1) is the directors' duty to the registrar, recurring "for each financial year". A financial year follows the company's accounting reference period and need not be twelve months long, so the recurring item has no bound. The list of sections 443A to 447 (what each kind of company must deliver) is not modelled; the object names it. Section 441(2) (the exemptions in sections 448 and 448A) is not quoted.
- The second item in section 441(1) reads "companies subject to small companies regime small companies other than micro-entities". That is how the published XML gives the amended text, and it is kept. The reading does not quote it.
- Section 442(2) gives two deadlines, one for each kind of company. A list of time items cannot say which one applies, so each is its own statement with its own condition (as in late-payment-dir-art3). "The period is ... for a private company ... for a public company" defines the period case by case, and the two cases are exhaustive (section 442(6), not quoted, fixes the company's status immediately before the end of the period). The two statements are open, not closed: for the other kind of company each says nothing, which is all the reading needs, since the cases cannot both hold. Closed, the nine-month statement was false for a public company, and because the deadline is part of the content that read as "no duty to deliver" (fixture review F-36). Months are calendar months (Interpretation Act 1978, Schedule 1), hence `convention` `uk-interpretation-act-1978`.
- Section 442(2) ends "This is subject to the following provisions of this section". Subsections (3) and (4) also displace the deadlines, with periods that end "whichever last expires" (a computed value the IR cannot express); they are not modelled.
- Section 442(5): the Secretary of State's power is a permission (`s442-5`). "for any special reason the Secretary of State thinks fit" is a judgement. The application must be made "before the expiry of the period otherwise allowed": a time limit inside a condition (SPEC section 9), kept as a fact atom. Subsection (5A) limits how far the period may be extended, so it is a requirement of the permission, not a time item on it (F-35).
- The permission overrides nothing. An extension changes the deadline, not the duty, so a replacement duty `s442-5-extended` restates the directors' duty to deliver, conditioned on a fact that the Secretary of State has extended the period by notice in writing. Its deadlines are the end of the period specified in the notice (no number in the text) and, from subsection (5A), twelve months after the end of the relevant accounting reference period; both bind, so the earlier governs. It overrides both section 442(2) deadlines, basis `text`. An earlier version let the permission override them on its trigger alone (a special reason and an application), so the filing duty disappeared when the Secretary of State could extend, with no replacement deadline (F-34).
- Section 451(1) is an offence, read as a constitutive rule (as in uk-theft-act-s1-s4). It is a sanction for the breach of section 441, so it has a `reparation` relation to `s441-1`, basis `text`. In substance the breach is missing the deadline in section 442, but the words name section 441, and the relation follows them.
- Section 451(2) is a defence: it defeats the offence, so it overrides `s451-1`, basis `text`. "All reasonable steps" is a judgement. The defence is for the person charged "to prove": IR gap, a burden of proof (SPEC section 9).
- Section 453(1) makes the company liable to a civil penalty, a second reparation for the same breach. "This is in addition to any liability of the directors under section 451": the two sanctions are cumulative, so neither overrides the other. The amount is set by regulations, by reference to how late the filing is and the kind of company (section 453(2), not quoted): a computed value outside the text. Section 453(3) (the registrar recovers the penalty) is not quoted, so the statement has no counterparty. "is liable to a civil penalty" is read as a constitutive statement (the company is liable), not a duty to pay: liability arises at once, while the amount is set by regulations and recovered by the registrar (F-37).
- The parties' definitions point at the sections of the Act that define them (sections 1, 4, 250 and 1060), without a quote. Section 442(7) defines "the relevant accounting reference period"; it is not quoted.
