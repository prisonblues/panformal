# AI Act: high-risk classification in Article 6(1) to (4) of Regulation (EU) 2024/1689, with Article 3 definitions and Article 113

- Act: Regulation (EU) 2024/1689 (Artificial Intelligence Act)
- Identifier: http://data.europa.eu/eli/reg/2024/1689/oj (CELEX 32024R1689)
- Text: http://publications.europa.eu/resource/cellar/dc8116a1-3fe6-11ef-865a-01aa75ed71a1.0006.03/DOC_1
- Publisher: Publications Office of the European Union, as published in OJ L, 2024/1689, 12.7.2024 (not consolidated: later amendments, if any, are not reflected)
- Retrieved: 2026-12-11
- Licence: EUR-Lex reuse terms, Commission Decision 2011/833/EU. Only European Union legal documents published in the Official Journal are authentic.
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: constitutive rules with no bearer, a derogation and an exception to it (a chained override), two readings of a two-part test, judgement conditions, two dates of application kept apart from entry into force, a deadline set by an event, and a cross-act term

## Text

### Article 3(1)

(1) ‘AI system’ means a machine-based system that is designed to operate with varying levels of autonomy and that may exhibit adaptiveness after deployment, and that, for explicit or implicit objectives, infers, from the input it receives, how to generate outputs such as predictions, content, recommendations, or decisions that can influence physical or virtual environments;

### Article 3(3)

(3) ‘provider’ means a natural or legal person, public authority, agency or other body that develops an AI system or a general-purpose AI model or that has an AI system or a general-purpose AI model developed and places it on the market or puts the AI system into service under its own name or trademark, whether for payment or free of charge;

### Article 3(14)

(14) ‘safety component’ means a component of a product or of an AI system which fulfils a safety function for that product or AI system, or the failure or malfunctioning of which endangers the health and safety of persons or property;

### Article 3(48)

(48) ‘national competent authority’ means a notifying authority or a market surveillance authority; as regards AI systems put into service or used by Union institutions, agencies, offices and bodies, references to national competent authorities or market surveillance authorities in this Regulation shall be construed as references to the European Data Protection Supervisor;

### Article 3(52)

(52) ‘profiling’ means profiling as defined in Article 4, point (4), of Regulation (EU) 2016/679;

### Article 6(1)

1.   Irrespective of whether an AI system is placed on the market or put into service independently of the products referred to in points (a) and (b), that AI system shall be considered to be high-risk where both of the following conditions are fulfilled:

(a) the AI system is intended to be used as a safety component of a product, or the AI system is itself a product, covered by the Union harmonisation legislation listed in Annex I;

(b) the product whose safety component pursuant to point (a) is the AI system, or the AI system itself as a product, is required to undergo a third-party conformity assessment, with a view to the placing on the market or the putting into service of that product pursuant to the Union harmonisation legislation listed in Annex I.

### Article 6(2)

2.   In addition to the high-risk AI systems referred to in paragraph 1, AI systems referred to in Annex III shall be considered to be high-risk.

### Article 6(3)

3.   By derogation from paragraph 2, an AI system referred to in Annex III shall not be considered to be high-risk where it does not pose a significant risk of harm to the health, safety or fundamental rights of natural persons, including by not materially influencing the outcome of decision making.

The first subparagraph shall apply where any of the following conditions is fulfilled:

(a) the AI system is intended to perform a narrow procedural task;

(b) the AI system is intended to improve the result of a previously completed human activity;

(c) the AI system is intended to detect decision-making patterns or deviations from prior decision-making patterns and is not meant to replace or influence the previously completed human assessment, without proper human review; or

(d) the AI system is intended to perform a preparatory task to an assessment relevant for the purposes of the use cases listed in Annex III.

Notwithstanding the first subparagraph, an AI system referred to in Annex III shall always be considered to be high-risk where the AI system performs profiling of natural persons.

### Article 6(4)

4.   A provider who considers that an AI system referred to in Annex III is not high-risk shall document its assessment before that system is placed on the market or put into service. Such provider shall be subject to the registration obligation set out in Article 49(2). Upon request of national competent authorities, the provider shall provide the documentation of the assessment.

### Article 113

This Regulation shall enter into force on the twentieth day following that of its publication in the Official Journal of the European Union.

It shall apply from 2 August 2026.

However:

(a) Chapters I and II shall apply from 2 February 2025;

(b) Chapter III Section 4, Chapter V, Chapter VII and Chapter XII and Article 78 shall apply from 2 August 2025, with the exception of Article 101;

(c) Article 6(1) and the corresponding obligations in this Regulation shall apply from 2 August 2027.

### Regulation (EU) 2016/679, Article 4(4)

