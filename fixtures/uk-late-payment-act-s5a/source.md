# Late Payment of Commercial Debts (Interest) Act 1998, sections 1(1) and (2), 4(1) and (2), 5(1) to (3) and 5A(1) and (2)

- Act: Late Payment of Commercial Debts (Interest) Act 1998 (c. 20)
- Identifier: http://www.legislation.gov.uk/id/ukpga/1998/20
- Text: https://www.legislation.gov.uk/ukpga/1998/20/section/1/data.xml, and the same for sections 4, 5 and 5A
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2025-02-24 (dct:valid in all four files); extent E+W+S+N.I.
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: an implied contract term read as a duty, a start date the IR cannot compute, a remission of interest decided by the interests of justice (an override stated on the overridden side), a rate fixed by judgement, and a fixed sum in three closed money bands

## Text

### section 1(1)

(1) It is an implied term in a contract to which this Act applies that any qualifying debt created by the contract carries simple interest subject to and in accordance with this Part.

### section 1(2)

(2) Interest carried under that implied term (in this Act referred to as “statutory interest”) shall be treated, for the purposes of any rule of law or enactment (other than this Act) relating to interest on debts, in the same way as interest carried under an express contract term.

### section 4(1)

(1) Statutory interest runs in relation to a qualifying debt in accordance with this section (unless section 5 applies).

### section 4(2)

(2) Statutory interest starts to run on the day after the relevant day for the debt, at the rate prevailing under section 6 at the end of the relevant day.

### section 5(1)

(1) This section applies where, by reason of any conduct of the supplier, the interests of justice require that statutory interest should be remitted in whole or part in respect of a period for which it would otherwise run in relation to a qualifying debt.

### section 5(2)

(2) If the interests of justice require that the supplier should receive no statutory interest for a period, statutory interest shall not run for that period.

### section 5(3)

(3) If the interests of justice require that the supplier should receive statutory interest at a reduced rate for a period, statutory interest shall run at such rate as meets the justice of the case for that period.

### section 5A(1)

(1) Once statutory interest begins to run in relation to a qualifying debt, the supplier shall be entitled to a fixed sum (in addition to the statutory interest on the debt).

### section 5A(2)

(2) That sum shall be–

(a) for a debt less than £1000, the sum of £40;

(b) for a debt of £1000 or more, but less than £10,000, the sum of £70;

(c) for a debt of £10,000 or more, the sum of £100.

## Notes

- Section 1(1) implies a term into the contract that a qualifying debt "carries simple interest". The reading takes it as the purchaser's obligation to pay statutory interest to the supplier (`as_drafted` keeps the words). The contract must be one "to which this Act applies"; that is section 2, a reference atom by legislation.gov.uk identifier, not quoted. A qualifying debt is defined in section 3(1), also not quoted.
- Interest starts "on the day after the relevant day for the debt" (section 4(2)). The relevant day is worked out in section 4(2A) to (2I): an agreed payment day, displaced by a 30-day or 60-day period in some cases, unless the agreed day is not "grossly unfair". That is a computed date with judgements inside it, so the `from_date` has no bound and names the relevant day in words. The rate (section 6) is not modelled.
- Section 4(1) says interest runs "(unless section 5 applies)". Section 5 remits interest where, "by reason of any conduct of the supplier, the interests of justice require" it. Subsections (2) and (3) are each a constitutive rule about whether, and at what rate, interest runs; each overrides `s1-1`, basis `text`, with the provenance quoting section 4(1). The override reaches only "a period", and section 5(1) allows remission "in whole or part": IR gap, an override of part of a statement. The supplier's conduct is a fact ("there is conduct of the supplier by reason of which the interests of justice require that statutory interest be remitted"; an earlier version said the remission was "sought", which section 5(1) does not require, fixture review F-50); whether the interests of justice require remission is a judgement. Section 5 does not say who decides.
- Section 5(3) sets the rate at "such rate as meets the justice of the case": a value fixed by judgement, which the IR cannot hold (SPEC section 9: rules that compute a value). The words stay in the action.
- Section 5A(1) gives the supplier a fixed sum once statutory interest begins to run. That is a fact, "statutory interest has begun to run on the debt (the relevant day for the debt has passed)". An earlier version used a reference to `s1-1`, but a reference means that `s1-1` applies, which is true as soon as there is a qualifying debt, before the relevant day, so the sum was due on a debt not yet late (F-49). The start is a time item of `s1-1`'s content, and the IR has no atom for "a time item of another statement has begun". It is compensation for paying the debt late, but the duty to pay the debt on time comes from the contract, not from this Act, so there is no reparation relation (the same gap as late-payment-dir-art3).
- Section 5A(2) sets the sum by the size of the debt. Each band is a constitutive rule with closed conditions: the bands do not overlap and cover every debt, so a debt outside a band is not owed that band's sum. The IR has no field for an amount of money; the amounts stay in the actions. "That sum shall be–" has an en dash in the published text; it is kept.
- Section 5A(2A) (the supplier's reasonable recovery costs above the fixed sum) is left out. The published XML marks that subsection's extent as Scotland only, while the rest of the section extends to the whole United Kingdom. The reading does not guess which is right. The XML marks section 4(5A) and (7A) in the same way; those are not quoted either.
