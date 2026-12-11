# Package Travel Directive Article 12(3) and (4): the organiser's right to cancel a package, with notice periods that depend on the length of the trip, and the 14-day refund

- Act: Directive (EU) 2015/2302 on package travel and linked travel arrangements
- Identifier: http://data.europa.eu/eli/dir/2015/2302/oj (CELEX 32015L2302)
- Text: http://publications.europa.eu/resource/cellar/d9dbbde8-9fd7-11e5-8781-01aa75ed71a1.0006.03/DOC_1
- Publisher: Publications Office of the European Union, as published in OJ L 326, 11.12.2015, p. 1 (not consolidated)
- Retrieved: 2026-12-11
- Licence: EUR-Lex reuse terms, Commission Decision 2011/833/EU. Only European Union legal documents published in the Official Journal are authentic.
- Reading: written fresh for panformal from the public text by Claude (an AI agent), not yet reviewed by a person
- Exercises: notice periods that depend on the length of the trip (20 days, seven days, 48 hours before the start), split into statements by condition; a permission whose conditions include a judgement and a time standard; a refund duty with a standard and a 14-day deadline that runs from termination, conditioned on provisions outside the reading; and defined parties

## Text

### Article 3, point (3)

(3) ‘package travel contract’ means a contract on the package as a whole or, if the package is provided under separate contracts, all contracts covering travel services included in the package;

### Article 3, point (4)

(4) ‘start of the package’ means the beginning of the performance of travel services included in the package;

### Article 3, point (6)

(6) ‘traveller’ means any person who is seeking to conclude a contract, or is entitled to travel on the basis of a contract concluded, within the scope of this Directive;

### Article 3, point (8)

(8) ‘organiser’ means a trader who combines and sells or offers for sale packages, either directly or through another trader or together with another trader, or the trader who transmits the traveller's data to another trader in accordance with point (b)(v) of point 2;

### Article 12(3)

3.   The organiser may terminate the package travel contract and provide the traveller with a full refund of any payments made for the package, but shall not be liable for additional compensation, if:

(a) the number of persons enrolled for the package is smaller than the minimum number stated in the contract and the organiser notifies the traveller of the termination of the contract within the period fixed in the contract, but not later than:

(i) 20 days before the start of the package in the case of trips lasting more than six days;

(ii) seven days before the start of the package in the case of trips lasting between two and six days;

(iii) 48 hours before the start of the package in the case of trips lasting less than two days;

or

(b) the organiser is prevented from performing the contract because of unavoidable and extraordinary circumstances and notifies the traveller of the termination of the contract without undue delay before the start of the package.

### Article 12(4)

4.   The organiser shall provide any refunds required under paragraphs 2 and 3 or, with respect to paragraph 1, reimburse any payments made by or on behalf of the traveller for the package minus the appropriate termination fee. Such refunds or reimbursements shall be made to the traveller without undue delay and in any event not later than 14 days after the package travel contract is terminated.

## Notes

- Text: the Directive as published in 2015, not consolidated. Paragraphs 1 and 2 of
  Article 12 (the traveller's termination) are not part of the reading; Article 12(4)
  refers to them with '#art_' URIs.
- Who the bearer is. Article 12(3) and (4) are written as rules for the organiser, not as
  'Member States shall ensure', so the reading does not split them into a Member State
  layer. They reach organisers through national law (SPEC section 9).
- Notice periods that depend on the length of the trip. Point (a) gives three latest
  times for the notice: 20 days, seven days and 48 hours before the start of the package,
  for trips of more than six days, two to six days, and less than two days. Each is its
  own permission (art12-3-a-i to art12-3-a-iii), with the length of the trip as a fact
  condition.
- IR gap: a time limit inside a condition, counted back from an event. The notice is a
  condition of the permission, not its timing, and the IR's time items count forward
  from `runs_from`. So the windows stay in the text of fact atoms ('the notice is given
  not later than 20 days before the start of the package'), as in the EU261 fixture. The
  same applies to 'within the period fixed in the contract'.
- The permitted act is to 'terminate the package travel contract'. The refund in the
  same sentence is not something the organiser may choose to do: it is the price of the
  termination, and paragraph 4 makes it a duty, so it stays with art12-4 (fixture review
  F-29).
- The references to 'the organiser terminates under point ...' in art12-3-no-compensation
  and art12-4 target the four permissions. A reference's identity is its target, so each
  means 'that permission applies', not 'the organiser has terminated'. That serves here
  only because each permission's conditions include the organiser's notice of the
  termination, which a notice of a termination not made would not be (fixture review
  F-31).
- Point (b): 'unavoidable and extraordinary circumstances' and 'without undue delay' are
  judgements inside the conditions.
- 'but shall not be liable for additional compensation' applies to every termination
  under paragraph 3, so it is its own permission (`as_drafted` 'shall not be liable for')
  conditioned on any of the four.
- Article 12(4) gives the refund duty a standard and a 14-day deadline that runs from
  termination. Its conditions refer to the four permissions of paragraph 3 and, by URI,
  to paragraphs 1 and 2 (`#art_12.1` and `#art_12.2`; an earlier version pointed both at
  the whole of Article 12, which made them one proposition, fixture review F-30). 'the appropriate termination fee' is a judgement. IR gap: the
  amount (payments 'minus the appropriate termination fee') is a computed value.
