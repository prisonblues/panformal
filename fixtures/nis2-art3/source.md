# Essential and important entities: Article 3(1) to (4) and (6) of Directive (EU) 2022/2555 (NIS 2), with Article 6(22) and (38)

- Act: Directive (EU) 2022/2555 (measures for a high common level of cybersecurity across the Union, NIS 2 Directive)
- Identifier: http://data.europa.eu/eli/dir/2022/2555/oj (CELEX 32022L2555)
- Text: http://publications.europa.eu/resource/cellar/9b84d482-85bd-11ed-9887-01aa75ed71a1.0006.03/DOC_1
- Publisher: Publications Office of the European Union, as published in OJ L 333, 27.12.2022, p. 80 (not consolidated; XHTML manifestation)
- Retrieved: 2026-12-11
- Licence: EUR-Lex reuse terms, Commission Decision 2011/833/EU. Only European Union legal documents published in the Official Journal are authentic.
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: constitutive rules that build a party hierarchy, a closed list of seven alternatives, a status defined by the failure of another rule, an open 'This includes', a cross-act term from a Commission Recommendation, a deadline and an 'until' on calendar dates, a recurring review with a floor, a standard paired with a deadline, a minimum list of required content, and a duty a directive places on entities through the Member States

## Text

### Article 3(1)

1.   For the purposes of this Directive, the following entities shall be considered to be essential entities:

(a) entities of a type referred to in Annex I which exceed the ceilings for medium-sized enterprises provided for in Article 2(1) of the Annex to Recommendation 2003/361/EC;

(b) qualified trust service providers and top-level domain name registries as well as DNS service providers, regardless of their size;

(c) providers of public electronic communications networks or of publicly available electronic communications services which qualify as medium-sized enterprises under Article 2 of the Annex to Recommendation 2003/361/EC;

(d) public administration entities referred to in Article 2(2), point (f)(i);

(e) any other entities of a type referred to in Annex I or II that are identified by a Member State as essential entities pursuant to Article 2(2), points (b) to (e);

(f) entities identified as critical entities under Directive (EU) 2022/2557, referred to in Article 2(3) of this Directive;

(g) if the Member State so provides, entities which that Member State identified before 16 January 2023 as operators of essential services in accordance with Directive (EU) 2016/1148 or national law.

### Article 3(2)

2.   For the purposes of this Directive, entities of a type referred to in Annex I or II which do not qualify as essential entities pursuant to paragraph 1 of this Article shall be considered to be important entities. This includes entities identified by Member States as important entities pursuant to Article 2(2), points (b) to (e).

### Article 3(3)

3.   By 17 April 2025, Member States shall establish a list of essential and important entities as well as entities providing domain name registration services. Member States shall review and, where appropriate, update that list on a regular basis and at least every two years thereafter.

### Article 3(4)

4.   For the purpose of establishing the list referred to in paragraph 3, Member States shall require the entities referred to in that paragraph to submit at least the following information to the competent authorities:

(a) the name of the entity;

(b) the address and up-to-date contact details, including email addresses, IP ranges and telephone numbers;

(c) where applicable, the relevant sector and subsector referred to in Annex I or II; and

(d) where applicable, a list of the Member States where they provide services falling within the scope of this Directive.

The entities referred to in paragraph 3 shall notify any changes to the details submitted pursuant to the first subparagraph of this paragraph without delay, and, in any event, within two weeks of the date of the change.

The Commission, with the assistance of the European Union Agency for Cybersecurity (ENISA), shall without undue delay provide guidelines and templates regarding the obligations laid down in this paragraph.

Member States may establish national mechanisms for entities to register themselves.

### Article 3(6)

6.   Until 17 April 2025 and upon request of the Commission, Member States may notify the Commission of the names of the essential and important entities referred to in paragraph 5, point (b).

### Article 6(22)

(22) ‘entity providing domain name registration services’ means a registrar or an agent acting on behalf of registrars, such as a privacy or proxy registration service provider or reseller;

### Article 6(38)

(38) ‘entity’ means a natural or legal person created and recognised as such under the national law of its place of establishment, which may, acting under its own name, exercise rights and be subject to obligations;

### Recommendation 2003/361/EC, Annex, Article 2(1) and (2)

1. The category of micro, small and medium-sized enterprises (SMEs) is made up of enterprises which employ fewer than 250 persons and which have an annual turnover not exceeding EUR 50 million, and/or an annual balance sheet total not exceeding EUR 43 million.

2. Within the SME category, a small enterprise is defined as an enterprise which employs fewer than 50 persons and whose annual turnover and/or annual balance sheet total does not exceed EUR 10 million.

## Notes

