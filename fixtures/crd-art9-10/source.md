# Consumer Rights Directive Articles 9 and 10: the 14-day right of withdrawal, extended by 12 months when the trader did not give the information in Article 6(1)(h)

- Act: Directive 2011/83/EU on consumer rights
- Identifier: http://data.europa.eu/eli/dir/2011/83/oj (CELEX 32011L0083)
- Text: http://publications.europa.eu/resource/cellar/6c8e7593-7a75-4b58-b709-542f06ee7a28.0018.03/DOC_1
- Publisher: Publications Office of the European Union, as published in OJ L 304, 22.11.2011, p. 64 (not consolidated)
- Retrieved: 2026-12-11
- Licence: EUR-Lex reuse terms, Commission Decision 2011/833/EU. Only European Union legal documents published in the Official Journal are authentic.
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: a consumer right with a 14-day period that runs from different events by type of contract, an exception by reference to another article ('Save where'), a duty to inform before a contract binds, an extension of a time limit that applies when that duty is breached (reparation, stated in the text), and a second extension that cuts the first short when the information comes late

## Text

### Article 2, point (1)

(1) ‘consumer’ means any natural person who, in contracts covered by this Directive, is acting for purposes which are outside his trade, business, craft or profession;

### Article 2, point (2)

(2) ‘trader’ means any natural person or any legal person, irrespective of whether privately or publicly owned, who is acting, including through any other person acting in his name or on his behalf, for purposes relating to his trade, business, craft or profession in relation to contracts covered by this Directive;

### Article 2, point (5)

(5) ‘sales contract’ means any contract under which the trader transfers or undertakes to transfer the ownership of goods to the consumer and the consumer pays or undertakes to pay the price thereof, including any contract having as its object both goods and services;

### Article 2, point (6)

(6) ‘service contract’ means any contract other than a sales contract under which the trader supplies or undertakes to supply a service to the consumer and the consumer pays or undertakes to pay the price thereof;

### Article 6(1), introductory words

1.   Before the consumer is bound by a distance or off-premises contract, or any corresponding offer, the trader shall provide the consumer with the following information in a clear and comprehensible manner:

### Article 6(1), point (h)

(h) where a right of withdrawal exists, the conditions, time limit and procedures for exercising that right in accordance with Article 11(1), as well as the model withdrawal form set out in Annex I(B);

### Article 9(1)

1.   Save where the exceptions provided for in Article 16 apply, the consumer shall have a period of 14 days to withdraw from a distance or off-premises contract, without giving any reason, and without incurring any costs other than those provided for in Article 13(2) and Article 14.

### Article 9(2)

2.   Without prejudice to Article 10, the withdrawal period referred to in paragraph 1 of this Article shall expire after 14 days from:

(a) in the case of service contracts, the day of the conclusion of the contract;

(b) in the case of sales contracts, the day on which the consumer or a third party other than the carrier and indicated by the consumer acquires physical possession of the goods or:

(i) in the case of multiple goods ordered by the consumer in one order and delivered separately, the day on which the consumer or a third party other than the carrier and indicated by the consumer acquires physical possession of the last good;

(ii) in the case of delivery of a good consisting of multiple lots or pieces, the day on which the consumer or a third party other than the carrier and indicated by the consumer acquires physical possession of the last lot or piece;

(iii) in the case of contracts for regular delivery of goods during defined period of time, the day on which the consumer or a third party other than the carrier and indicated by the consumer acquires physical possession of the first good;

(c) in the case of contracts for the supply of water, gas or electricity, where they are not put up for sale in a limited volume or set quantity, of district heating or of digital content which is not supplied on a tangible medium, the day of the conclusion of the contract.

### Article 10(1)

1.   If the trader has not provided the consumer with the information on the right of withdrawal as required by point (h) of Article 6(1), the withdrawal period shall expire 12 months from the end of the initial withdrawal period, as determined in accordance with Article 9(2).

### Article 10(2)

2.   If the trader has provided the consumer with the information provided for in paragraph 1 of this Article within 12 months from the day referred to in Article 9(2), the withdrawal period shall expire 14 days after the day upon which the consumer receives that information.

## Notes

- Text: the Directive as published in 2011, not consolidated. Later amendments (for
  example by Directive (EU) 2019/2161) are not reflected; the reading is of this text.
- Who the bearer is. Articles 6, 9 and 10 are written as rules between trader and
  consumer, not as 'Member States shall ensure', so the reading does not split them into
  a Member State layer. As for every directive, they reach traders and consumers only
  through national law (SPEC section 9).
- Article 9(1) is the consumer's right against the trader (`counterparty`). 'Save where
  the exceptions provided for in Article 16 apply' is a negated reference to Article 16,
  which is not quoted; it points outside the reading with a '#' URI. The trigger stays
  open, so the conditions are not closed. 'without incurring any costs other than ...'
  is part of what the right gives, so it is a requirement.
- Article 9(2) says when the 14 days run from. The reading splits it by type of contract:
  points (a) and (c) both run from the conclusion of the contract (art9-2-a-c), point (b)
  from physical possession of the goods (art9-2-b). They are constitutive rules
  (`as_drafted` 'shall expire'), not duties. IR gap: points (b)(i) to (iii) give three
  more start events for kinds of sales contract (the last good, the last lot or piece, the
  first good). They are alternative starts of one period, which a list of time items
  cannot express, so they stay in the text of `runs_from`.
- Reparation. Article 10(1) applies because the trader breached the duty in Article
  6(1)(h), and says so ('If the trader has not provided ... as required by point (h) of
  Article 6(1)'). So art10-1 has a `reparation` relation to art6-1-h with basis `text`.
  Article 10(2) applies when the information came late, which also presupposes the
  breach; its reparation relation is `inferred`.
- Overrides. Article 9(2) opens 'Without prejudice to Article 10', so both statements of
  Article 10 override both statements of Article 9(2) (basis `text`, quoting those
  words). Article 10(2) does not name paragraph 1, but it gives a shorter end to the same
  extended period, so it overrides art10-1 (`inferred`).
- The extended right. Article 10 changes only the period of the withdrawal right, so
  each paragraph is also read as restating the right with its new period:
  `art10-1-right` (Article 9(1)'s conditions and Article 10(1)'s, a deadline of 12 months
  from the end of the initial period) and `art10-2-right` (Article 10(2)'s condition, 14
  days after the consumer receives the information). Each overrides art9-1 (`inferred`),
  and `art10-2-right` overrides `art10-1-right`, as art10-2 overrides art10-1. Without
  them art9-1 kept its own 14 days, so a consumer never told of the right had no right
  on day 100 (fixture review F-05). The statements of Article 10 that set the end of the
  period stay, beside Article 9(2)'s.
- IR gap: the IR cannot compute the end of the extended period ('12 months from the end
  of the initial withdrawal period'), which is a period that runs from the end of another
  period; the deadline's start is the words.
- IR gap: a time limit inside a condition. Article 10(2) applies only if the information
  is given 'within 12 months from the day referred to in Article 9(2)'. That window is a
  condition, not the statement's own timing, so it stays in the text of a fact atom.
- Article 6(1)(h): 'where a right of withdrawal exists' is a reference to art9-1, the
  right in this reading, rather than a fact (fixture review F-06).
- Article 6(1)(h): the timing 'Before the consumer is bound' is a deadline set by an
  event, so it has no bound. 'in a clear and comprehensible manner' is a judgement.
- Periods use convention `eu-1182-71`: the Directive's recitals say Regulation (EEC,
  Euratom) No 1182/71 applies to the computation of its time limits. The recital is not
  quoted here.
