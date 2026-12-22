# Consumer Rights Act 2015, sections 9(1), 19(3), 20(4), 22(1) and (3), 23(1) to (3) and 24(5)

- Act: Consumer Rights Act 2015 (c. 15)
- Identifier: http://www.legislation.gov.uk/id/ukpga/2015/15
- Text: https://www.legislation.gov.uk/ukpga/2015/15/section/9/data.xml, and the same for sections 19, 20, 22, 23 and 24
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-10-29 (dct:valid in all six files); extent of Part 1 E+W+S+N.I.
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: remedies for breach as reparation relations stated in the text, tiered so that the last tier is available only when an earlier one has failed (a closed list of situations, one of them a breach of the remedy duty itself), a 30-day deadline with an agreed extension as its qualifier, a time standard beside a judgement in a duty's requirements, and a "cannot require" read as the trader's permission

## Text

### section 9(1)

(1) Every contract to supply goods is to be treated as including a term that the quality of the goods is satisfactory.

### section 19(3)

(3) If the goods do not conform to the contract because of a breach of any of the terms described in sections 9, 10, 11, 13 and 14, or if they do not conform to the contract under section 16, the consumer's rights (and the provisions about them and when they are available) are—

(a) the short-term right to reject (sections 20 and 22);

(b) the right to repair or replacement (section 23); and

(c) the right to a price reduction or the final right to reject (sections 20 and 24).

### section 20(4)

(4) Each of these rights entitles the consumer to reject the goods and treat the contract as at an end, subject to subsections (20) and (21).

### section 22(1)

(1) A consumer who has the short-term right to reject loses it if the time limit for exercising it passes without the consumer exercising it, unless the trader and the consumer agree that it may be exercised later.

### section 22(3)

(3) The time limit for exercising the short-term right to reject (unless subsection (4) applies) is the end of 30 days beginning with the first day after these have all happened—

(a) ownership or (in the case of a contract for the hire of goods, a hire-purchase agreement or a conditional sales contract) possession of the goods has been transferred to the consumer,

(b) the goods have been delivered, and

(c) where the contract requires the trader to install the goods or take other action to enable the consumer to use them, the trader has notified the consumer that the action has been taken.

### section 23(1)

(1) This section applies if the consumer has the right to repair or replacement (see section 19(3) and (4)).

### section 23(2)

(2) If the consumer requires the trader to repair or replace the goods, the trader must—

(a) do so within a reasonable time and without significant inconvenience to the consumer, and

(b) bear any necessary costs incurred in doing so (including in particular the cost of any labour, materials or postage).

### section 23(3)

(3) The consumer cannot require the trader to repair or replace the goods if that remedy (the repair or the replacement)—

(a) is impossible, or

(b) is disproportionate compared to the other of those remedies.

### section 24(5)

(5) A consumer who has the right to a price reduction and the final right to reject may only exercise one (not both), and may only do so in one of these situations—

(a) after one repair or one replacement, the goods do not conform to the contract;

(b) because of section 23(3) the consumer can require neither repair nor replacement of the goods; or

(c) the consumer has required the trader to repair or replace the goods, but the trader is in breach of the requirement of section 23(2)(a) to do so within a reasonable time and without significant inconvenience to the consumer.

## Notes

- Scope. Section 19(3) gives the same remedies for a breach of any of the terms in sections 9, 10, 11, 13 and 14, or for non-conformity under section 16. The reading models only the satisfactory-quality term in section 9(1). The condition of the two section 19(3) remedies quotes the whole list, and its words name section 9 alone. Section 19(4) gives the later two tiers for other kinds of non-conformity; it is not quoted.
- The breach that triggers each remedy. The short-term right to reject and the right to repair or replacement have the judgement "the goods do not conform to the contract because their quality is not satisfactory", beside the reparation to `s9-1`. An earlier version used a reference to `s9-1`, but a reference means that its target applies, and the quality term applies to every contract to supply goods, so both remedies arose on every sale (fixture review F-38). The breach itself is carried by the reparation, which ANDs it into the remedy's conditions.
- Section 24(5) points (b) and (c) are stated in their own words, not as references. Point (b) needs both remedies barred: "repair is impossible or disproportionate" and "replacement is impossible or disproportionate" (a reference to `s23-3` was true when either one was, F-40). Point (c) is the request (the same fact as `s23-2`'s condition) and a judgement that the trader has not repaired or replaced within a reasonable time and without significant inconvenience (a reference to `s23-2` was true on the request alone, before any breach, F-39).
- Section 9(1) says that every contract "is to be treated as including a term". The reading takes that as the trader's obligation, owed to the consumer (`as_drafted` keeps the words). Whether the quality is "satisfactory" is a judgement: section 9(2), which is not quoted, sets it by what "a reasonable person would consider satisfactory".
- Reparation. Each remedy in section 19(3) carries a `reparation` relation to `s9-1`, with basis `text`: "If the goods do not conform to the contract because of a breach of any of the terms ..." states that the remedy arises from the breach. The final tier (`s24-5`) has a second reparation, to the repair-or-replacement duty `s23-2`, because point (c) of section 24(5) names that breach: "the trader is in breach of the requirement of section 23(2)(a)".
- The tiers. The short-term right to reject and the right to repair or replacement are both available at once. The right to a price reduction or the final right to reject (`s24-5`) is available "only ... in one of these situations". That is an exhaustive list, so `conditions_closed` is true: outside points (a) to (c), the consumer has no such right yet, not merely an unknown one. Point (a) depends on section 24(6) ("one repair or one replacement"), which is not quoted.
- The choice in section 24(5), "one (not both)", is an exclusive choice between two remedies. The IR has no field for it, so the words stay in the action.
- The short-term right's deadline comes from section 22(3): 30 days, counted "beginning with" a day, so the text states the counting and `convention` is not set. The 30 days run from the first day after three events have all happened. `beginnings` names the three, with `latest`. The third counts only where the contract requires the trader to act, and possession counts only for hire and the like. `beginnings` holds no conditions, so both limits stay in the words of the events, and a user leaves out the third event where it does not apply. That the count starts on the day after is in the words of `has_beginning`. Section 22(1) lets the trader and the consumer agree to a later exercise; the deadline's `qualifier` carries those words, and the time item's provenance quotes section 22(3). Section 22(4) (a shorter period for perishable goods) and sections 22(6) to (8) (the period stops running while the consumer waits for a repair or replacement) are not modelled. IR gap: a time limit that stops running and restarts.
- Section 20(4) gives the content of both rights to reject: "to reject the goods and treat the contract as at an end". The short-term right's action quotes it.
- Section 23(2): "within a reasonable time" is a time standard with no bound, and "without significant inconvenience to the consumer" is a judgement in the duty's requirements. Section 23(5), which says how both are judged, is not quoted. The condition that the consumer has the right to repair or replacement comes from section 23(1), as a reference to `s19-3-b`.
- Section 23(3) says the consumer "cannot require" a remedy that is impossible or disproportionate. That is a no-right of the consumer, and its correlative is the trader's freedom not to provide that remedy, so the reading carries it as the trader's permission (`as_drafted` keeps the words). It overrides `s23-2`; the basis is `inferred`, because the text does not name section 23(2). The override reaches only the remedy that is impossible or disproportionate, not both: IR gap, an override of part of a statement. Impossibility is a fact; disproportion is a judgement (section 23(4), not quoted, says it turns on costs that are "unreasonable").
- Section 19(14) presumes that goods which do not conform within six months of delivery did not conform on delivery, and section 19(15) lets that be rebutted. It is not modelled here; `presumption` (D33) can hold one.
