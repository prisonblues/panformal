# Animal Welfare Act 2006, section 31

- Act: Animal Welfare Act 2006 (c. 45)
- Identifier: http://www.legislation.gov.uk/id/ukpga/2006/45
- Text: https://www.legislation.gov.uk/ukpga/2006/45/section/31/data.xml; for context, https://www.legislation.gov.uk/ukpga/1980/43/section/127/data.xml (Magistrates' Courts Act 1980, point in time 2026-11-25, extent of section 127 E+W)
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-04-06 (dct:valid); extent of the "Prosecutions" cross-heading E+W
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: an override of a provision in another Act ("Notwithstanding anything in section 127(1) of the Magistrates' Courts Act 1980"), as a relation whose target is a URI; two time limits that must both be met; conclusive evidence by certificate; and a presumption that holds "unless the contrary is proved"

## Text

### section 31(1)

(1) Notwithstanding anything in section 127(1) of the Magistrates' Courts Act 1980 (c. 43), a magistrates' court may try an information relating to an offence under this Act if the information is laid—

(a) before the end of the period of three years beginning with the date of the commission of the offence, and

(b) before the end of the period of six months beginning with the date on which evidence which the prosecutor thinks is sufficient to justify the proceedings comes to his knowledge.

### section 31(2)

(2) For the purposes of subsection (1)(b)—

(a) a certificate signed by or on behalf of the prosecutor and stating the date on which such evidence came to his knowledge shall be conclusive evidence of that fact, and

(b) a certificate stating that matter and purporting to be so signed shall be treated as so signed unless the contrary is proved.

### Magistrates' Courts Act 1980, section 127(1)

(1) Except as otherwise expressly provided by any enactment and subject to subsection (2) below, a magistrates’ court shall not try an information or hear a complaint unless the information was laid, or the complaint made, within 6 months from the time when the offence was committed, or the matter of complaint arose.

## Notes

- The external relation. Section 31(1) opens "Notwithstanding anything in section 127(1) of the Magistrates' Courts Act 1980". `s31-1` overrides that provision, whose target is its legislation.gov.uk identifier, `http://www.legislation.gov.uk/id/ukpga/1980/43/section/127/1`; the basis is `text`. Section 127(1) of the 1980 Act is under the last heading above, for context only: it is not part of this document, and no statement or quote comes from it. Its opening words, "Except as otherwise expressly provided by any enactment", accept the override from the other side.
- The two time limits are conditions on the court's permission to try the information, and both must be met. They limit when the information is laid, which is the prosecutor's act, not the court's trial, so they are not timing items of the permission. They stay in fact atoms. IR gap: a time limit inside a condition (SPEC section 9).
- Point (b) runs from the date on which evidence "which the prosecutor thinks is sufficient" came to the prosecutor's knowledge. The court does not judge whether the evidence was sufficient. It asks when evidence that the prosecutor thinks sufficient came to their knowledge, which a certificate settles (section 31(2)(a)). So the atom is a fact, not a judgement.
- `conditions_closed` is not set: section 31(1) says "may try ... if", not "only if". That an information laid outside these limits cannot be tried follows from section 127(1) of the 1980 Act, which the reading does not model.
- Section 31(2)(a) makes the certificate "conclusive evidence", and point (b) presumes that a certificate which purports to be signed was signed, "unless the contrary is proved". Both are constitutive rules. The "unless" sits beside an open trigger, so `conditions_closed` is not set (SPEC section 9). Each carries `presumption`: `conclusive` for point (a), `rebuttable` for point (b). What each establishes is the thing presumed: the date in point (a), the signature in point (b). The text does not say who must prove the contrary, so there is no burden. That the contrary is not proved is also a condition of point (b), as a negated fact. "Conclusive" is read literally. The Crown Prosecution Service's guidance on offences involving domestic and captive animals says, citing DPP v Cook and Snowden [2022] EWHC 2963 (Admin), that a certificate can still be impugned on limited grounds, such as not being in the proper form. Those go to whether there is a valid certificate; the judgment itself has not been checked, and the reading models only the words.
- Section 31(1) writes "Magistrates' Courts" with a straight apostrophe and adds "(c. 43)"; section 127(1) of the 1980 Act writes "magistrates’ court" with a curly one. Both are as published.