(4) ‘profiling’ means any form of automated processing of personal data consisting of the use of personal data to evaluate certain personal aspects relating to a natural person, in particular to analyse or predict aspects concerning that natural person's performance at work, economic situation, health, personal preferences, interests, reliability, behaviour, location or movements;

## Notes

- Text sources. The AI Act is from the cellar URL above. Article 4(4) of Regulation (EU)
  2016/679 (GDPR) is from
  http://publications.europa.eu/resource/cellar/3e485e15-11bd-11e6-ba9a-01aa75ed71a1.0006.03/DOC_1
  (OJ L 119, 4.5.2016, p. 1). The term `profiling` cites it with that act's ELI.
- The AI Act text has no-break spaces inside phrases ('a safety component', 'Annex III').
  They are kept as published, in this file and in the quotes.
- The rules in Article 6(1) to (3) create a status, so they are `constitutive` with a null
  bearer. Paragraph 3's negative rule keeps its words in `as_drafted`.
- Article 6(1) is not closed. Paragraph 2 makes Annex III systems high-risk 'in addition',
  so a system that fails points (a) and (b) may still be high-risk. Closing paragraph 1
  would make it say 'not high-risk' and clash with paragraph 2.
- Both points of Article 6(1) are `reference` atoms. Whether a product is covered by the
  Annex I legislation, and whether that legislation requires a third-party conformity
  assessment, is decided by the legislation listed in Annex I.
- Article 6(3) is closed only within a scope. Its scope is the trigger, that the system is
  referred to in Annex III; its closed conditions are the derogation's test. Within Annex
  III the second subparagraph is an exhaustive list of the cases in which the derogation
  applies (paragraphs 6 to 8, not quoted, treat it as the set of 'conditions laid down'
  there), and paragraph 2 makes the system high-risk when it fails, so 'not high-risk' is
  false there. Outside Annex III the paragraph says nothing. An earlier version closed the
  Annex III condition too, so every system outside Annex III came out 'not not-high-risk'
  (fixture review F-01). The override of paragraph 2 fires on the scope and conditions, so
  it is unchanged.
- Article 6(3) has two readings. The text says the first subparagraph applies 'where any of
  the following conditions is fulfilled'. Reading r1 (primary) takes the 'significant risk'
  words as a test of their own, met as well as one of points (a) to (d). Reading r2 takes
  points (a) to (d) as the cases in which there is no significant risk, so one of them is
  enough. Recital 53, not quoted, says a system that does not materially influence the
  outcome 'could include situations' where a condition is met, which lends r2 some weight.
  The text does not settle the question. The Commission's guidelines on Article 6 (under
  Article 6(5)) may settle it; they were not consulted, and r1 stays primary until they
  are (fixture review F-02).
- 'significant risk of harm', 'materially influencing', 'narrow procedural task' and
  'proper human review' are judgements. So are the purpose tests in points (a) to (d): each
  asks what a system is intended to do, which a person assesses.
- 'Notwithstanding the first subparagraph' overrides the whole of the Article 6(3)
  statement, in both readings. 'By derogation from paragraph 2' overrides paragraph 2. The
  chain is stated in the text, so both relations have basis `text`.
- 'Profiling' is a `fact` atom. Its meaning comes from the GDPR definition, a cross-act
  term.
- Article 6(4): 'considers' is the provider's own conclusion, a fact about what the
  provider decided, so it is a `fact` atom (fixture review F-03). The judgements behind that
  conclusion are the provider's, not the reader's. The
  paragraph holds three duties: to document the assessment, to register under Article
  49(2), and to give the documentation to national competent authorities on request
  (`counterparty`). The registration duty works by reference; `as_drafted` keeps its words.
- Dates. Article 113 makes the Regulation apply from 2 August 2026, and Article 6(1) from
  2 August 2027. Each statement carries its own `from_date` with a `date`. Article 6 sits in
  Chapter III, Section 1, so the 2025 dates in points (a) and (b) do not touch it. The dates
  are those of the Official Journal text as first published in 2024. Amendments to the
  high-risk dates were proposed in 2025; whether any was adopted has not been checked
  against a consolidated text (fixture review F-04). Entry
  into force (the twentieth day after publication) is a separate statement: validity is
  not the same as application. The text gives no calendar date for it, so it has none.
- The draft quoted provision URIs with '#' fragments and gave definitions as strings. This
  fixture uses the act's ELI with a `provision` citation, and quotes each definition.
- The draft's labels ('Text with EEA relevance' and a note on entry into force) are drafter
  notes, not source metadata. They are dropped; the note lives here.
- IR gaps: Article 6(4)'s duty to register works only by reference to Article 49(2), so the
  duty's content is not in the reading. Article 113(c) also dates 'the corresponding
  obligations', which this reading does not identify.
