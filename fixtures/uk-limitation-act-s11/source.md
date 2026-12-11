# Limitation Act 1980, sections 2, 5, 11(1) to (4) and 33(1)

- Act: Limitation Act 1980 (c. 58)
- Identifier: http://www.legislation.gov.uk/id/ukpga/1980/58
- Text: https://www.legislation.gov.uk/ukpga/1980/58/section/2/data.xml, and the same for sections 5, 11 and 33
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-06-29 (dct:valid in all four files); extent of Part I and of section 33 E+W
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: limitation periods as prohibitions with no bearer, a special period for personal injury that overrides the general ones (stated in the text), an exclusion that points at a provision of another Act, a period running from the later of two dates, a court's discretion to disapply a time limit, and the direction, once made, as the statement that overrides

## Text

### section 2

An action founded on tort shall not be brought after the expiration of six years from the date on which the cause of action accrued.

### section 5

An action founded on simple contract shall not be brought after the expiration of six years from the date on which the cause of action accrued.

### section 11(1)

(1) This section applies to any action for damages for negligence, nuisance or breach of duty (whether the duty exists by virtue of a contract or of provision made by or under a statute or independently of any contract or any such provision) where the damages claimed by the plaintiff for the negligence, nuisance or breach of duty consist of or include damages in respect of personal injuries to the plaintiff or any other person.

### section 11(1A)

(1A) This section does not apply to any action brought for damages under section 3 of the Protection from Harassment Act 1997.

### section 11(2)

(2) None of the time limits given in the preceding provisions of this Act shall apply to an action to which this section applies.

### section 11(3)

(3) An action to which this section applies shall not be brought after the expiration of the period applicable in accordance with subsection (4) or (5) below.

### section 11(4)

(4) Except where subsection (5) below applies, the period applicable is three years from—

(a) the date on which the cause of action accrued; or

(b) the date of knowledge (if later) of the person injured.

### section 33(1)

(1) If it appears to the court that it would be equitable to allow an action to proceed having regard to the degree to which—

(a) the provisions of section 11 , 11A, 11B or 12 of this Act prejudice the plaintiff or any person whom he represents; and

(b) any decision of the court under this subsection would prejudice the defendant or any person whom he represents;

the court may direct that those provisions shall not apply to the action, or shall not apply to any specified cause of action to which the action relates.

## Notes

- Sections 2 and 5 say that an action "shall not be brought" after six years. The words are passive and name no one, so the statements are prohibitions with no bearer. The time item is a `period` with comparator `>`: the bar applies once six years have expired, the same convention as late-payment-dir-art3. No counting `convention` is set: the Interpretation Act 1978 does not define "year", and the provisions do not say how the day of accrual is counted.
- The reading follows the words of the Act, and the prohibition form overstates their effect. In English law limitation is a procedural defence: the action may be brought, and the bar works only if the defendant pleads it (Ronex Properties Ltd v John Laing Construction Ltd [1983] QB 398). A prohibition says that bringing the action is itself wrongful. A constitutive "the defendant has a limitation defence" would be closer, but these provisions do not say so in their own words, and the reading keeps their form (fixture review F-52, kept as a note).
- Section 11 applies by its own test, in subsection (1), less the actions in subsection (1A). Both are conditions of `s11-3`. Subsection (1) says "This section applies to", not "only if", so `conditions_closed` is not set. The exclusion in subsection (1A) is a reference atom to section 3 of the Protection from Harassment Act 1997, by legislation.gov.uk identifier; that text is not quoted.
- Section 11(2) states the override: "None of the time limits given in the preceding provisions of this Act shall apply". It is its own constitutive statement, `s11-2`, with the conditions of section 11(1) and (1A), and it overrides `s2` and `s5`, basis `text`. It is kept apart from `s11-3` so that a direction under section 33, which overrides `s11-3`, does not bring the six-year bars back: a defeated statement no longer defeats others (F-53). Sections 3 to 10 are also "preceding provisions" but are not modelled.
- Section 11(4): three years from accrual, or from the date of knowledge "(if later)". The later of two dates is a computed value the IR cannot express (SPEC section 9), so `runs_from` says it in words. The date of knowledge is a term defined in section 14(1), which is not quoted. Section 11(5) (the injured person dies within the period) is not modelled, and nor is the "Except where subsection (5) below applies" that opens subsection (4).
- Section 33(1) gives the court a discretion to direct that section 11 "shall not apply". The discretion is a permission of the court (`s33-1`), and whether it "would be equitable" is a judgement; section 33(3), which lists what the court must consider, is not quoted. Its first condition is a reference to `s11-2`, which holds exactly when section 11 applies. The permission overrides nothing. The direction, once made, is `s33-1-direction`: a constitutive statement that section 11 does not apply, conditioned on a fact that the court has so directed, and it overrides `s11-3` (basis `text`). An earlier version let the permission override `s11-3` on its trigger, so the bar was gone whenever it would be equitable, with no direction (F-51). The direction may also be limited to "any specified cause of action to which the action relates"; the reading does not split an action by cause. Section 33(1) also covers sections 11A, 11B and 12, which are not modelled.
- Section 33(1)(a) reads "section 11 , 11A" with a space before the comma. It is in the published XML and is kept.
