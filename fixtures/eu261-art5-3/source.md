# Air passenger rights: Article 5(1) and (3) of Regulation (EC) No 261/2004, with Article 2(a), (b) and (l)

- Act: Regulation (EC) No 261/2004 (compensation and assistance to air passengers for denied boarding, cancellation or long delay)
- Identifier: http://data.europa.eu/eli/reg/2004/261/oj (CELEX 32004R0261)
- Text: http://publications.europa.eu/resource/cellar/439cd3a7-fd3c-4da7-8bf4-b0f60600c1d6.0004.01/DOC_1
- Publisher: Publications Office of the European Union, as published in OJ L 46, 17.2.2004, p. 1 (not consolidated; the Cellar has no XHTML for this act, so the text is from its HTML manifestation)
- Retrieved: 2026-12-11
- Licence: EUR-Lex reuse terms, Commission Decision 2011/833/EU. Only European Union legal documents published in the Official Journal are authentic.
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: a passenger's right owed by another party (a counterparty), an 'unless' list of three exceptions that close the conditions, a 'shall not be obliged' working as a permission, an inferred override across paragraphs, and judgement conditions that carry a burden of proof

## Text

### Article 2(a)

(a) "air carrier" means an air transport undertaking with a valid operating licence;

### Article 2(b)

(b) "operating air carrier" means an air carrier that performs or intends to perform a flight under a contract with a passenger or on behalf of another person, legal or natural, having a contract with that passenger;

### Article 2(l)

(l) "cancellation" means the non-operation of a flight which was previously planned and on which at least one place was reserved.

### Article 5(1)

1. In case of cancellation of a flight, the passengers concerned shall:

(a) be offered assistance by the operating air carrier in accordance with Article 8; and

(b) be offered assistance by the operating air carrier in accordance with Article 9(1)(a) and 9(2), as well as, in event of re-routing when the reasonably expected time of departure of the new flight is at least the day after the departure as it was planned for the cancelled flight, the assistance specified in Article 9(1)(b) and 9(1)(c); and

(c) have the right to compensation by the operating air carrier in accordance with Article 7, unless:

(i) they are informed of the cancellation at least two weeks before the scheduled time of departure; or

(ii) they are informed of the cancellation between two weeks and seven days before the scheduled time of departure and are offered re-routing, allowing them to depart no more than two hours before the scheduled time of departure and to reach their final destination less than four hours after the scheduled time of arrival; or

(iii) they are informed of the cancellation less than seven days before the scheduled time of departure and are offered re-routing, allowing them to depart no more than one hour before the scheduled time of departure and to reach their final destination less than two hours after the scheduled time of arrival.

### Article 5(3)

3. An operating air carrier shall not be obliged to pay compensation in accordance with Article 7, if it can prove that the cancellation is caused by extraordinary circumstances which could not have been avoided even if all reasonable measures had been taken.

## Notes

- This older OJ text uses straight double quotes around defined terms and ordinary spaces
  after paragraph numbers. Both are kept as published.
- Article 5(1)(c) is a right of the passengers concerned, owed by the operating air carrier
  (`counterparty`). Its conditions are not marked closed. 'unless' followed by three cases
  says there is no right when one of them applies, but the trigger ('in case of
  cancellation') stays open, and `conditions_closed` would close both (SPEC section 9). Points (a) and (b) of Article 5(1), on assistance, are not part of the reading.
- Article 5(3) does not name paragraph 1. The override is `inferred` from the shared words
  'compensation in accordance with Article 7'.
- 'if it can prove' places the burden of proof on the carrier. The IR has no field for a
  burden of proof, so the words stay in the text of the first condition. The draft gave two
  readings here (proof as the condition, or proof as a burden only). Both put the burden on
  the carrier, so they are two ways of modelling one meaning, not an ambiguity in the text,
  and this fixture keeps one statement. Article 5(4), not quoted, puts the burden of proving
  when the passengers were informed on the carrier too.
- IR gap: each exception in Article 5(1)(c) is a time window inside a condition ('at least
  two weeks before', 'between two weeks and seven days before', 'no more than two hours
  before', 'less than four hours after'). The IR cannot type a time limit inside a condition
  (SPEC section 9), so the windows stay in the text of fact atoms.
