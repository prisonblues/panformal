# Incident reporting: Article 23(3) to (5) of Directive (EU) 2022/2555 (NIS 2), with Article 23(1), Article 6(6), (25) and (38), and Article 3(19) of Regulation (EU) No 910/2014

- Act: Directive (EU) 2022/2555 (measures for a high common level of cybersecurity across the Union, NIS 2 Directive)
- Identifier: http://data.europa.eu/eli/dir/2022/2555/oj (CELEX 32022L2555)
- Text: http://publications.europa.eu/resource/cellar/9b84d482-85bd-11ed-9887-01aa75ed71a1.0006.03/DOC_1
- Publisher: Publications Office of the European Union, as published in OJ L 333, 27.12.2022, p. 80 (not consolidated; XHTML manifestation)
- Retrieved: 2026-12-11
- Licence: EUR-Lex reuse terms, Commission Decision 2011/833/EU. Only European Union legal documents published in the Official Journal are authentic.
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: a constitutive rule with two judgement conditions, staged reporting duties that each pair a standard with a deadline running from a different event, duties owed to an authority (a counterparty), required content with 'where applicable' items, a qualifier ('where possible'), an override the text states ('By way of derogation') and one the reading infers, a cross-act term from Regulation (EU) No 910/2014, and duties a directive places on entities through the Member States

## Text

### Article 6(6)

(6) ‘incident’ means an event compromising the availability, authenticity, integrity or confidentiality of stored, transmitted or processed data or of the services offered by, or accessible via, network and information systems;

### Article 6(25)

(25) ‘trust service provider’ means a trust service provider as defined in Article 3, point (19), of Regulation (EU) No 910/2014;

### Article 6(38)

(38) ‘entity’ means a natural or legal person created and recognised as such under the national law of its place of establishment, which may, acting under its own name, exercise rights and be subject to obligations;

### Article 23(1)

1.   Each Member State shall ensure that essential and important entities notify, without undue delay, its CSIRT or, where applicable, its competent authority in accordance with paragraph 4 of any incident that has a significant impact on the provision of their services as referred to in paragraph 3 (significant incident). Where appropriate, entities concerned shall notify, without undue delay, the recipients of their services of significant incidents that are likely to adversely affect the provision of those services. Each Member State shall ensure that those entities report, inter alia, any information enabling the CSIRT or, where applicable, the competent authority to determine any cross-border impact of the incident. The mere act of notification shall not subject the notifying entity to increased liability.

### Article 23(3)

3.   An incident shall be considered to be significant if:

(a) it has caused or is capable of causing severe operational disruption of the services or financial loss for the entity concerned;

(b) it has affected or is capable of affecting other natural or legal persons by causing considerable material or non-material damage.

### Article 23(4)

4.   Member States shall ensure that, for the purpose of notification under paragraph 1, the entities concerned submit to the CSIRT or, where applicable, the competent authority:

(a) without undue delay and in any event within 24 hours of becoming aware of the significant incident, an early warning, which, where applicable, shall indicate whether the significant incident is suspected of being caused by unlawful or malicious acts or could have a cross-border impact;

(b) without undue delay and in any event within 72 hours of becoming aware of the significant incident, an incident notification, which, where applicable, shall update the information referred to in point (a) and indicate an initial assessment of the significant incident, including its severity and impact, as well as, where available, the indicators of compromise;

(c) upon the request of a CSIRT or, where applicable, the competent authority, an intermediate report on relevant status updates;

(d) a final report not later than one month after the submission of the incident notification under point (b), including the following:

(i) a detailed description of the incident, including its severity and impact;

(ii) the type of threat or root cause that is likely to have triggered the incident;

(iii) applied and ongoing mitigation measures;

(iv) where applicable, the cross-border impact of the incident;

(e) in the event of an ongoing incident at the time of the submission of the final report referred to in point (d), Member States shall ensure that entities concerned provide a progress report at that time and a final report within one month of their handling of the incident.

By way of derogation from the first subparagraph, point (b), a trust service provider shall, with regard to significant incidents that have an impact on the provision of its trust services, notify the CSIRT or, where applicable, the competent authority, without undue delay and in any event within 24 hours of becoming aware of the significant incident.

### Article 23(5)

5.   The CSIRT or the competent authority shall provide, without undue delay and where possible within 24 hours of receiving the early warning referred to in paragraph 4, point (a), a response to the notifying entity, including initial feedback on the significant incident and, upon request of the entity, guidance or operational advice on the implementation of possible mitigation measures. Where the CSIRT is not the initial recipient of the notification referred to in paragraph 1, the guidance shall be provided by the competent authority in cooperation with the CSIRT. The CSIRT shall provide additional technical support if the entity concerned so requests. Where the significant incident is suspected to be of criminal nature, the CSIRT or the competent authority shall also provide guidance on reporting the significant incident to law enforcement authorities.

