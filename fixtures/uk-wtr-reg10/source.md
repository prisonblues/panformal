# Working Time Regulations 1998, regulations 2(1) ('young worker') and 10

- Act: The Working Time Regulations 1998 (S.I. 1998/1833)
- Identifier: http://www.legislation.gov.uk/id/uksi/1998/1833
- Text: https://www.legislation.gov.uk/uksi/1998/1833/regulation/2/data.xml and https://www.legislation.gov.uk/uksi/1998/1833/regulation/10/data.xml
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-10-01 (dct:valid in both files); extent E+W+S
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: a party hierarchy (a young worker is a worker), a closed 'means' definition with terms from two other Acts split by territory, a minimum period inside a recurring window, a passive permission with no bearer, and a replacement right that overrides one paragraph

## Text

### regulation 2(1), “young worker"

“young worker" means a worker who has attained the age of 15 but not the age of 18 and who, as respects England and Wales, is over compulsory school age (construed in accordance with section 8 of the Education Act 1996) and, as respects Scotland, is over school age (construed in accordance with section 31 of the Education (Scotland) Act 1980) , and

### regulation 10(1)

(1) A worker is entitled to a rest period of not less than eleven consecutive hours in each 24-hour period during which he works for his employer.

### regulation 10(2)

(2) Subject to paragraph (3), a young worker is entitled to a rest period of not less than twelve consecutive hours in each 24-hour period during which he works for his employer.

### regulation 10(3)

(3) The minimum rest period provided for in paragraph (2) may be interrupted in the case of activities involving periods of work that are split up over the day or of short duration.

## Notes

- The definition of "young worker" opens with a curly quotation mark and closes with a straight one, and a space stands before the comma after "1980)". Both are in the published XML and are kept.
- Each right has two time items: a minimum length (`period`, `>=` 11 or 12 hours) and the window it recurs in (`recurring`, 24 hours). The 24 hours is not a deadline.
- The young worker's right in paragraph (2) does not override the worker's right in paragraph (1); both apply to a young worker, and twelve hours satisfies eleven. Paragraph (3) reaches only "the minimum rest period provided for in paragraph (2)". The reading does not decide whether a young worker whose rest is interrupted under (3) still has the eleven consecutive hours of (1); the text does not say.
- Paragraph (3) has no stated bearer ("may be interrupted"). "split up over the day" is read as a fact and "of short duration" as a judgement. Paragraph (3) lets the twelve hours be interrupted; it does not remove them. So the permission (`reg10-3`) overrides nothing, and a replacement right (`reg10-3-interrupted`) gives the young worker not less than twelve hours in all, not necessarily consecutive, in each 24-hour period, where the activities qualify. It overrides paragraph (2), basis `text` ("Subject to paragraph (3)"). An earlier version let the permission override paragraph (2), so a qualifying young worker had no daily rest right at all (fixture review F-56).
- The definition of "young worker" applies one test as respects England and Wales and another as respects Scotland. The reading writes the territory as a fact in each branch. IR gap: the IR has no field for territorial extent inside a rule; the `extent` label is the provision's extent as the XML states it.
- The parties' definitions of "worker" and "employer" point at regulation 2(1) without a quote; their text is not part of this fixture.
