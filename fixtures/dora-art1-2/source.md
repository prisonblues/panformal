# DORA Article 1(2) with NIS 2 Article 4(1) and (2): DORA as the sector-specific act that displaces NIS 2's risk-management and reporting duties

- Act: Regulation (EU) 2022/2554 (Digital Operational Resilience Act, DORA); also quoted: Directive (EU) 2022/2555 (NIS 2 Directive)
- Identifier: http://data.europa.eu/eli/reg/2022/2554/oj (CELEX 32022R2554); NIS 2 http://data.europa.eu/eli/dir/2022/2555/oj (CELEX 32022L2555)
- Text: http://publications.europa.eu/resource/cellar/0caf473a-85bd-11ed-9887-01aa75ed71a1.0006.03/DOC_1 (DORA); NIS 2 http://publications.europa.eu/resource/cellar/9b84d482-85bd-11ed-9887-01aa75ed71a1.0006.03/DOC_1
- Publisher: Publications Office of the European Union, as published in the Official Journal (not consolidated): DORA in OJ L 333, 27.12.2022, p. 1; NIS 2 in OJ L 333, 27.12.2022, p. 80
- Retrieved: 2026-12-11
- Licence: EUR-Lex reuse terms, Commission Decision 2011/833/EU. Only European Union legal documents published in the Official Journal are authentic.
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: a lex specialis rule across two acts: overrides whose targets are statements in another act (external URIs), a constitutive rule that classifies one act for the purposes of another, conditions quoted from the other act, and equivalence as a judgement

## Text

### Article 1(2)

2.   In relation to financial entities identified as essential or important entities pursuant to national rules transposing Article 3 of Directive (EU) 2022/2555, this Regulation shall be considered a sector-specific Union legal act for the purposes of Article 4 of that Directive.

### Directive (EU) 2022/2555, Article 4(1)

1.   Where sector-specific Union legal acts require essential or important entities to adopt cybersecurity risk-management measures or to notify significant incidents and where those requirements are at least equivalent in effect to the obligations laid down in this Directive, the relevant provisions of this Directive, including the provisions on supervision and enforcement laid down in Chapter VII, shall not apply to such entities. Where sector-specific Union legal acts do not cover all entities in a specific sector falling within the scope of this Directive, the relevant provisions of this Directive shall continue to apply to the entities not covered by those sector-specific Union legal acts.

### Directive (EU) 2022/2555, Article 4(2)

2.   The requirements referred to in paragraph 1 of this Article shall be considered to be equivalent in effect to the obligations laid down in this Directive where:

(a) cybersecurity risk-management measures are at least equivalent in effect to those laid down in Article 21(1) and (2); or

(b) the sector-specific Union legal act provides for immediate access, where appropriate automatic and direct, to the incident notifications by the CSIRTs, the competent authorities or the single points of contact under this Directive and where requirements to notify significant incidents are at least equivalent in effect to those laid down in Article 23(1) to (6) of this Directive.

### Recital (16)

(16) However, as this Regulation increases the level of harmonisation of the various digital resilience components, by introducing requirements on ICT risk management and ICT-related incident reporting that are more stringent in comparison to those laid down in the current Union financial services law, this higher level constitutes an increased harmonisation also in comparison with the requirements laid down in Directive (EU) 2022/2555. Consequently, this Regulation constitutes lex specialis with regard to Directive (EU) 2022/2555. At the same time, it is crucial to maintain a strong relationship between the financial sector and the Union horizontal cybersecurity framework as currently laid out in Directive (EU) 2022/2555 to ensure consistency with the cyber security strategies adopted by Member States and to allow financial supervisors to be made aware of cyber incidents affecting other sectors covered by that Directive.

### Directive (EU) 2022/2555, recital (28), first three sentences

