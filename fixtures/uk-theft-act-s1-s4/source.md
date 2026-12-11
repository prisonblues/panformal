# Theft Act 1968, sections 1(1) and 4(1) and (2)

- Act: Theft Act 1968 (c. 60)
- Identifier: http://www.legislation.gov.uk/id/ukpga/1968/60
- Text: https://www.legislation.gov.uk/ukpga/1968/60/section/1/data.xml and https://www.legislation.gov.uk/ukpga/1968/60/section/4/data.xml
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2013-05-28 (dct:valid in both files); extent E+W
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: an offence as a constitutive rule, judgement and reference atoms, an open 'includes' list against a closed 'except in the following cases' list, and an inferred override

## Text

### section 1(1)

(1) A person is guilty of theft if he dishonestly appropriates property belonging to another with the intention of permanently depriving the other of it; and “thief” and “steal” shall be construed accordingly.

### section 1(3)

(3) The five following sections of this Act shall have effect as regards the interpretation and operation of this section (and, except as otherwise provided by this Act, shall apply only for purposes of this section).

### section 4(1)

(1) “Property” includes money and all other property, real or personal, including things in action and other intangible property.

### section 4(2)

(2) A person cannot steal land, or things forming part of land and severed from it by him or by his directions, except in the following cases, that is to say—

(a) when he is a trustee or personal representative, or is authorised by power of attorney, or as liquidator of a company, or otherwise, to sell or dispose of land belonging to another, and he appropriates the land or anything forming part of it by dealing with it in breach of the confidence reposed in him; or

(b) when he is not in possession of the land and appropriates anything forming part of the land by severing it or causing it to be severed, or after it has been severed; or

(c) when, being in possession of the land under a tenancy, he appropriates the whole or part of any fixture or structure let to be used with the land.

For purposes of this subsection “land” does not include incorporeal hereditaments; “tenancy” means a tenancy for years or any less period and includes an agreement for such a tenancy, but a person who after the end of a tenancy remains in possession as statutory tenant or otherwise is to be treated as having possession under the tenancy, and “let” shall be construed accordingly.

## Notes

- Section 1(1) is read as a constitutive rule: it states when "A person is guilty of theft". The draft also offered a prohibition reading. It is dropped because the text is not ambiguous; that a criminal offence implies a prohibition is a modelling choice, not a second meaning of the words. A writer whose target has only duties may still render it so, and should say so.
- Section 1(1) says "if", not "only if", so `conditions_closed` is not set, even though a lawyer treats the elements of an offence as exhaustive. The reading follows the words.
- "dishonestly" is a judgement. The intention to deprive permanently is a fact, a state of mind found on evidence; section 6 adds to its meaning.
- Section 4(1) is an open list ("includes"): a thing that matches none of its items is not thereby shown not to be property, so the result is unknown, not false. Section 4(2) is closed only within a scope. Its scope is the trigger, that the thing is land or a thing severed from land by the person; its closed condition is that none of cases (a) to (c) applies. Its head is "the person cannot steal the land", following the words. So where the thing is land and an exception applies, the statement is false: the land can be stolen, and section 1(1) decides whether it was. Where the thing is not land, the statement says nothing. An earlier version closed the trigger too and used the head "does not steal", so an exception, or a thing that was not land, came out as "steals" without dishonesty or intent (fixture review F-54).
- When section 4(2) holds (land, no exception), it overrides the whole of section 1(1), which is exact: no theft of that thing is possible. The override fires on its scope and conditions, so closure adds nothing to it.
- The override of section 1(1) by section 4(2) is inferred: section 4(2) does not name section 1. Its provenance quotes section 1(3), which gives sections 2 to 6 effect on "the interpretation and operation" of section 1.
- The definitions at the end of section 4(2) are carried as terms. The deeming of a statutory tenant as "having possession under the tenancy" is not modelled.
- The XML records one effect not yet applied, to sections 26A to 26C; none of the quoted provisions is affected.