- The text of Recommendation 2003/361/EC is from its HTML manifestation in the Cellar,
  http://publications.europa.eu/resource/cellar/6ca8d655-126b-4a42-ada4-e9058fa45155.0004.01/DOC_1
  (OJ L 124, 20.5.2003, p. 36; ELI http://data.europa.eu/eli/reco/2003/361/oj). The NIS 2
  text keeps the publisher's no-break spaces after paragraph numbers and in '17 April 2025'.
- Article 3(1) is read as a closed list (`conditions_closed: true`). It is the only route
  to essential status, and paragraph 2 treats an entity that does not qualify under
  paragraph 1 as not essential. The seven points are alternatives (`or`).
- Paragraph 2 depends on paragraph 1 failing. Its condition is a `not` over a reference to
  `art3-1`, so an entity cannot be both essential and important. Because paragraph 1 is
  closed, the `not` can be decided. 'This includes' adds a second, open branch. The
  statement is not closed.
- Article 3 classifies entities that fall within the scope set by Article 2. Article 2 is
  not part of the reading, and Annexes I and II, Article 2(2) and Directive (EU) 2022/2557
  are references by URI.
- Paragraph 2's first branch has a reference to Article 2, 'the entity falls within the
  scope of this Directive under Article 2', quoting 'For the purposes of this Directive'.
  Without it, a micro-enterprise of an Annex II type, which Article 2(1) leaves outside the
  Directive, came out important (fixture review F-28). Paragraph 1 does not need it:
  points (a) and (c) already require at least medium size, and the other points name
  entities Article 2(2) to (4) brings into scope whatever their size (or require
  identification under Article 2(2)).
- 'regardless of their size' in point (b) is kept in a quote only. It disapplies the size
  ceilings that points (a) and (c) apply.
- 'medium-sized enterprise' is a cross-act term. The Recommendation defines no
  'medium-sized enterprise' as such: Article 2(1) of its Annex sets the ceilings for the
  SME category, and Article 2(2) and (3) carve out small and micro enterprises. Point (a)
  uses only the ceilings in Article 2(1). Point (c), 'qualify as medium-sized enterprises',
  needs Article 2(1) and (2) together, so the paragraph on small enterprises is quoted too.
  The rules on partner and linked enterprises in Article 3 of the Annex are not quoted.
- 'review and, where appropriate, update' is two statements. The review is a plain duty.
  The update is a duty whose condition is a judgement ('where appropriate'), so it never
  becomes a hard duty to update. Both carry the same timing, since the time words govern
  both verbs.
- 'at least every two years thereafter' is a recurring item with `bound` 2 years and
  comparator `<=`: the interval between reviews may be shorter, never longer.
  'thereafter' is read as running from the establishment of the list.
- 'By 17 April 2025' is a deadline on a calendar date. It has `bound: null` and gives the
  date in `date`. The schema describes `date` for `from_date` and `until` items, but allows
  it on any time item. 'Until 17 April 2025' in paragraph 6 is an `until` item with the
  same date. Whether 'until' includes the day itself is left to the reader.
- A directive binds the Member States, not the entities. Paragraph 4's first subparagraph
  says 'Member States shall require the entities referred to in that paragraph to submit'.
  The reading makes the entity the bearer of the duty to submit, and keeps the words in
  `as_drafted`. IR gap: the IR has no field for a duty a directive imposes through the
  Member States. The second subparagraph addresses the entities directly ('The entities
  referred to in paragraph 3 shall notify'), so it has no `as_drafted`.
- 'the entities referred to in paragraph 3' are essential entities, important entities and
  entities providing domain name registration services. The bearer is the parent party
  `entity`, and the condition names the three groups (`or`).
- 'at least the following information' makes points (a) to (d) a minimum. The requirements
  are an `and` of the four items. The IR cannot say that Member States may ask for more.
- The second subparagraph of paragraph 4 does not say to whom changes are notified, so
  that statement has no `counterparty`. 'without delay' is a standard (a judgement, `bound:
  null`), paired with a deadline of two weeks from the date of the change.
- Not modelled: the purpose clause of paragraph 4 ('For the purpose of establishing the
  list'), the Commission's duty to provide guidelines and templates, the Member States'
  power to set up national registration mechanisms, and paragraph 5. Paragraph 6 refers to
  paragraph 5, point (b), which is not quoted.
- IR gap: point (g) holds a date inside a condition ('identified before 16 January 2023').
  The IR cannot type a time limit inside a condition (SPEC section 9), so the date stays in
  the text of a fact atom.
- The draft's labels (an 'EEA relevance' marker and drafter notes) are dropped. Labels are
  for metadata the source carries, and the marker belongs to the act, not to Article 3.
