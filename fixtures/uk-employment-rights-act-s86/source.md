# Employment Rights Act 1996, section 86(1) to (4) and (6)

- Act: Employment Rights Act 1996 (c. 18)
- Identifier: http://www.legislation.gov.uk/id/ukpga/1996/18
- Text: https://www.legislation.gov.uk/ukpga/1996/18/section/86/data.xml
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-10-30 (dct:valid); extent of section 86 E+W+S
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: minimum notice periods that depend on length of service (three bands, one of them computed per year of service), duties owed in both directions, a party hierarchy for "either party", a deeming rule, and two savings ("does not prevent", "does not affect") that override the notice duties

## Text

### section 86(1)

(1) The notice required to be given by an employer to terminate the contract of employment of a person who has been continuously employed for one month or more—

(a) is not less than one week’s notice if his period of continuous employment is less than two years,

(b) is not less than one week’s notice for each year of continuous employment if his period of continuous employment is two years or more but less than twelve years, and

(c) is not less than twelve weeks’ notice if his period of continuous employment is twelve years or more.

### section 86(2)

(2) The notice required to be given by an employee who has been continuously employed for one month or more to terminate his contract of employment is not less than one week.

### section 86(3)

(3) Any provision for shorter notice in any contract of employment with a person who has been continuously employed for one month or more has effect subject to subsections (1) and (2); but this section does not prevent either party from waiving his right to notice on any occasion or from accepting a payment in lieu of notice.

### section 86(4)

(4) Any contract of employment of a person who has been continuously employed for three months or more which is a contract for a term certain of one month or less shall have effect as if it were for an indefinite period; and, accordingly, subsections (1) and (2) apply to the contract.

### section 86(6)

(6) This section does not affect any right of either party to a contract of employment to treat the contract as terminable without notice by reason of the conduct of the other party.

## Notes

- Section 86(1) is split into three obligations, one for each band of service in points (a) to (c). The bands do not overlap, and between them they cover every employee with one month's service or more. The text says "if", not "only if", so `conditions_closed` is not set.
- The duty is drafted as a description: "The notice required to be given by an employer ... is not less than". The reading takes it as the employer's obligation, when it terminates the contract by notice, to give at least that much notice (`as_drafted` keeps the words). The termination is a condition of each duty ("the employer terminates the contract of employment by notice", quoting "to terminate the contract of employment"), and section 86(2) has the same condition for the employee. An earlier version left it out, so every employer owed notice of termination to every employee with a month's service (fixture review F-41). Each minimum is a `period` with comparator `>=`.
- Point (b) gives "one week's notice for each year of continuous employment". The number of weeks is computed from the length of service, so its bound is null with a reason (SPEC section 9: rules that compute a value).
- Section 86(2) is the employee's duty to the employer: one week, whatever the length of service.
- Section 86(3) has two halves. The first, "Any provision for shorter notice in any contract of employment ... has effect subject to subsections (1) and (2)", lets the statute override a term of the contract. The contract is not a legal text the reading can point at, so there is no relation for it: IR gap, a relation to a norm outside any legal text (late-payment-dir-art3 meets the same gap for a reparation). The second half, "this section does not prevent either party from waiving his right to notice ... or from accepting a payment in lieu of notice", is read as two permissions, one for each party, because a party can waive only the notice owed to it. `s86-3-employee` (the employee has waived the notice, or accepted a payment in lieu) overrides the employer's duties in section 86(1); `s86-3-employer` (the employer has waived the notice, or accepted a payment in lieu) overrides the employee's duty in section 86(2). Basis `text`. Each overrides only when the party has in fact waived notice or accepted a payment in lieu: those are its conditions. An earlier version had one permission of either party overriding all four duties, so an employer that waived the employee's notice was freed from its own duty to give notice (F-42). A permission conditioned on having done the permitted act is close to circular; a constitutive "the notice duty does not bind on this occasion" would be cleaner, but the IR's override needs only the split.
- "Either party" is the party `contracting_party`, with `employer` and `employee` as its children. Since the savings are split by party, no statement now has `contracting_party` as its bearer; it stays as the parent role. Both parties are defined in section 230, which is not quoted.
- Section 86(4) is a deeming rule (constitutive): a contract for a term certain of one month or less, with an employee of three months' service or more, has effect "as if it were for an indefinite period". Its consequence, "subsections (1) and (2) apply to the contract", stays in the action. It is not an override: it brings the contract within the notice duties.
- Section 86(6) saves "any right of either party ... to treat the contract as terminable without notice by reason of the conduct of the other party". The right itself is not created by this Act. The reading carries it as two rights, split by party as section 86(3) is: the employer's right, by reason of the employee's conduct, overrides only the employer's duties in section 86(1); the employee's right, by reason of the employer's conduct, overrides only section 86(2). Basis `text`. Each is held against the other party, now named as its auxiliary party. An earlier version had one right of either party overriding all four duties, so an employee's right to leave without notice also freed the employer that had behaved badly (F-43). Whether the other party's conduct is serious enough is a judgement.
- "Continuous employment" is defined in Part XIV, Chapter I (sections 210 to 219), which is not quoted. Section 86(5) has been repealed.