### Regulation (EU) No 910/2014, Article 3(19)

(19) ‘trust service provider’ means a natural or a legal person who provides one or more trust services either as a qualified or as a non-qualified trust service provider;

## Notes

- The text of Regulation (EU) No 910/2014 is from its XHTML manifestation in the Cellar,
  http://publications.europa.eu/resource/cellar/23b61856-2e82-11e4-8c3c-01aa75ed71a1.0006.03/DOC_1
  (OJ L 257, 28.8.2014, p. 73; ELI http://data.europa.eu/eli/reg/2014/910/oj), as first
  published. Article 3(19) is quoted from that text, not from a consolidated version.
- A directive binds the Member States, not the entities. Points (a) to (e) are drafted as
  'Member States shall ensure that ... the entities concerned submit'. The reading makes
  the entity the bearer and keeps the words in `as_drafted`. IR gap: the IR has no field
  for a duty a directive imposes through the Member States. The Late Payment Directive
  fixture takes the other course and states the Member State's duty and the private
  party's rule separately. This fixture keeps the cheaper convention, the entity as
  bearer with the Member State in `as_drafted`; the two fixtures are not yet aligned
  (fixture review F-27). The trust service provider
  subparagraph and paragraph 5 are drafted as direct duties, so they have no `as_drafted`.
- Every report is owed to 'the CSIRT or, where applicable, the competent authority'. Which
  one depends on national law, so the reading uses one party for the pair as the
  `counterparty`. The IR cannot say that a party is one of two bodies chosen elsewhere.
  Point (e) names no recipient. Its counterparty comes from the opening words of the
  paragraph.
- Paragraph 3 says 'if', not 'only if', so `conditions_closed` is absent: an incident that
  meets neither point is undecided, not insignificant. 'severe' and 'considerable' make
  both points judgements, and so does 'capable of'. It is not clear whether 'severe'
  governs 'financial loss' as well as 'operational disruption'. The reading keeps point
  (a) as one judgement atom with the published words, so the person who decides it decides
  that too. Article 23(11), not quoted, lets the Commission specify the cases further.
- Each reporting duty refers to paragraph 3 through a reference atom (`ref: art23-3`),
  quoted from paragraph 1, where the text introduces 'significant incident'.
- Points (a) and (b) each pair a standard ('without undue delay', a judgement with `bound:
  null`) with a deadline ('in any event within 24 hours' or '72 hours'). They are two time
  items, not one. Both deadlines run from becoming aware of the significant incident.
  Point (d)'s deadline runs from the submission of the incident notification.
- The content of each report is in `requirements`. In point (b), the opening 'where
  applicable' is read as governing only the update of the early warning. It may govern
  the initial assessment too. The atom texts keep 'where applicable' and 'where available'.
  'a detailed description' in point (d)(i) is a judgement: how much detail is enough is a
  standard a person decides.
- Point (e) is two statements, a progress report and a final report. The draft gave two
  readings of 'within one month of their handling of the incident': from the end of the
  handling, or from its start. This fixture keeps one. Point (e) applies only when the
  incident is still ongoing when the point (d) report is submitted, up to a month after the
  incident notification. Handling starts at or before that notification, so a month from
  its start would often have passed by then, leaving the entity in breach the moment the
  point applies. The start reading is not a tenable one, so `runs_from` says the end of
  the handling.
- Point (e) does not name point (d) as overridden. The override is `inferred`: it defers
  the final report that point (d) requires. It changes only the timing: the point (e)
  report is still 'a final report', so it carries point (d)'s required content (points
  (d)(i) to (iv)) as its own requirements, and the whole-statement override is exact
  (fixture review F-25).
- The trust service provider subparagraph overrides point (b), as the text says ('By way
  of derogation from the first subparagraph, point (b)'). The reading takes it as the
  same incident notification on a shorter clock: it derogates from point (b) only, and
  nothing in it suggests a lighter notification. So it carries point (b)'s content as
  its requirements, and the whole-statement override is exact (fixture review F-26). The
  words do not settle this; a reader who thinks the 24-hour notice may be bare would
  drop the requirements.
- In paragraph 5, 'where possible' qualifies the 24-hour limit only, not 'without undue
  delay'. It is a `qualifier` on the deadline. Guidance or operational advice is owed only
  upon request of the entity, so it is a separate statement with the same timing, as the
  sentence makes it part of the response. The rest of paragraph 5 is not modelled.
- Not modelled: the rest of paragraph 1, and paragraphs 2 and 6 to 11. The draft also had
  paragraph 9 (summary reports to ENISA every three months, and ENISA's findings every six
  months); it is left out to keep the fixture on paragraph 4. The nis2-art3 fixture has a
  recurring time item.
- The draft's labels (an 'EEA relevance' marker and the Member State addressee) are
  dropped. The addressee is now in `as_drafted`.
