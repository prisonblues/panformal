# Prospectus approval time limits: Article 20(1) to (3) of Regulation (EU) 2017/1129, with Article 2 definitions

- Act: Regulation (EU) 2017/1129 (Prospectus Regulation: the prospectus to be published when securities are offered to the public or admitted to trading on a regulated market)
- Identifier: http://data.europa.eu/eli/reg/2017/1129/oj (CELEX 32017R1129)
- Text: http://publications.europa.eu/resource/cellar/1495c976-5d5a-11e7-954d-01aa75ed71a1.0006.03/DOC_1
- Publisher: Publications Office of the European Union, as published in OJ L 168, 30.6.2017, p. 12 (not consolidated: later amendments, if any, are not reflected)
- Retrieved: 2026-12-11
- Licence: EUR-Lex reuse terms, Commission Decision 2011/833/EU. Only European Union legal documents published in the Official Journal are authentic.
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: deadlines in working days, a prohibition with 'unless', a 'no tacit approval' rule, a time standard alongside a deadline, an extension that overrides one part of a duty, and cross-act terms

## Text

### Article 2(h)

(h) ‘issuer’ means a legal entity which issues or proposes to issue securities;

### Article 2(i)

(i) ‘offeror’ means a legal entity or individual which offers securities to the public;

### Article 2(j)

(j) ‘regulated market’ means a regulated market as defined in point (21) of Article 4(1) of Directive 2014/65/EU;

### Article 2(o)

(o) ‘competent authority’ means the authority designated by each Member State in accordance with Article 31, unless otherwise specified in this Regulation;

### Article 20(1)

1.   A prospectus shall not be published unless the relevant competent authority has approved it, or all of its constituent parts in accordance with Article 10.

### Article 20(2)

2.   The competent authority shall notify the issuer, the offeror or the person asking for admission to trading on a regulated market of its decision regarding the approval of the prospectus within 10 working days of the submission of the draft prospectus.

Where the competent authority fails to take a decision on the prospectus within the time limits laid down in the first subparagraph of this paragraph and paragraphs 3 and 6, such failure shall not be deemed to constitute approval of the application.

The competent authority shall notify ESMA of the approval of the prospectus and any supplement thereto as soon as possible and in any event by no later than the end of the first working day after that approval is notified to the issuer, the offeror or the person asking for admission to trading on a regulated market.

### Article 20(3)

3.   The time limit set out in the first subparagraph of paragraph 2 shall be extended to 20 working days where the offer to the public involves securities issued by an issuer that does not have any securities admitted to trading on a regulated market and that has not previously offered securities to the public.

The time limit of 20 working days shall only be applicable for the initial submission of the draft prospectus. Where subsequent submissions are necessary in accordance with paragraph 4, the time limit set out in the first subparagraph of paragraph 2 shall apply.

### Directive 2014/65/EU, Article 4(1)(21)

(21) ‘regulated market’ means a multilateral system operated and/or managed by a market operator, which brings together or facilitates the bringing together of multiple third-party buying and selling interests in financial instruments – in the system and in accordance with its non-discretionary rules – in a way that results in a contract, in respect of the financial instruments admitted to trading under its rules and/or systems, and which is authorised and functions regularly and in accordance with Title III of this Directive;

### Regulation (EU) No 1095/2010, Article 1(1)

1.   This Regulation establishes a European Supervisory Authority (European Securities and Markets Authority) (hereinafter the Authority’).

## Notes

- Text sources. The Prospectus Regulation is from the cellar URL above. Article 4(1)(21) of
  Directive 2014/65/EU (MiFID II) is from
  http://publications.europa.eu/resource/cellar/056587cf-f1f8-11e3-8cd4-01aa75ed71a1.0006.03/DOC_1
  (OJ L 173, 12.6.2014, p. 349). Article 1(1) of Regulation (EU) No 1095/2010 is from
  http://publications.europa.eu/resource/cellar/d6206116-a910-4ffa-b6cd-f14b1b503568.0017.02/DOC_1
  (OJ L 331, 15.12.2010, p. 84). Cross-act definitions cite those acts' ELIs.
- Quirks kept as published: no-break spaces ('within 10', 'paragraph 2'), and in Regulation
  (EU) No 1095/2010 the missing opening quotation mark in '(hereinafter the Authority’)'.
- Article 20(1) is a prohibition with no named bearer. 'unless' is the text's own word, so
  the conditions are closed: once the prospectus is approved the prohibition does not hold.
- The duty to notify a decision is owed to 'the issuer, the offeror or the person asking for
  admission to trading on a regulated market'. The IR's `counterparty` takes one party, so
  the reading groups the three under one party, `applicant`. 'issuer' and 'offeror' stay as
  defined terms.
- 'Working days' keep the unit `working_day`; they are not converted to calendar days. The
  duty to notify ESMA has a time standard ('as soon as possible', a judgement) and a
  deadline ('the end of the first working day after' the approval is notified). Both bind.
- Article 20(2), second subparagraph, says only that a missed time limit is not approval.
  It does not make the failure a refusal. It is a negative `constitutive` rule.
- Article 20(3) changes only the time limit of paragraph 2's duty. The IR cannot override
  part of a statement (SPEC section 9), so `art20-3` repeats the whole duty with 20 working
  days and overrides `art20-2`. The words 'shall be extended' state the override.
- `art20-3` is open. 'shall only be applicable for the initial submission' says in the
  text's own words that the 20-day limit does not apply to later submissions, but closing
  the statement would make 'the competent authority must notify its decision' false for a
  later submission, and since the deadline is part of the content that reads as no duty to
  notify at all, while `art20-2` still imposes one (fixture review F-32). The override
  fires only on `art20-3`'s own conditions, which include the initial submission, so for a
  later submission `art20-2` governs without closure. The draft
  had a further statement for 'Where subsequent submissions are necessary ... the time limit
  set out in the first subparagraph of paragraph 2 shall apply', which overrode `art20-3`.
  This fixture drops it. Since the override fires only on `art20-3`'s conditions, `art20-2` governs later submissions anyway,
  and the sentence states no override in words. Its bound would also have been a number the
  sentence does not state.
- IR gap: the condition 'fails to take a decision ... within the time limits laid down in
  ... paragraphs 3 and 6' holds time limits inside a condition (SPEC section 9). The words
  stay in the text of a fact atom. Paragraph 6 (five working days for frequent issuers) is
  not quoted or modelled.
- The draft's labels ('Text with EEA relevance', a note on the bound) are drafter notes,
  not source metadata, and are dropped. The draft cited provision URIs with '#' and gave
  definitions as strings; this fixture uses each act's ELI with a `provision` citation.
