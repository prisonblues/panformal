# Working Time Regulations 1998, regulation 13 (annual leave and carry-forward)

- Act: The Working Time Regulations 1998 (S.I. 1998/1833)
- Identifier: http://www.legislation.gov.uk/id/uksi/1998/1833
- Text: https://www.legislation.gov.uk/uksi/1998/1833/regulation/13/data.xml
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-10-01 (dct:valid); extent E+W+S
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: an application rule that every other rule depends on, a period of weeks per recurring leave year, a permission and two prohibitions with no stated bearer, three exceptions stated in the text, an 'until' in months with a counting convention, an 'until' fixed by an event, and a carry-forward right as an inferred reparation

## Text

### regulation 13(A1)

(A1) This regulation applies to—

(a) a worker in respect of any leave years beginning before 1st April 2024, and

(b) a worker to whom regulation 15B does not apply in respect of any leave years beginning on or after 1st April 2024.

### regulation 13(1)

(1) Subject to paragraph (5), a worker is entitled to four weeks' annual leave in each leave year.

### regulation 13(3)

(3) A worker’s leave year, for the purposes of this regulation, begins—

(a) on such date during the calendar year as may be provided for in a relevant agreement; or

(b) where there are no provisions of a relevant agreement which apply—

(i) if the worker’s employment began on or before 1st October 1998, on that date and each subsequent anniversary of that date; or

(ii) if the worker’s employment begins after 1st October 1998, on the date on which that employment begins and each subsequent anniversary of that date.

### regulation 13(9)

(9) Leave to which a worker is entitled under this regulation may be taken in instalments, but—

(a) subject to the exceptions in paragraphs (14), (15) and (17) , it may only be taken in the leave year in respect of which it is due, and

(b) it may not be replaced by a payment in lieu except where the worker’s employment is terminated.

### regulation 13(14)

(14) Where, as a result of taking a period of statutory leave in any leave year, a worker is unable to take some or all of the annual leave to which the worker is entitled in that leave year under this regulation, the worker is entitled to carry forward such untaken leave into the following leave year.

### regulation 13(15)

(15) Where, as a result of taking a period of sick leave in any leave year, a worker is unable to take some or all of the annual leave to which the worker is entitled in that leave year under this regulation, the worker is entitled to carry forward such untaken leave into the following leave year provided it is taken by the end of the period of 18 months from the end of the leave year in which the entitlement originally arose.

### regulation 13(16)

(16) Paragraph (17) applies where, in any leave year, an employer fails to—

(a) recognise a worker’s right to annual leave under this regulation or to payment for that leave in accordance with regulation 16;

(b) give the worker a reasonable opportunity to take the leave to which the worker is entitled under this regulation or encourage them to do so; or

(c) inform the worker that any leave not taken by the end of the leave year, which cannot be carried forward, will be lost.

### regulation 13(17)

(17) Where this paragraph applies and subject to paragraph (18), the worker is entitled to carry forward any leave to which the worker is entitled under this regulation which is untaken in that leave year or has been taken but not paid in accordance with regulation 16.

### regulation 13(18)

(18) Annual leave that has been carried forward pursuant to paragraph (17) cannot be carried forward beyond the end of the first full leave year in which paragraph (17) does not apply.

## Notes

- Regulation 13(9)(a) has a space before the comma after "(17)". It is in the published XML and is kept.
- Paragraph (A1) is a closed rule of its own (`reg13-A1`); regulation 13(1) refers to it. Its dates (1 April 2024) are conditions on when the leave year began, so they stay in fact atoms. IR gap: a date inside a condition, like SPEC section 9's time limit inside a condition.
- "four weeks'" is a `period` in weeks. It is not 28 days or 20 working days; the conversion depends on the worker's pattern of work. The window is a `recurring` leave year of one year: paragraph (3) starts each leave year on a date "and each subsequent anniversary of that date".
- Regulation 13(1) is "Subject to paragraph (5)" (a part-year proportion), which is not quoted and not modelled.
- Paragraphs (14), (15) and (17) override (9)(a), as (9)(a) itself says ("subject to the exceptions in paragraphs (14), (15) and (17)").
- The 18 months in (15) are counted as calendar months under the Interpretation Act 1978, hence `convention` `uk-interpretation-act-1978`. Paragraph (18)'s limit on (17) has no number: it ends with "the first full leave year in which paragraph (17) does not apply", so `bound` is null.
- Paragraph (17) is a right that arises when the employer fails in one of the ways in (16). It has no reparation relation: the regulation never states the employer's duties to recognise the right, to give a reasonable opportunity and to inform as duties, so there is nothing for (17) to repair. A reparation to the leave right in (1) would put a breach of that right among (17)'s conditions, which would exclude leave that was taken but not paid, and a failure to warn where the worker chose not to take the leave (fixture review F-57). The failures in (16) are fact atoms instead. The trigger is an open list ("applies where"), so `conditions_closed` is not set.
- Every paragraph read here is part of regulation 13, which paragraph (A1) limits, so each statement has the reference to `reg13-A1` that (1) has (F-59).
- The right to annual leave in (1) is owed by the employer, its counterparty (F-58).
- Paragraph (9)(a) ("it may only be taken in the leave year in respect of which it is due") is kept as a prohibition with no bearer, following the words. Its effect is that untaken leave lapses, which a constitutive statement would say more closely; the reading keeps the form the words use, and the carry-forward rights in (14), (15) and (17) override it either way (F-59, first half, not applied).
- The parties' definitions of "worker" and "employer" point at regulation 2(1) without a quote.