(28) Regulation (EU) 2022/2554 of the European Parliament and of the Council should be considered to be a sector-specific Union legal act in relation to this Directive with regard to financial entities. The provisions of Regulation (EU) 2022/2554 relating to information and communication technology (ICT) risk management, management of ICT-related incidents and, in particular, major ICT-related incident reporting, as well as on digital operational resilience testing, information-sharing arrangements and ICT third-party risk should apply instead of those provided for in this Directive. Member States should therefore not apply the provisions of this Directive on cybersecurity risk-management and reporting obligations, and supervision and enforcement, to financial entities covered by Regulation (EU) 2022/2554.

## Notes

- This fixture is the suite's first relation to a statement in another act
  (`relations.external`). NIS 2 Article 4(1) says that the relevant provisions of NIS 2
  'shall not apply' to entities covered by a sector-specific Union legal act whose
  requirements are at least equivalent in effect. DORA Article 1(2) says DORA is such an
  act for financial entities identified under NIS 2. Together they displace NIS 2's
  risk-management duties (Article 21) and incident-reporting duties (Article 23) for
  those entities.
- The document is DORA. The two displacement statements quote NIS 2 Article 4 (their
  provenance source is NIS 2's ELI), and their `overrides` targets are NIS 2's Articles
  21 and 23 as URIs with a '#art_' fragment. Those articles are not quoted. The basis is
  `text`: the quoted words of Article 4(1) state the displacement.
- Article 1(2) is constitutive (`as_drafted` 'shall be considered'): it classifies DORA
  for the purposes of another act. Its condition, identification under national rules
  transposing NIS 2 Article 3, is a fact.
- Equivalence. DORA Article 1(2) makes DORA a sector-specific act; it does not itself say
  that DORA's requirements are equivalent. NIS 2 Article 4(1) still asks for that, and
  Article 4(2) says when the requirements are 'considered to be equivalent'. The reading
  pairs point (a) of Article 4(2) with the risk-management statement and point (b) with
  the reporting statement, and keeps equivalence as a judgement in each. Read literally,
  Article 4(2) lets either point make 'the requirements' equivalent; the pairing is the
  reading's choice. 'where appropriate automatic and direct' in point (b) stays in the
  atom's text.
- A disapplication ('shall not apply') is a constitutive statement with no bearer:
  'Article 23 of Directive (EU) 2022/2555, as transposed, ... does not apply to the
  financial entity', with an override of the displaced article. An earlier version made
  each a permission of the entity 'not to be subject to' the article, which reads a
  change in the law as something the entity may do (fixture review F-07). With no bearer
  left, the reading has no roles.
- The risk-management statement overrides Article 20 (governance of the risk-management
  measures) as well as Article 21: both are among 'the relevant provisions' (fixture
  review F-09).
- IR gaps: NIS 2's Articles 20, 21 and 23 bind Member States ('Member States shall
  ensure'), so what is really displaced is a duty of the Member State as well as the
  entity's duty under national law; one override target cannot say both. The
  displacement also covers 'the provisions on supervision and enforcement laid down in
  Chapter VII' as far as they are relevant. A relation is to a whole statement, so an
  override of Chapter VII would displace all of it, including supervision unrelated to
  these duties; the Chapter VII part stays in the action's quote, not overridden.
- Equivalence and the recitals. DORA recital (16) calls DORA 'lex specialis' with regard
  to NIS 2, and NIS 2 recital (28) says DORA's provisions on ICT risk management and
  incident reporting 'should apply instead of' NIS 2's, so that Member States 'should
  therefore not apply' them to financial entities. Both treat equivalence as settled by
  the legislature (fixture review F-08). The operative text, NIS 2 Article 4(1), still
  states equivalence as a condition, and recitals do not bind, so the reading keeps it as
  a judgement; a user who follows the recitals supplies it as met. The recitals are
  quoted above for this note only. The second sentence of Article 4(1)
  (NIS 2 continues to apply to entities a sector-specific act does not cover) is not
  part of the reading.
- The relation to an external statement cannot carry conditions of its own. The
  conditions of the override sit on the overriding statement.
