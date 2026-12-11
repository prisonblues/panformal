# GDPR Article 17(1) to (3): the right to erasure, the controller's matching duty, and the exceptions

- Act: Regulation (EU) 2016/679 (General Data Protection Regulation)
- Identifier: http://data.europa.eu/eli/reg/2016/679/oj (CELEX 32016R0679)
- Text: http://publications.europa.eu/resource/cellar/3e485e15-11bd-11e6-ba9a-01aa75ed71a1.0006.03/DOC_1
- Publisher: Publications Office of the European Union, as published in OJ L 119, 4.5.2016, p. 1
- Retrieved: 2026-12-11
- Licence: EUR-Lex reuse terms, Commission Decision 2011/833/EU. Only European Union legal documents published in the Official Journal are authentic.
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: a right and its correlative duty stated side by side, a closed list of grounds with nested and/or/not, a follow-on duty on a judgement of what is reasonable, and a list of exceptions that disapplies three statements at once ('Paragraphs 1 and 2 shall not apply to the extent that')

## Text

### Article 17(1)

1.   The data subject shall have the right to obtain from the controller the erasure of personal data concerning him or her without undue delay and the controller shall have the obligation to erase personal data without undue delay where one of the following grounds applies:

(a) the personal data are no longer necessary in relation to the purposes for which they were collected or otherwise processed;

(b) the data subject withdraws consent on which the processing is based according to point (a) of Article 6(1), or point (a) of Article 9(2), and where there is no other legal ground for the processing;

(c) the data subject objects to the processing pursuant to Article 21(1) and there are no overriding legitimate grounds for the processing, or the data subject objects to the processing pursuant to Article 21(2);

(d) the personal data have been unlawfully processed;

(e) the personal data have to be erased for compliance with a legal obligation in Union or Member State law to which the controller is subject;

(f) the personal data have been collected in relation to the offer of information society services referred to in Article 8(1).

### Article 17(2)

2.   Where the controller has made the personal data public and is obliged pursuant to paragraph 1 to erase the personal data, the controller, taking account of available technology and the cost of implementation, shall take reasonable steps, including technical measures, to inform controllers which are processing the personal data that the data subject has requested the erasure by such controllers of any links to, or copy or replication of, those personal data.

### Article 17(3)

3.   Paragraphs 1 and 2 shall not apply to the extent that processing is necessary:

(a) for exercising the right of freedom of expression and information;

(b) for compliance with a legal obligation which requires processing by Union or Member State law to which the controller is subject or for the performance of a task carried out in the public interest or in the exercise of official authority vested in the controller;

(c) for reasons of public interest in the area of public health in accordance with points (h) and (i) of Article 9(2) as well as Article 9(3);

(d) for archiving purposes in the public interest, scientific or historical research purposes or statistical purposes in accordance with Article 89(1) in so far as the right referred to in paragraph 1 is likely to render impossible or seriously impair the achievement of the objectives of that processing; or

(e) for the establishment, exercise or defence of legal claims.

## Notes

- Article 17(1) states a right and its matching duty in one sentence. The reading keeps
  both: art17-1-right (the data subject's, owed by the controller) and art17-1-duty (the
  controller's, owed to the data subject). The duty does not depend on a request: the
  text states it separately ('and the controller shall have the obligation to erase').
- The grounds are a closed list ('where one of the following grounds applies'), so both
  statements have `conditions_closed`: with none of the grounds, there is no right to
  erasure under Article 17(1). For the duty, falsity means only that Article 17(1)
  imposes no duty to erase; other provisions (the storage limitation and accuracy
  principles in Article 5(1)(d) and (e), not quoted) may still require erasure, and this
  reading says nothing about them (fixture review F-18). Point (b) is a conjunction, point (c) a disjunction of two
  kinds of objection, one with a negated judgement ('there are no overriding legitimate
  grounds').
- Which grounds are judgements: 'no longer necessary', 'no other legal ground' and
  'unlawfully processed' need a legal assessment, so they are judgements. Withdrawal of
  consent, an objection, a legal obligation to erase and the information society services
  context are facts.
- Article 17(2) applies to a controller that 'is obliged pursuant to paragraph 1 to erase',
  a reference to art17-1-duty. 'reasonable steps' and 'taking account of available
  technology and the cost of implementation' are a judgement in its requirements.
  Article 17(2) names no one the duty is owed to, so it has no counterparty.
- Article 17(3) is read as a permission (`as_drafted` 'shall not apply') that overrides
  all three statements of paragraphs 1 and 2, with basis `text`. Its conditions are not
  closed. The list of exceptions is exhaustive, but its only job is to switch paragraphs 1
  and 2 off, and the override already fires only when an exception applies. Closed, the
  permission was false whenever no exception applied, which read as a duty to erase even
  where no ground in paragraph 1 applied (fixture review F-17). No scope fits: the
  paragraph has no trigger of its own, and closing the exceptions within 'a ground
  applies' would only repeat paragraph 1. Each exception turns on whether processing is
  'necessary', a judgement. Point (d) adds a second judgement ('in so far as the right ...
  is likely to render impossible or seriously impair').
- IR gap: 'to the extent that' makes the exceptions partial. Paragraphs 1 and 2 stop
  applying only to the processing that is necessary for an exception, not to all the
  personal data. The IR's override is of the whole statement (SPEC section 9: an override
  of part of a statement).
- IR gap: the IR has no kind for a disapplication ('shall not apply'), a rule that only
  switches others off. It is a permission with overrides, as in the GDPR Article 34(3)
  fixture.
